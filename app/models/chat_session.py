from datetime import datetime

from sqlalchemy import Index, text

from app.extensions import db


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"
    __table_args__ = (
        Index(
            "uq_chat_sessions_guest_token_hash",
            "guest_token_hash",
            unique=True,
            postgresql_where=text("guest_token_hash IS NOT NULL"),
            sqlite_where=text("guest_token_hash IS NOT NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    # NULL identifies guest sessions; authenticated sessions use the verified
    # integer identity issued by backend-auth-service.
    user_id = db.Column(db.Integer, nullable=True)
    # SHA-256 digest of an opaque browser token. The raw token is never stored.
    guest_token_hash = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    messages = db.relationship(
        "ChatMessage",
        backref="session",
        lazy=True,
    )
