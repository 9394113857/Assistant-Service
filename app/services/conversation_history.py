import base64
from datetime import datetime

from sqlalchemy import func

from app.extensions import db
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MESSAGE_PAGE_SIZE = 100


def _encode_cursor(created_at, row_id):
    raw = f"{created_at.isoformat()}|{row_id}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor):
    if not cursor:
        return None
    if not isinstance(cursor, str) or len(cursor) > 256:
        raise ValueError("Invalid cursor")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        timestamp, row_id = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8").rsplit("|", 1)
        return datetime.fromisoformat(timestamp), int(row_id)
    except (ValueError, TypeError, UnicodeError):
        raise ValueError("Invalid cursor")


def _page_size(value, default=DEFAULT_PAGE_SIZE, maximum=MAX_PAGE_SIZE):
    try:
        size = int(value) if value is not None else default
    except (TypeError, ValueError):
        raise ValueError("Invalid page size")
    if size < 1 or size > maximum:
        raise ValueError("Invalid page size")
    return size


def list_conversations(user_id=None, guest_owner_id=None, limit=None, cursor=None):
    size = _page_size(limit)
    decoded = _decode_cursor(cursor)
    query = (
        db.session.query(ChatSession, func.count(ChatMessage.id))
        .outerjoin(ChatMessage, ChatMessage.session_id == ChatSession.id)
        .filter(
            ChatSession.deleted_at.is_(None),
            ChatSession.conversation_id.is_not(None),
        )
    )
    query = query.filter(ChatSession.user_id == user_id) if user_id is not None else query.filter(ChatSession.guest_owner_id == guest_owner_id)
    if decoded:
        timestamp, row_id = decoded
        query = query.filter((ChatSession.updated_at < timestamp) | ((ChatSession.updated_at == timestamp) & (ChatSession.id < row_id)))
    rows = query.group_by(ChatSession.id).order_by(
        ChatSession.updated_at.desc(), ChatSession.id.desc()
    ).limit(size + 1).all()
    has_more = len(rows) > size
    rows = rows[:size]
    next_cursor = _encode_cursor(rows[-1][0].updated_at, rows[-1][0].id) if has_more and rows else None
    return [{
        "conversation_id": session.conversation_id,
        "title": session.title or "New conversation",
        "created_at": session.created_at.isoformat() if session.created_at else None,
        "updated_at": session.updated_at.isoformat() if session.updated_at else None,
        "archived": session.archived_at is not None,
        "message_count": message_count,
    } for session, message_count in rows], next_cursor, has_more


def get_conversation(user_id=None, guest_owner_id=None, conversation_id=None):
    query = ChatSession.query.filter_by(conversation_id=conversation_id, deleted_at=None)
    query = query.filter(ChatSession.user_id == user_id) if user_id is not None else query.filter(ChatSession.guest_owner_id == guest_owner_id)
    return query.first()


def list_messages(session, limit=None, cursor=None):
    size = _page_size(limit, default=MESSAGE_PAGE_SIZE, maximum=MESSAGE_PAGE_SIZE)
    decoded = _decode_cursor(cursor)
    query = ChatMessage.query.filter_by(session_id=session.id)
    if decoded:
        timestamp, row_id = decoded
        query = query.filter((ChatMessage.created_at < timestamp) | ((ChatMessage.created_at == timestamp) & (ChatMessage.id < row_id)))
    rows = query.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(size + 1).all()
    has_more = len(rows) > size
    rows = rows[:size]
    next_cursor = _encode_cursor(rows[-1].created_at, rows[-1].id) if has_more and rows else None
    rows.reverse()
    return [{"id": row.id, "role": row.role, "message": row.message, "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows], next_cursor, has_more
