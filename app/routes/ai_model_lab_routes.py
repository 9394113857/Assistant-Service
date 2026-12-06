from datetime import datetime, timedelta
import base64

import os

import requests
from flask import Blueprint, jsonify, request, send_file
from io import BytesIO
from werkzeug.utils import secure_filename
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required

from app.extensions import db
from app.models.ml_lab_project import MlLabProject
from app.models.ml_lab_class import MlLabClass
from app.models.ml_lab_session import MlLabSession
from app.models.ml_lab_image import MlLabImage
from app.models.ml_lab_training_run import MlLabTrainingRun
from app.models.ml_lab_storage_deletion import MlLabStorageDeletion
from app.services.ml_lab_image_storage import process_and_store_image, fetch_and_process_image_url, fetch_image_bytes_from_url, make_prediction_preview, open_image, delete_image_files, delete_project_files, ImageValidationError
from app.services.ml_lab_storage import (
    StorageConfigurationError,
    StorageOperationError,
    delete_objects,
    delete_prefix,
)
from app.services.ml_lab_training import predict_image

ai_model_lab_bp = Blueprint("ai_model_lab", __name__)
SESSION_TTL_HOURS = 12
AUTH_SERVICE_URL = os.getenv(
    "AUTH_SERVICE_URL",
    "https://backend-auth-service-ks6f.onrender.com",
).rstrip("/")


def _authenticated_user():
    """Resolve the owner from a verified JWT and validate it with Auth Service."""
    identity = get_jwt_identity()
    try:
        user_id = int(identity)
    except (TypeError, ValueError):
        return None, (jsonify({"error": "Invalid authenticated identity"}), 401)

    if str(get_jwt().get("role", "user")).lower() != "user":
        return None, (jsonify({"error": "AI Model Lab is available to user accounts only"}), 403)

    token = request.headers.get("Authorization", "")
    try:
        response = requests.get(
            f"{AUTH_SERVICE_URL}/api/v1/auth/profile",
            headers={"Authorization": token},
            timeout=5,
        )
    except requests.RequestException:
        return None, (jsonify({
            "error": "Authentication service is temporarily unavailable",
            "code": "AUTH_SERVICE_UNAVAILABLE",
        }), 503)

    if response.status_code != 200:
        return None, (jsonify({"error": "Your login session is no longer valid"}), 401)

    try:
        profile = response.json()
    except ValueError:
        return None, (jsonify({"error": "Authentication response was invalid"}), 503)

    try:
        profile_user_id = int(profile.get("user_id"))
    except (AttributeError, TypeError, ValueError):
        return None, (jsonify({"error": "Authentication identity could not be verified"}), 503)

    if profile_user_id != user_id or str(profile.get("role", "user")).lower() != "user":
        return None, (jsonify({"error": "AI Model Lab is available to user accounts only"}), 403)

    return user_id, None


def _active_session(user_id, create=False):
    now = datetime.utcnow()
    session = (
        MlLabSession.query
        .filter_by(user_id=user_id, status="active")
        .order_by(MlLabSession.created_at.desc())
        .first()
    )
    if session and session.expires_at <= now:
        # Session expiry ends authentication context only; projects belong to
        # the durable user account and must survive.
        session.status = "ended"
        session.ended_at = now
        db.session.flush()
        session = None

    if session is None and create:
        session = MlLabSession(
            user_id=user_id,
            status="active",
            expires_at=now + timedelta(hours=SESSION_TTL_HOURS),
        )
        db.session.add(session)
        db.session.flush()

    return session



def _process_storage_deletion(deletion_id):
    """Attempt queued private-object cleanup; failed jobs remain retryable."""
    deletion = db.session.get(MlLabStorageDeletion, deletion_id)
    if deletion is None or deletion.status == "completed":
        return True
    try:
        if deletion.storage_prefix:
            delete_prefix(deletion.storage_prefix)
        elif deletion.object_keys:
            delete_objects(*deletion.object_keys)
        deletion.status = "completed"
        deletion.processed_at = datetime.utcnow()
        deletion.last_error = None
        db.session.commit()
        return True
    except (StorageConfigurationError, StorageOperationError) as exc:
        deletion.attempts += 1
        deletion.last_error = str(exc)[:1000]
        db.session.commit()
        return False


def _queue_storage_deletion(object_keys=None, storage_prefix=None):
    deletion = MlLabStorageDeletion(
        object_keys=object_keys or [],
        storage_prefix=storage_prefix,
        status="pending",
    )
    db.session.add(deletion)
    return deletion

def _retry_pending_storage_deletions(limit=10):
    pending = (
        MlLabStorageDeletion.query
        .filter_by(status="pending")
        .order_by(MlLabStorageDeletion.created_at.asc())
        .limit(limit)
        .all()
    )
    for deletion in pending:
        _process_storage_deletion(deletion.id)



def _project_payload(project):
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "task_type": project.task_type,
        "status": project.status,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
    }


@ai_model_lab_bp.get("/session/current")
@jwt_required()
def current_session():
    user_id, error = _authenticated_user()
    if error:
        return error

    session = _active_session(user_id, create=True)
    db.session.commit()
    _retry_pending_storage_deletions()
    return jsonify({
        "session": {
            "id": session.id,
            "status": session.status,
            "expires_at": session.expires_at.isoformat(),
        },
        "projects": [
            _project_payload(project)
            for project in MlLabProject.query.filter_by(
                user_id=user_id,
            ).order_by(MlLabProject.created_at.desc()).all()
        ],
        "retention": "permanent",
    }), 200


@ai_model_lab_bp.get("/projects")
@jwt_required()
def list_projects():
    user_id, error = _authenticated_user()
    if error:
        return error

    _retry_pending_storage_deletions()
    projects = (
        MlLabProject.query
        .filter_by(user_id=user_id)
        .order_by(MlLabProject.created_at.desc())
        .all()
    )
    return jsonify({
        "items": [_project_payload(project) for project in projects],
        "retention": "permanent",
    }), 200


@ai_model_lab_bp.post("/projects")
@jwt_required()
def create_project():
    user_id, error = _authenticated_user()
    if error:
        return error

    data = request.get_json(silent=True) or {}
    name = data.get("name")
    description = data.get("description", "")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Project name is required"}), 400
    if len(name.strip()) > 120:
        return jsonify({"error": "Project name must be 120 characters or fewer"}), 400
    if not isinstance(description, str) or len(description) > 500:
        return jsonify({"error": "Description must be 500 characters or fewer"}), 400

    session = _active_session(user_id, create=True)
    project = MlLabProject(
        session_id=session.id,
        user_id=user_id,
        name=name.strip(),
        description=description.strip(),
        task_type="image_classification",
        status="draft",
    )
    db.session.add(project)
    db.session.commit()
    return jsonify({
        "message": "AI Model Lab project created",
        "project": _project_payload(project),
    }), 201


@ai_model_lab_bp.get("/projects/<int:project_id>/classes")
@jwt_required()
def list_classes(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error

    project = MlLabProject.query.filter_by(
        id=project_id, user_id=user_id
    ).first()
    if project is None:
        return jsonify({"error": "Project not found"}), 404

    return jsonify({"items": [{
        "id": item.id,
        "name": item.name,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    } for item in project.classes]}), 200


@ai_model_lab_bp.post("/projects/<int:project_id>/classes")
@jwt_required()
def create_class(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error

    data = request.get_json(silent=True) or {}
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Class name is required"}), 400
    name = name.strip()
    if len(name) > 60:
        return jsonify({"error": "Class name must be 60 characters or fewer"}), 400

    project = MlLabProject.query.filter_by(
        id=project_id, user_id=user_id
    ).first()
    if project is None:
        return jsonify({"error": "Project not found"}), 404

    duplicate = MlLabClass.query.filter(
        MlLabClass.project_id == project.id,
        db.func.lower(MlLabClass.name) == name.lower(),
    ).first()
    if duplicate:
        return jsonify({"error": "A class with this name already exists"}), 409
    if len(project.classes) >= 20:
        return jsonify({"error": "A project can contain at most 20 classes"}), 400

    item = MlLabClass(project_id=project.id, user_id=user_id, name=name)
    db.session.add(item)
    db.session.commit()
    return jsonify({
        "message": "Class created",
        "class": {"id": item.id, "name": item.name, "created_at": item.created_at.isoformat()},
    }), 201


@ai_model_lab_bp.delete("/classes/<int:class_id>")
@jwt_required()
def delete_class(class_id):
    user_id, error = _authenticated_user()
    if error:
        return error

    item = MlLabClass.query.filter_by(id=class_id, user_id=user_id).first()
    if item is None:
        return jsonify({"error": "Class not found"}), 404
    project = _owned_project(user_id, item.project_id)
    if project is None:
        return jsonify({"error": "Class not found"}), 404

    images = MlLabImage.query.filter_by(class_id=item.id, user_id=user_id).all()
    keys = [
        key
        for image in images
        for key in (image.storage_key, image.thumbnail_key)
        if key
    ]
    deletion = _queue_storage_deletion(object_keys=keys)
    db.session.delete(item)
    db.session.commit()

    cleaned = _process_storage_deletion(deletion.id)
    return jsonify({
        "message": "Class deleted" if cleaned else "Class deleted; private file cleanup is queued for retry",
        "storage_cleanup": "completed" if cleaned else "pending",
    }), 200 if cleaned else 202


@ai_model_lab_bp.delete("/projects/<int:project_id>")
@jwt_required()
def delete_project(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error

    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404

    deletion = _queue_storage_deletion(
        storage_prefix=f"users/{user_id}/projects/{project.id}"
    )
    db.session.delete(project)
    db.session.commit()

    cleaned = _process_storage_deletion(deletion.id)
    return jsonify({
        "message": "Project deleted" if cleaned else "Project deleted; private file cleanup is queued for retry",
        "storage_cleanup": "completed" if cleaned else "pending",
    }), 200 if cleaned else 202


@ai_model_lab_bp.delete("/session/current")
@jwt_required()
def end_current_session():
    user_id, error = _authenticated_user()
    if error:
        return error

    sessions = MlLabSession.query.filter_by(
        user_id=user_id,
        status="active",
    ).all()
    now = datetime.utcnow()
    for session in sessions:
        session.status = "ended"
        session.ended_at = now
    db.session.commit()

    return jsonify({
        "message": "AI Model Lab session ended; projects and files were preserved",
        "sessions_ended": len(sessions),
        "projects_preserved": MlLabProject.query.filter_by(user_id=user_id).count(),
    }), 200


def _owned_project(user_id, project_id):
    return MlLabProject.query.filter_by(
        id=project_id, user_id=user_id
    ).first()


@ai_model_lab_bp.post("/projects/<int:project_id>/classes/<int:class_id>/images")
@jwt_required()
def upload_class_image(project_id, class_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404
    item = MlLabClass.query.filter_by(
        id=class_id, project_id=project_id, user_id=user_id
    ).first()
    if item is None:
        return jsonify({"error": "Class not found"}), 404
    if "image" not in request.files:
        return jsonify({"error": "Choose an image to upload"}), 400
    if request.content_length and request.content_length > 9 * 1024 * 1024:
        return jsonify({"error": "Upload request is too large; each image must be 8 MB or smaller"}), 413
    if MlLabImage.query.filter_by(class_id=class_id, user_id=user_id).count() >= 100:
        return jsonify({"error": "A class can contain at most 100 images"}), 400
    upload = request.files["image"]
    try:
        processed = process_and_store_image(upload.stream, user_id, project_id)
    except ImageValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except (StorageConfigurationError, StorageOperationError):
        return jsonify({"error": "Private image storage is temporarily unavailable"}), 503
    filename = secure_filename(upload.filename or "uploaded-image")[:255] or "uploaded-image"
    record = MlLabImage(
        project_id=project_id,
        class_id=class_id,
        user_id=user_id,
        storage_key=processed["storage_key"],
        thumbnail_key=processed["thumbnail_key"],
        original_filename=filename,
        width=processed["width"],
        height=processed["height"],
        file_size=processed["file_size"],
    )
    db.session.add(record)
    db.session.commit()
    return jsonify({
        "message": "Image uploaded and normalized",
        "image": {
            "id": record.id,
            "class_id": class_id,
            "filename": record.original_filename,
            "width": record.width,
            "height": record.height,
            "file_size": record.file_size,
            "thumbnail_url": f"/api/v1/ml-lab/images/{record.id}/thumbnail",
        },
    }), 201



@ai_model_lab_bp.post("/projects/<int:project_id>/classes/<int:class_id>/image-urls")
@jwt_required()
def import_class_image_url(project_id, class_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404
    item = MlLabClass.query.filter_by(
        id=class_id, project_id=project_id, user_id=user_id
    ).first()
    if item is None:
        return jsonify({"error": "Class not found"}), 404
    data = request.get_json(silent=True) or {}
    source_url = data.get("url")
    if not isinstance(source_url, str) or not source_url.strip():
        return jsonify({"error": "Paste an image URL"}), 400
    source_url = source_url.strip()
    if len(source_url) > 2048:
        return jsonify({"error": "Image URL must be 2048 characters or fewer"}), 400
    if MlLabImage.query.filter_by(class_id=class_id, user_id=user_id).count() >= 100:
        return jsonify({"error": "A class can contain at most 100 images"}), 400
    try:
        processed, filename = fetch_and_process_image_url(source_url, user_id, project_id)
    except ImageValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except (StorageConfigurationError, StorageOperationError):
        return jsonify({"error": "Private image storage is temporarily unavailable"}), 503
    record = MlLabImage(
        project_id=project_id,
        class_id=class_id,
        user_id=user_id,
        storage_key=processed["storage_key"],
        thumbnail_key=processed["thumbnail_key"],
        original_filename=secure_filename(filename)[:255] or "web-image",
        source_url=source_url,
        width=processed["width"],
        height=processed["height"],
        file_size=processed["file_size"],
    )
    db.session.add(record)
    db.session.commit()
    return jsonify({
        "message": "Web image imported, normalized and saved privately",
        "image": {
            "id": record.id,
            "class_id": class_id,
            "filename": record.original_filename,
            "source_url": record.source_url,
            "width": record.width,
            "height": record.height,
            "file_size": record.file_size,
            "thumbnail_url": f"/api/v1/ml-lab/images/{record.id}/thumbnail",
        },
    }), 201


@ai_model_lab_bp.get("/projects/<int:project_id>/images")
@jwt_required()
def list_project_images(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    if _owned_project(user_id, project_id) is None:
        return jsonify({"error": "Project not found"}), 404
    rows = (
        db.session.query(MlLabImage, MlLabClass.name)
        .join(MlLabClass, MlLabClass.id == MlLabImage.class_id)
        .filter(MlLabImage.project_id == project_id, MlLabImage.user_id == user_id)
        .order_by(MlLabImage.created_at.desc())
        .all()
    )
    return jsonify({"items": [{
        "id": image.id,
        "class_id": image.class_id,
        "class_name": class_name,
        "filename": image.original_filename,
        "source_url": image.source_url,
        "width": image.width,
        "height": image.height,
        "file_size": image.file_size,
        "thumbnail_url": f"/api/v1/ml-lab/images/{image.id}/thumbnail",
        "created_at": image.created_at.isoformat(),
    } for image, class_name in rows]}), 200


@ai_model_lab_bp.get("/images/<int:image_id>/thumbnail")
@jwt_required()
def get_image_thumbnail(image_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    image = MlLabImage.query.filter_by(id=image_id, user_id=user_id).first()
    if image is None or _owned_project(user_id, image.project_id) is None:
        return jsonify({"error": "Image not found"}), 404
    try:
        thumbnail = open_image(image.thumbnail_key)
        output = BytesIO()
        thumbnail.save(output, format="JPEG")
        output.seek(0)
        return send_file(output, mimetype="image/jpeg", max_age=0)
    except FileNotFoundError:
        return jsonify({"error": "Image preview is no longer available"}), 410
    except (OSError, ImageValidationError):
        return jsonify({"error": "Image preview could not be read"}), 410
    except (StorageConfigurationError, StorageOperationError):
        return jsonify({"error": "Private image storage is temporarily unavailable"}), 503


@ai_model_lab_bp.delete("/images/<int:image_id>")
@jwt_required()
def delete_project_image(image_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    image = MlLabImage.query.filter_by(id=image_id, user_id=user_id).first()
    if image is None:
        return jsonify({"error": "Image not found"}), 404
    project = _owned_project(user_id, image.project_id)
    if project is None:
        return jsonify({"error": "Image not found"}), 404
    deletion = _queue_storage_deletion(
        object_keys=[image.storage_key, image.thumbnail_key]
    )
    db.session.delete(image)
    db.session.commit()

    cleaned = _process_storage_deletion(deletion.id)
    return jsonify({
        "message": "Image removed from dataset" if cleaned else "Image removed; private file cleanup is queued for retry",
        "storage_cleanup": "completed" if cleaned else "pending",
    }), 200 if cleaned else 202


@ai_model_lab_bp.post("/projects/<int:project_id>/train")
@jwt_required()
def train_project(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404
    active = MlLabTrainingRun.query.filter(
        MlLabTrainingRun.project_id == project_id,
        MlLabTrainingRun.user_id == user_id,
        MlLabTrainingRun.status.in_(["queued", "running"]),
    ).first()
    if active:
        return jsonify({"error": "Training is already running", "run_id": active.id}), 409
    rows = (
        db.session.query(MlLabClass.id, MlLabClass.name, db.func.count(MlLabImage.id))
        .outerjoin(MlLabImage, MlLabImage.class_id == MlLabClass.id)
        .filter(MlLabClass.project_id == project_id, MlLabClass.user_id == user_id)
        .group_by(MlLabClass.id, MlLabClass.name)
        .all()
    )
    if len(rows) < 2:
        return jsonify({"error": "Create at least two classes before training"}), 400
    insufficient = [{"class_name": name, "images": count} for _, name, count in rows if count < 5]
    if insufficient:
        return jsonify({
            "error": "Add at least 5 images to every class before training",
            "classes": insufficient,
        }), 400
    run = MlLabTrainingRun(project_id=project_id, user_id=user_id)
    db.session.add(run)
    project.status = "training"
    db.session.commit()
    return jsonify({"message": "Training queued", "run_id": run.id, "status": run.status}), 202


@ai_model_lab_bp.get("/projects/<int:project_id>/training-runs/latest")
@jwt_required()
def get_latest_project_training_run(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404
    run = (
        MlLabTrainingRun.query
        .filter_by(project_id=project_id, user_id=user_id)
        .order_by(MlLabTrainingRun.created_at.desc(), MlLabTrainingRun.id.desc())
        .first()
    )
    return jsonify({"run": _training_run_payload(run) if run else None}), 200


def _training_run_payload(run):
    return {
        "id": run.id,
        "project_id": run.project_id,
        "status": run.status,
        "progress": run.progress,
        "message": run.message,
        "accuracy": run.accuracy,
        "loss": run.loss,
        "class_names": run.class_names,
        "metrics": run.metrics,
        "error": run.error,
        "created_at": run.created_at.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


@ai_model_lab_bp.get("/training-runs/<int:run_id>")
@jwt_required()
def get_training_run(run_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    run = MlLabTrainingRun.query.filter_by(id=run_id, user_id=user_id).first()
    if run is None or _owned_project(user_id, run.project_id) is None:
        return jsonify({"error": "Training run not found"}), 404
    return jsonify(_training_run_payload(run)), 200


@ai_model_lab_bp.post("/projects/<int:project_id>/predict")
@jwt_required()
def predict_project_image(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error
    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404
    run = MlLabTrainingRun.query.filter_by(
        project_id=project_id, user_id=user_id, status="completed"
    ).order_by(MlLabTrainingRun.completed_at.desc()).first()
    if run is None or not run.model_key:
        return jsonify({"error": "Train this project before testing new images"}), 409
    upload = request.files.get("image")
    if upload is None:
        return jsonify({"error": "Choose an image to test"}), 400
    try:
        prediction = predict_image(run.model_key, upload.stream)
    except (ValueError, OSError, FileNotFoundError) as exc:
        return jsonify({"error": str(exc)}), 400
    except (StorageConfigurationError, StorageOperationError):
        return jsonify({"error": "Private model storage is temporarily unavailable"}), 503
    return jsonify(prediction), 200


@ai_model_lab_bp.post("/projects/<int:project_id>/predict-url")
@jwt_required()
def predict_project_image_url(project_id):
    """Classify a URL image in memory; never add it to the training dataset."""
    user_id, error = _authenticated_user()
    if error:
        return error
    project = _owned_project(user_id, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404
    run = MlLabTrainingRun.query.filter_by(
        project_id=project_id, user_id=user_id, status="completed"
    ).order_by(MlLabTrainingRun.completed_at.desc()).first()
    if run is None or not run.model_key:
        return jsonify({"error": "Train this project before testing new images"}), 409

    data = request.get_json(silent=True) or {}
    source_url = data.get("url")
    if not isinstance(source_url, str) or not source_url.strip():
        return jsonify({"error": "Paste a webpage or direct image URL"}), 400
    source_url = source_url.strip()
    if len(source_url) > 2048:
        return jsonify({"error": "Image URL must be 2048 characters or fewer"}), 400

    try:
        image_bytes, filename = fetch_image_bytes_from_url(source_url)
        preview_bytes = make_prediction_preview(image_bytes)
        prediction = predict_image(run.model_key, BytesIO(image_bytes))
    except ImageValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except (ValueError, OSError, FileNotFoundError) as exc:
        return jsonify({"error": str(exc)}), 400
    except (StorageConfigurationError, StorageOperationError):
        return jsonify({"error": "Private model storage is temporarily unavailable"}), 503

    prediction["source"] = "url"
    prediction["filename"] = filename
    prediction["dataset_saved"] = False
    prediction["preview_data_url"] = (
        "data:image/jpeg;base64," + base64.b64encode(preview_bytes).decode("ascii")
    )
    return jsonify(prediction), 200
