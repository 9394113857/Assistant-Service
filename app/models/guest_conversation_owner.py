from datetime import datetime

from app.extensions import db


class GuestConversationOwner(db.Model):
    __tablename__ = "guest_conversation_owners"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    revoked_at = db.Column(db.DateTime, nullable=True)

    sessions = db.relationship("ChatSession", backref="guest_owner", lazy=True)
