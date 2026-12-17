import os
import json
import html
import logging
from logging.handlers import TimedRotatingFileHandler

from flask import Flask, jsonify, request
from .config import Config
from .extensions import db, migrate, jwt
from flask_cors import CORS

# ✅ IMPORTANT: Import models so Alembic detects them
from .models.chat_session import ChatSession
from .models.chat_message import ChatMessage
from .models.assistant_training_log import AssistantTrainingLog
from .models.ml_lab_session import MlLabSession
from .models.ml_lab_project import MlLabProject
from .models.ml_lab_class import MlLabClass
from .models.ml_lab_image import MlLabImage
from .models.ml_lab_training_run import MlLabTrainingRun


def create_app(testing: bool = False, database_url: str | None = None):
    app = Flask(__name__)

    # --------------------------
    # Base Config
    # --------------------------
    app.config.from_object(Config)

    # 🔥 DEBUG PRINT (CRITICAL)
    # print("🔥 ACTIVE DATABASE:", app.config["SQLALCHEMY_DATABASE_URI"])

    if testing:
        app.config["TESTING"] = True
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
        app.config["SECRET_KEY"] = "test-secret"
        app.config["JWT_SECRET_KEY"] = "test-jwt-secret"

    # Allow isolated PostgreSQL integration tests while preserving the
    # in-memory SQLite default for the regular unit-test suite.
    if database_url:
        app.config["SQLALCHEMY_DATABASE_URI"] = database_url

    # --------------------------
    # Extensions
    # --------------------------
    CORS(app)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)

    # --------------------------
    # 🔥 Load ML Model at Startup
    # --------------------------
    from .services.ml_model_loader import load_model
    load_model()

    # --------------------------
    # Logging Setup
    # --------------------------
    # Unit/integration tests create many Flask app instances that share the
    # same named logger. Avoid opening a file handler in test mode; otherwise
    # each app factory call can leak an unused assistant.log descriptor.
    if not testing:
        logs_path = os.path.join(os.getcwd(), "logs")
        os.makedirs(logs_path, exist_ok=True)

        log_file = os.path.join(logs_path, "assistant.log")

        if not any(isinstance(existing, TimedRotatingFileHandler) for existing in app.logger.handlers):
            handler = TimedRotatingFileHandler(
                log_file,
                when="midnight",
                interval=1,
                backupCount=30,
                encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s"
            ))
            app.logger.addHandler(handler)

    app.logger.setLevel(logging.INFO)
    app.logger.info("Assistant service starting...")

    # --------------------------
    # Log Every Request
    # --------------------------
    @app.before_request
    def log_request():
        app.logger.info(
            f"Incoming {request.method} {request.path}"
        )

    @app.after_request
    def log_response(response):
        app.logger.info(
            f"Response {response.status}"
        )
        return response

    # --------------------------
    # Register Routes
    # --------------------------
    from .routes.assistant_routes import assistant_bp
    from .routes.ai_model_lab_routes import ai_model_lab_bp
    app.register_blueprint(assistant_bp, url_prefix="/api/v1/assistant")
    app.register_blueprint(ai_model_lab_bp, url_prefix="/api/v1/ml-lab")

    # Start the DB-backed training poller only outside test mode.
    from .services.ml_lab_training_worker import start_training_worker
    start_training_worker(app)

    # --------------------------
    # Build metadata and Health Check
    # --------------------------
    def get_build_info():
        metadata_path = os.path.join(os.getcwd(), "build_info.json")
        try:
            with open(metadata_path, encoding="utf-8") as metadata_file:
                info = json.load(metadata_file)
        except (OSError, json.JSONDecodeError):
            info = {
                "version": os.getenv("APP_VERSION", "unknown"),
                "commit": os.getenv("APP_COMMIT", "unknown"),
                "branch": os.getenv("APP_BRANCH", "unknown"),
                "build_time_utc": os.getenv("BUILD_TIME_UTC", "unknown"),
                "build_time_ist": os.getenv("BUILD_TIME_IST", "unknown"),
            }

        # Report the model actually loaded by this process, not merely the
        # model identity copied into build metadata during image creation.
        from .services.ml_model_loader import get_model
        from .services.ml_intent_scope import get_model_classes

        loaded_model, loaded_model_id = get_model()
        info["model_id"] = loaded_model_id
        info["model_loaded"] = loaded_model is not None
        info["model_classes"] = list(get_model_classes(loaded_model) or ()) if loaded_model else []
        if loaded_model is not None:
            manifest_path = os.path.join(os.getcwd(), "models", "model_manifest.json")
            try:
                with open(manifest_path, encoding="utf-8") as manifest_file:
                    manifest = json.load(manifest_file)
                info["artifact_sha256"] = manifest.get("artifact", {}).get("sha256", "unknown")
            except (OSError, json.JSONDecodeError):
                info.setdefault("artifact_sha256", "legacy-unavailable")
        else:
            info["artifact_sha256"] = "unloaded"
        return info

    @app.get("/")
    def health():
        info = get_build_info()
        payload = {"status": "UP", "service": "Assistant Service", "build": info}
        if "text/html" in request.headers.get("Accept", ""):
            return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Assistant Service</title><style>
body {{font-family:Arial,sans-serif;background:#0f172a;color:#e2e8f0;text-align:center;padding:48px 16px}}
main {{display:inline-block;text-align:left;background:#1e293b;padding:28px 36px;border-radius:12px;max-width:720px}}
h1 {{color:#38bdf8}} .up {{color:#22c55e;font-weight:bold}} .label {{color:#94a3b8}} code {{overflow-wrap:anywhere}}
</style></head><body><main><h1>🚀 Assistant Service</h1><p class="up">🟢 UP</p>
<p><span class="label">Version:</span> {html.escape(str(info.get("version", "unknown")))}</p>
<p><span class="label">Commit:</span> <code>{html.escape(str(info.get("commit", "unknown")))}</code></p>
<p><span class="label">Branch:</span> {html.escape(str(info.get("branch", "unknown")))}</p>
<p><span class="label">Model:</span> {html.escape(str(info.get("model_id", "unknown")))}</p>
<p><span class="label">Model Loaded:</span> {html.escape(str(info.get("model_loaded", False)))}</p>
<p><span class="label">UTC:</span> {html.escape(str(info.get("build_time_utc", "unknown")))}</p>
<p><span class="label">IST:</span> {html.escape(str(info.get("build_time_ist", "unknown")))}</p>
</main></body></html>'''
        return jsonify(payload), 200

    app.logger.info("Assistant service started successfully.")
    return app


# Flow:-
# create_app()
#      ↓
# load_model()
#      ↓
# If model file exists → load into memory
# If not → fallback to rule-based
