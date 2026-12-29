import hashlib
import secrets
from datetime import datetime, timedelta

from app.extensions import db
from app.models.guest_conversation_owner import GuestConversationOwner

GUEST_TOKEN_TTL_DAYS = 30


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_guest_conversation_token():
    token = secrets.token_urlsafe(32)
    owner = GuestConversationOwner(
        token_hash=_token_hash(token),
        expires_at=datetime.utcnow() + timedelta(days=GUEST_TOKEN_TTL_DAYS),
    )
    db.session.add(owner)
    db.session.commit()
    return token, owner


def resolve_guest_conversation_owner(token):
    if not isinstance(token, str) or not token or len(token) > 256:
        return None
    owner = GuestConversationOwner.query.filter_by(token_hash=_token_hash(token)).first()
    if owner is None or owner.revoked_at is not None or owner.expires_at <= datetime.utcnow():
        return None
    return owner
