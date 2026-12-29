from datetime import datetime
from app.extensions import db


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"
    __table_args__ = (
        db.Index("ix_chat_sessions_user_updated", "user_id", "updated_at", "id"),
        db.Index("ix_chat_sessions_guest_owner_updated", "guest_owner_id", "updated_at", "id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # NULL for guest sessions and populated only from a verified JWT.
    user_id = db.Column(db.Integer, nullable=True)
    # Opaque UUID identifies one conversation; it is never an auth credential.
    conversation_id = db.Column(db.String(36), nullable=True, unique=True, index=True)
    title = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    archived_at = db.Column(db.DateTime, nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    guest_owner_id = db.Column(
        db.Integer,
        db.ForeignKey("guest_conversation_owners.id", ondelete="SET NULL"),
        nullable=True,
    )

    messages = db.relationship("ChatMessage", backref="session", lazy=True)
