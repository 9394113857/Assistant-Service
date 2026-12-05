from datetime import datetime
from app.extensions import db


class MlLabStorageDeletion(db.Model):
    __tablename__ = "ml_lab_storage_deletions"

    id = db.Column(db.Integer, primary_key=True)
    object_keys = db.Column(db.JSON, nullable=False, default=list)
    storage_prefix = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.String(1000), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    processed_at = db.Column(db.DateTime, nullable=True)
