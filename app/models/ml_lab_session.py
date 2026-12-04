from datetime import datetime
from app.extensions import db


class MlLabSession(db.Model):
    __tablename__ = "ml_lab_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="active", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    ended_at = db.Column(db.DateTime, nullable=True)

    projects = db.relationship(
        "MlLabProject",
        backref="session",
        cascade="all, delete-orphan",
        lazy=True,
    )
