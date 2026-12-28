from datetime import datetime
from app.extensions import db


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"

    # Primary key for each chat session
    id = db.Column(db.Integer, primary_key=True)

    # User ID is NULL for guest sessions and populated from a verified JWT
    # for authenticated sessions.
    user_id = db.Column(db.Integer, nullable=True)

    # Opaque UUID supplied by the client for one chat-widget conversation.
    # Nullable to preserve all historical sessions created before this change.
    conversation_id = db.Column(db.String(36), nullable=True, unique=True, index=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    messages = db.relationship(
        "ChatMessage",
        backref="session",
        lazy=True
    )
