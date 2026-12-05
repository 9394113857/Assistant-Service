import os
from datetime import datetime
from io import BytesIO

import joblib
import numpy as np
from PIL import Image, ImageOps
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, log_loss
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from app.extensions import db
from app.models.ml_lab_image import MlLabImage
from app.models.ml_lab_class import MlLabClass
from app.models.ml_lab_training_run import MlLabTrainingRun
from app.models.ml_lab_project import MlLabProject
from app.services.ml_lab_image_storage import open_image
from app.services.ml_lab_storage import delete_objects, download_bytes, upload_bytes



def _features(storage_key):
    image = open_image(storage_key).convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    values = np.asarray(image, dtype=np.float32).reshape(-1) / 255.0
    return values


def _set_status(run_id, expected_worker_id=None, **values):
    run = db.session.get(MlLabTrainingRun, run_id)
    if run:
        if expected_worker_id and (run.status != "running" or run.worker_id != expected_worker_id):
            return False
        if run.status == "running" and "heartbeat_at" not in values:
            values["heartbeat_at"] = datetime.utcnow()
        for key, value in values.items():
            setattr(run, key, value)
        db.session.commit()
        return True
    return False


def _train(app, run_id, project_id, user_id, worker_id=None):
    with app.app_context():
        try:
            run = db.session.get(MlLabTrainingRun, run_id)
            if run is None:
                return
            # A worker whose lease was recovered must never take the job back
            # from the newer owner. This fences late/interrupted workers.
            if worker_id and (run.status != "running" or run.worker_id != worker_id):
                return
            attempt_number = run.attempts
            if worker_id is None:
                run.status = "running"
            run.progress = 5
            run.message = "Preparing your labelled images"
            run.started_at = run.started_at or datetime.utcnow()
            run.heartbeat_at = datetime.utcnow()
            db.session.commit()

            records = (
                db.session.query(MlLabImage, MlLabClass.name)
                .join(MlLabClass, MlLabClass.id == MlLabImage.class_id)
                .filter(MlLabImage.project_id == project_id, MlLabImage.user_id == user_id)
                .order_by(MlLabImage.id.asc())
                .all()
            )
            class_names = sorted({class_name for _, class_name in records})
            counts = {name: sum(1 for _, label in records if label == name) for name in class_names}
            if len(class_names) < 2:
                raise ValueError("Add images to at least two classes before training")
            if any(count < 5 for count in counts.values()):
                raise ValueError("Add at least 5 images to every class before training")

            x = np.stack([_features(record.storage_key) for record, _ in records])
            y = np.asarray([class_name for _, class_name in records])
            if not _set_status(run_id, expected_worker_id=worker_id, progress=35, message="Splitting the dataset for evaluation"):
                return

            x_train, x_test, y_train, y_test = train_test_split(
                x, y, test_size=0.2, random_state=42, stratify=y
            )
            if not _set_status(run_id, expected_worker_id=worker_id, progress=55, message="Training the image classifier"):
                return
            model = make_pipeline(
                StandardScaler(),
                SVC(kernel="rbf", C=3.0, gamma="scale", probability=True, random_state=42),
            )
            model.fit(x_train, y_train)
            if not _set_status(run_id, expected_worker_id=worker_id, progress=85, message="Evaluating and saving your model"):
                return

            predictions = model.predict(x_test)
            probabilities = model.predict_proba(x_test)
            accuracy = float(accuracy_score(y_test, predictions))
            validation_loss = float(log_loss(y_test, probabilities, labels=class_names))
            report = classification_report(
                y_test, predictions, labels=class_names, output_dict=True, zero_division=0
            )
            matrix = confusion_matrix(y_test, predictions, labels=class_names).tolist()

            model_suffix = f"-attempt-{attempt_number}" if worker_id else ""
            model_key = (
                f"users/{user_id}/projects/{project_id}/models/"
                f"run-{run_id}{model_suffix}.joblib"
            )
            # Refresh the lease immediately before the external write.
            db.session.refresh(run)
            if worker_id and (run.status != "running" or run.worker_id != worker_id):
                return
            artifact_buffer = BytesIO()
            joblib.dump(
                {"model": model, "class_names": class_names},
                artifact_buffer,
            )
            upload_bytes(
                model_key,
                artifact_buffer.getvalue(),
                "application/octet-stream",
            )

            run = db.session.get(MlLabTrainingRun, run_id)
            if worker_id and (
                run is None or run.status != "running" or run.worker_id != worker_id
            ):
                # Attempt-specific object keys prevent this stale worker from
                # overwriting the current attempt's artifact.
                try:
                    delete_objects(model_key)
                except Exception:
                    app.logger.exception("Could not remove stale model artifact for run %s", run_id)
                return
            if run is None:
                return
            run.status = "completed"
            run.progress = 100
            run.message = "Training completed"
            run.accuracy = accuracy
            run.loss = validation_loss
            run.model_key = model_key
            run.class_names = class_names
            run.metrics = {
                "total_images": len(records),
                "training_images": len(x_train),
                "validation_images": len(x_test),
                "class_counts": counts,
                "classification_report": report,
                "confusion_matrix": matrix,
            }
            run.completed_at = datetime.utcnow()
            run.worker_id = None
            run.heartbeat_at = None
            project = run.project
            project.status = "trained"
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            marked_failed = _set_status(
                run_id,
                expected_worker_id=worker_id,
                status="failed",
                progress=100,
                message="Training could not be completed",
                error=str(exc)[:1000],
                completed_at=datetime.utcnow(),
                worker_id=None,
                heartbeat_at=None,
            )
            if marked_failed:
                project = db.session.get(MlLabProject, project_id)
                if project is not None:
                    previous_success = MlLabTrainingRun.query.filter_by(
                        project_id=project_id,
                        user_id=user_id,
                        status="completed",
                    ).count()
                    project.status = "trained" if previous_success else "draft"
                    db.session.commit()



def predict_image(model_key, file_stream):
    import io
    raw = file_stream.read(8 * 1024 * 1024 + 1)
    if not raw or len(raw) > 8 * 1024 * 1024:
        raise ValueError("Choose a non-empty image up to 8 MB")
    with Image.open(io.BytesIO(raw)) as source:
        if source.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Use a JPG, PNG or WEBP image")
        if source.width * source.height > 25_000_000:
            raise ValueError("Image dimensions are too large")
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((224, 224), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (224, 224), (255, 255, 255))
        canvas.paste(image, ((224 - image.width) // 2, (224 - image.height) // 2))
        image = canvas.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
        values = np.asarray(image, dtype=np.float32).reshape(1, -1) / 255.0
    bundle_bytes = download_bytes(model_key)
    bundle = joblib.load(BytesIO(bundle_bytes))
    model = bundle["model"]
    probabilities = model.predict_proba(values)[0]
    ranked = sorted(
        [{"class_name": str(name), "confidence": float(score)} for name, score in zip(model.classes_, probabilities)],
        key=lambda item: item["confidence"],
        reverse=True,
    )
    return {"predicted_class": ranked[0]["class_name"], "confidence": ranked[0]["confidence"], "predictions": ranked}
