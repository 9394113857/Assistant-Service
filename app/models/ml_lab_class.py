from datetime import datetime
from app.extensions import db


class MlLabClass(db.Model):
    __tablename__ = "ml_lab_classes"
    __table_args__ = (
        db.UniqueConstraint("project_id", "name", name="uq_ml_lab_class_project_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(
        db.Integer,
        db.ForeignKey("ml_lab_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = db.Column(db.Integer, nullable=False, index=True)
    name = db.Column(db.String(60), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
