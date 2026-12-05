from datetime import datetime
from app.extensions import db


class MlLabProject(db.Model):
    __tablename__ = "ml_lab_projects"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer,
        db.ForeignKey("ml_lab_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id = db.Column(db.Integer, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(500), nullable=False, default="")
    task_type = db.Column(
        db.String(40),
        nullable=False,
        default="image_classification",
    )
    status = db.Column(db.String(20), nullable=False, default="draft")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    classes = db.relationship(
        "MlLabClass",
        backref="project",
        cascade="all, delete-orphan",
        lazy=True,
    )
