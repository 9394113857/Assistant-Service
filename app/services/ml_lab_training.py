import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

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
from app.services.ml_lab_image_storage import open_image

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ml-lab-train")


def _features(storage_key):
    image = open_image(storage_key).convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    values = np.asarray(image, dtype=np.float32).reshape(-1) / 255.0
    return values


def _set_status(run_id, **values):
    run = db.session.get(MlLabTrainingRun, run_id)
    if run:
        for key, value in values.items():
            setattr(run, key, value)
        db.session.commit()


def _train(app, run_id, project_id, user_id):
    with app.app_context():
        try:
            run = db.session.get(MlLabTrainingRun, run_id)
            if run is None:
                return
            run.status = "running"
            run.progress = 5
            run.message = "Preparing your labelled images"
            run.started_at = datetime.utcnow()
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
            _set_status(run_id, progress=35, message="Splitting the dataset for evaluation")

            x_train, x_test, y_train, y_test = train_test_split(
                x, y, test_size=0.2, random_state=42, stratify=y
            )
            _set_status(run_id, progress=55, message="Training the image classifier")
            model = make_pipeline(
                StandardScaler(),
                SVC(kernel="rbf", C=3.0, gamma="scale", probability=True, random_state=42),
            )
            model.fit(x_train, y_train)
            _set_status(run_id, progress=85, message="Evaluating and saving your model")

            predictions = model.predict(x_test)
            probabilities = model.predict_proba(x_test)
            accuracy = float(accuracy_score(y_test, predictions))
            validation_loss = float(log_loss(y_test, probabilities, labels=class_names))
            report = classification_report(
                y_test, predictions, labels=class_names, output_dict=True, zero_division=0
            )
            matrix = confusion_matrix(y_test, predictions, labels=class_names).tolist()

            root = Path(os.getenv("ML_LAB_TEMP_DIR", "/tmp/ai-model-lab")).resolve()
            artifact_dir = root / "users" / str(user_id) / "projects" / str(project_id) / "models"
            artifact_dir.mkdir(parents=True, exist_ok=True)
            model_key = f"users/{user_id}/projects/{project_id}/models/run-{run_id}.joblib"
            joblib.dump({"model": model, "class_names": class_names}, root / model_key)

            run = db.session.get(MlLabTrainingRun, run_id)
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
            project = run.project
            project.status = "trained"
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            _set_status(
                run_id,
                status="failed",
                progress=100,
                message="Training could not be completed",
                error=str(exc)[:1000],
                completed_at=datetime.utcnow(),
            )


def start_training(app, run_id, project_id, user_id):
    _executor.submit(_train, app, run_id, project_id, user_id)


def predict_image(model_key, file_stream):
    root = Path(os.getenv("ML_LAB_TEMP_DIR", "/tmp/ai-model-lab")).resolve()
    artifact_path = (root / model_key).resolve()
    if root not in artifact_path.parents or not artifact_path.is_file():
        raise FileNotFoundError("The trained model is no longer available in this temporary session")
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
    bundle = joblib.load(artifact_path)
    model = bundle["model"]
    probabilities = model.predict_proba(values)[0]
    ranked = sorted(
        [{"class_name": str(name), "confidence": float(score)} for name, score in zip(model.classes_, probabilities)],
        key=lambda item: item["confidence"],
        reverse=True,
    )
    return {"predicted_class": ranked[0]["class_name"], "confidence": ranked[0]["confidence"], "predictions": ranked}
