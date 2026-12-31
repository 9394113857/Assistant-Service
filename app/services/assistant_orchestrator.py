import logging
import re
from datetime import datetime
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage
from app.models.assistant_training_log import AssistantTrainingLog

from app.services.intent_service import detect_intent_with_source
from app.services.intent_registry import get_intent_handler
from app.services.followup_resolver import resolve_followup
from app.services.conversation_memory import (
    answer_profile_question,
    build_profile_product_query,
    build_shopping_onboarding_response,
    extract_conversation_profile,
)
from app.services.tool_router import get_chat_product_cards, handle_product_request
from app.intents.product_handler import ProductHandler

CONFIDENCE_THRESHOLD = 0.60

logger = logging.getLogger(__name__)

# Account-specific commerce actions must remain protected for guest sessions.
LOGIN_REQUIRED_INTENTS = {
    "add_to_cart", "view_cart", "calculate_cart_discount", "update_cart_quantity", "remove_from_cart", "checkout", "checkout_confirm",
    "order", "show_orders", "track_order", "show_order_details",
    "order_status", "payment_status", "cancel_order", "recommendation",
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
        "order_status": "Please log in to check your order status.",
        "payment_status": "Please log in to check your payment status.",
    }
    if intent in prompts:
        return prompts[intent]
    if intent in LOGIN_REQUIRED_INTENTS:
        return "Please log in to access your orders and personalized recommendations."
    return None


def _resolve_chat_session(user_id, conversation_id, guest_owner_id=None):
    """Find or create a session bound to exactly one verified identity."""
    session = ChatSession.query.filter_by(conversation_id=conversation_id).first()

    if session is not None:
        if session.user_id != user_id or session.guest_owner_id != guest_owner_id:
            raise PermissionError("Conversation does not belong to this identity.")
        if session.deleted_at is not None:
            raise PermissionError("Conversation is unavailable.")
        return session

    session = ChatSession(
        user_id=user_id,
        conversation_id=conversation_id,
        guest_owner_id=guest_owner_id if user_id is None else None,
    )
    db.session.add(session)
    try:
        db.session.commit()
        return session
    except IntegrityError:
        db.session.rollback()
        session = ChatSession.query.filter_by(conversation_id=conversation_id).first()
        if session is None:
            raise
        if session.user_id != user_id or session.guest_owner_id != guest_owner_id:
            raise PermissionError("Conversation does not belong to this identity.")
        if session.deleted_at is not None:
            raise PermissionError("Conversation is unavailable.")
        return session


def process_user_message(user_id, message, conversation_id=None, guest_owner_id=None):
    message = (message or "").strip()
    if not message:
        return {
            "response": "Please enter a message.",
            "intent": "unknown",
            "confidence": 0.0,
            "model_version": "rule_v3",
            "detection_source": "rule",
        }

    # A conversation UUID is the session key. Never fall back to the shared
    # legacy NULL-user guest session: that would mix unrelated guest contexts.
    conversation_id = conversation_id or str(uuid4())
    session = _resolve_chat_session(user_id, conversation_id, guest_owner_id)

    recent_messages = (
        ChatMessage.query
        .filter_by(session_id=session.id)
        .order_by(ChatMessage.id.desc())
        .limit(50)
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
    if not session.title:
        first_line = next((line.strip() for line in message.splitlines() if line.strip()), "New conversation")
        session.title = first_line[:117] + "..." if len(first_line) > 120 else first_line
    session.updated_at = datetime.utcnow()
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

    # Include the current user turn: it has already been persisted, but the
    # in-memory context above intentionally contains only prior turns.
    current_turn_context = conversation_context + [f"user: {message}"]
    memory_reply = answer_profile_question(message, current_turn_context)
    profile_product_query = build_profile_product_query(message, current_turn_context)
    onboarding_reply, follow_up_suggestions = build_shopping_onboarding_response(
        message, conversation_context
    )
    guest_reply = guest_login_message(intent) if user_id is None else None
    if intent == "login":
        assistant_reply = (
            "Please log in using the Login now button in the chat. You can continue browsing as a guest."
            if user_id is None
            else "You're already logged in. I can help you continue shopping."
        )
    elif memory_reply and profile_product_query:
        # Profile-based catalogue discovery is public and uses the same live
        # product catalogue for guests and authenticated customers. It does not
        # invoke purchase-history recommendations or account-specific APIs.
        catalogue_reply = handle_product_request(profile_product_query)
        assistant_reply = f"{memory_reply}\n\n{catalogue_reply}"
    elif memory_reply:
        assistant_reply = memory_reply
    elif onboarding_reply:
        profile = extract_conversation_profile(
            conversation_context + [f"user: {message}"]
        )
        assistant_reply = onboarding_reply
        if profile.get("interest") and profile.get("budget"):
            catalogue_reply = handle_product_request(
                f"Show me {profile['interest']} within {profile['budget']}"
            )
            assistant_reply = f"{onboarding_reply}\n\n{catalogue_reply}"
    elif guest_reply:
        assistant_reply = guest_reply
    else:
        handler = get_intent_handler(intent)
        handler_message = resolved_message
        if intent == "product_compare":
            profile = extract_conversation_profile(
                conversation_context + [f"user: {message}"]
            )
            # Keep explicit comparison targets intact. Add remembered context
            # only for short follow-ups that do not name their own targets.
            has_explicit_targets = bool(re.search(
                r"\b(?:gaming|regular|standard|non[- ]gaming)\s+laptops?\b|"
                r"\b(?:item[- ]?\d+|gaming laptop pro|laptop)\b.*\band\b",
                resolved_message,
                re.IGNORECASE,
            ))
            if profile.get("interest") and not has_explicit_targets:
                handler_message = f"{resolved_message} {profile['interest']}"
                if profile.get("budget"):
                    handler_message += f" within {profile['budget']}"
        if intent == "product_alternatives":
            profile = extract_conversation_profile(
                conversation_context + [f"user: {message}"]
            )
            if profile.get("interest"):
                handler_message = f"Find alternatives to {profile['interest']}"
                if profile.get("budget"):
                    handler_message += f" within {profile['budget']}"
                unavailable_match = re.search(
                    r"\b(?:if|when)\s+(.+?)\s+(?:is|becomes)\s+unavailable\b",
                    resolved_message,
                    re.IGNORECASE,
                )
                if unavailable_match:
                    handler_message += f". Exclude product: {unavailable_match.group(1).strip()}"
        if user_id is None and intent == "recommend_product":
            # General catalogue recommendations are public. Purchase-history
            # recommendations remain the separate protected recommendation intent.
            handler = ProductHandler()
        assistant_reply = handler.handle(user_id=user_id, message=handler_message)

    # Offer profile-aware next steps after catalogue searches as well as onboarding.
    if not follow_up_suggestions and intent in {
        "product", "show_products", "cheaper_product", "product_category",
        "product_advice", "product_alternatives", "costliest_product",
        "product_detail", "product_price", "product_stock", "product_compare",
        "recommend_product",
    }:
        profile = extract_conversation_profile(
            conversation_context + [f"user: {message}"]
        )
        if intent in {"product_detail", "product_price", "product_stock"}:
            follow_up_suggestions = [
                {"label": "See available colours and stock", "message": "What colours and stock are available for this product?"},
                {"label": "Explore similar products", "message": "Find similar products"},
            ]
        elif intent == "product_alternatives":
            follow_up_suggestions = [
                {"label": "Show all matching products", "message": "Show me laptops"},
                {"label": "Change my budget", "message": "I want to change my budget"},
            ]
        elif profile.get("interest") or profile.get("budget"):
            interest = profile.get("interest") or "products"
            budget = profile.get("budget")
            budget_suffix = f" within {budget}" if budget else ""
            follow_up_suggestions = [
                {"label": "Explore alternatives", "message": f"Find alternatives to {interest}{budget_suffix}"},
                {"label": "Check product details", "message": f"Show details for {interest}"},
                {"label": "Change my budget", "message": "I want to change my budget"},
            ]
        elif intent == "product_advice":
            follow_up_suggestions = [
                {"label": "Show matching products", "message": "Find a laptop for office work under ₹55,000"},
                {"label": "Compare options", "message": "Compare the available laptop options"},
            ]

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

    return {
        "response": assistant_reply,
        "intent": intent,
        "confidence": confidence_score,
        "model_version": model_version,
        "detection_source": detection_source,
        "products": products,
        "related_products": related_products,
        "follow_up_suggestions": follow_up_suggestions,
        "conversation_id": conversation_id,
    }
