from datetime import datetime, timedelta

import os

import requests
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required

from app.extensions import db
from app.models.ml_lab_project import MlLabProject
from app.models.ml_lab_class import MlLabClass
from app.models.ml_lab_session import MlLabSession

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
        # Expired temporary workspaces are deleted on the next authenticated
        # workspace request, providing a fallback if browser logout never ran.
        db.session.delete(session)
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
    return jsonify({
        "session": {
            "id": session.id,
            "status": session.status,
            "expires_at": session.expires_at.isoformat(),
        },
        "projects": [
            _project_payload(project)
            for project in MlLabProject.query.filter_by(
                session_id=session.id,
                user_id=user_id,
            ).order_by(MlLabProject.created_at.desc()).all()
        ],
        "retention": "temporary",
    }), 200


@ai_model_lab_bp.get("/projects")
@jwt_required()
def list_projects():
    user_id, error = _authenticated_user()
    if error:
        return error

    session = _active_session(user_id, create=False)
    if session is None:
        db.session.commit()
        return jsonify({"items": [], "retention": "temporary"}), 200

    projects = (
        MlLabProject.query
        .filter_by(session_id=session.id, user_id=user_id)
        .order_by(MlLabProject.created_at.desc())
        .all()
    )
    db.session.commit()
    return jsonify({
        "items": [_project_payload(project) for project in projects],
        "retention": "temporary",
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

    session = _active_session(user_id, create=False)
    if session is None:
        db.session.commit()
        return jsonify({"items": []}), 200

    project = MlLabProject.query.filter_by(
        id=project_id, user_id=user_id, session_id=session.id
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

    session = _active_session(user_id, create=False)
    if session is None:
        db.session.commit()
        return jsonify({"error": "Project not found"}), 404

    project = MlLabProject.query.filter_by(
        id=project_id, user_id=user_id, session_id=session.id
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
    project = MlLabProject.query.filter_by(id=item.project_id, user_id=user_id).first()
    if project is None:
        return jsonify({"error": "Class not found"}), 404

    db.session.delete(item)
    db.session.commit()
    return jsonify({"message": "Class deleted"}), 200


@ai_model_lab_bp.delete("/projects/<int:project_id>")
@jwt_required()
def delete_project(project_id):
    user_id, error = _authenticated_user()
    if error:
        return error

    project = MlLabProject.query.filter_by(
        id=project_id,
        user_id=user_id,
    ).first()
    if project is None:
        return jsonify({"error": "Project not found"}), 404

    db.session.delete(project)
    db.session.commit()
    return jsonify({"message": "Temporary project deleted"}), 200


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
    deleted_projects = 0
    for session in sessions:
        deleted_projects += len(session.projects)
        db.session.delete(session)
    db.session.commit()

    return jsonify({
        "message": "Temporary AI Model Lab workspace cleanup completed",
        "sessions_deleted": len(sessions),
        "projects_deleted": deleted_projects,
    }), 200
