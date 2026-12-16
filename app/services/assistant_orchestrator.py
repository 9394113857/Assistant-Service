import hashlib
import logging
import re
import secrets

from flask import has_request_context, request
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.assistant_training_log import AssistantTrainingLog

from app.services.intent_service import detect_intent_with_source
from app.services.intent_registry import get_intent_handler
from app.services.followup_resolver import resolve_followup
from app.services.tool_router import get_chat_product_cards

CONFIDENCE_THRESHOLD = 0.60
GUEST_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{32,128}$")

logger = logging.getLogger(__name__)

# Account-specific commerce actions must remain protected for guest sessions.
LOGIN_REQUIRED_INTENTS = {
    "add_to_cart", "view_cart", "calculate_cart_discount", "update_cart_quantity", "remove_from_cart", "checkout", "checkout_confirm",
    "order", "show_orders", "track_order", "show_order_details",
    "cancel_order", "recommendation", "recommend_product",
}


def guest_login_message(intent):
    """Return a specific login prompt for private actions."""
    prompts = {
        "add_to_cart": "Please log in to add products to your cart.",
        "view_cart": "Please log in to view your cart.",
        "calculate_cart_discount": "Please log in to calculate a discount estimate for your cart.",
        "update_cart_quantity": "Please log in to update your cart.",
        "remove_from_cart": "Please log in to remove items from your cart.",
        "checkout": "Please log in to proceed with checkout.",
        "checkout_confirm": "Please log in before confirming checkout.",
        "cancel_order": "Please log in to cancel your order.",
        "show_order_details": "Please log in to view your order details.",
    }
    if intent in prompts:
        return prompts[intent]
    if intent in LOGIN_REQUIRED_INTENTS:
        return "Please log in to access your orders and personalized recommendations."
    return None


def hash_guest_token(guest_token):
    """Return a one-way digest; callers must never persist the raw token."""
    return hashlib.sha256(guest_token.encode("utf-8")).hexdigest()


def _resolve_guest_token(guest_token):
    if guest_token is None and has_request_context():
        payload = request.get_json(silent=True) or {}
        guest_token = payload.get("guest_token")

    if isinstance(guest_token, str) and GUEST_TOKEN_PATTERN.fullmatch(guest_token):
        return guest_token

    # Legacy clients receive a token in the response and can persist it for
    # their next turn. Until then each request gets an isolated session, never
    # the historical shared NULL-owned session.
    return secrets.token_urlsafe(32)


def _get_or_create_session(user_id, guest_token_hash=None):
    if user_id is None:
        query = ChatSession.query.filter_by(
            user_id=None,
            guest_token_hash=guest_token_hash,
        )
    else:
        query = ChatSession.query.filter_by(user_id=user_id)

    session = query.order_by(ChatSession.created_at.desc()).first()
    if session is not None:
        return session

    session = ChatSession(
        user_id=user_id,
        guest_token_hash=guest_token_hash if user_id is None else None,
    )
    db.session.add(session)
    try:
        db.session.commit()
        return session
    except IntegrityError:
        # A simultaneous first request with the same guest token may win the
        # unique-index race. Re-read that session rather than creating a second.
        db.session.rollback()
        if user_id is not None:
            raise
        session = (
            ChatSession.query
            .filter_by(user_id=None, guest_token_hash=guest_token_hash)
            .order_by(ChatSession.created_at.desc())
            .first()
        )
        if session is None:
            raise
        return session


def process_user_message(user_id, message, guest_token=None):
    message = (message or "").strip()
    if not message:
        return {
            "response": "Please enter a message.",
            "intent": "unknown",
            "confidence": 0.0,
            "model_version": "rule_v3",
            "detection_source": "rule",
        }

    raw_guest_token = _resolve_guest_token(guest_token) if user_id is None else None
    guest_token_hash = hash_guest_token(raw_guest_token) if raw_guest_token else None
    session = _get_or_create_session(user_id, guest_token_hash)

    recent_messages = (
        ChatMessage.query
        .filter_by(session_id=session.id)
        .order_by(ChatMessage.id.desc())
        .limit(3)
        .all()
    )
    conversation_context = [
        f"{item.role}: {item.message}"
        for item in reversed(recent_messages)
    ]

    db.session.add(ChatMessage(
        session_id=session.id,
        role="user",
        message=message,
    ))
    db.session.commit()

    resolved_message = resolve_followup(message, conversation_context)
    intent, confidence_score, model_version, detection_source = detect_intent_with_source(resolved_message)
    logger.info(
        "Assistant intent detection: intent=%s confidence=%s model_version=%s source=%s",
        intent,
        confidence_score,
        model_version,
        detection_source,
    )

    if confidence_score is None or confidence_score < CONFIDENCE_THRESHOLD:
        intent = "unknown"

    guest_reply = guest_login_message(intent) if user_id is None else None
    if guest_reply:
        assistant_reply = guest_reply
    else:
        handler = get_intent_handler(intent)
        assistant_reply = handler.handle(user_id=user_id, message=resolved_message)

    db.session.add(ChatMessage(
        session_id=session.id,
        role="assistant",
        message=assistant_reply,
    ))
    db.session.add(AssistantTrainingLog(
        user_id=user_id,
        user_message=message,
        predicted_intent=intent,
        confidence_score=confidence_score,
        model_version=model_version,
    ))
    db.session.commit()

    products, related_products = get_chat_product_cards(assistant_reply)

    result = {
        "response": assistant_reply,
        "intent": intent,
        "confidence": confidence_score,
        "model_version": model_version,
        "detection_source": detection_source,
        "products": products,
        "related_products": related_products,
    }
    if raw_guest_token is not None:
        result["guest_token"] = raw_guest_token
    return result
