import logging
import os
from urllib.parse import urlsplit, urlunsplit

import requests
from jwt.exceptions import ExpiredSignatureError
from datetime import datetime
import re
from functools import wraps

from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    jwt_required,
    get_jwt,
    get_jwt_identity,
    verify_jwt_in_request,
)
from flask_jwt_extended.exceptions import JWTExtendedException
from sqlalchemy import or_, text

from app.extensions import db
from app.models.assistant_training_log import AssistantTrainingLog
from app.services.assistant_orchestrator import process_user_message
from app.services.ml_intent_scope import SUPPORTED_REVIEW_INTENTS
from app.intents.cart_handler import _cart_endpoint
from app.services.tool_router import PRODUCT_REQUEST_TIMEOUT
from app.intents.greeting_handler import _india_greeting

assistant_bp = Blueprint("assistant", __name__)

logger = logging.getLogger(__name__)

AUTH_SERVICE_URL = os.getenv(
    "AUTH_SERVICE_URL",
    "https://backend-auth-service-ks6f.onrender.com",
).rstrip("/")


def _welcome_suggestions(authenticated=False):
    groups = [{
        "title": "Discover",
        "actions": [
            {"label": "Browse all products", "message": "Show me all products"},
            {"label": "Explore categories", "message": "Show me product categories"},
            {"label": "Explore laptops", "message": "Show me laptops"},
            {"label": "Find affordable products", "message": "Find affordable products"},
            {"label": "Get recommendations", "message": "Recommend products for me"},
        ],
    }]
    if authenticated:
        groups.extend([
            {
                "title": "My shopping",
                "actions": [
                    {"label": "View my cart", "message": "Show my cart"},
                    {"label": "Add a product", "message": "Help me add a product to my cart"},
                    {"label": "Checkout", "message": "Proceed to checkout"},
                ],
            },
            {
                "title": "My orders",
                "actions": [
                    {"label": "Show my orders", "message": "Show my orders"},
                    {"label": "Track an order", "message": "Track my order"},
                    {"label": "Cancel an order", "message": "Cancel my order"},
                ],
            },
        ])
    return groups


def _guest_welcome(session_expired=False):
    return {
        "authenticated": False,
        "session_expired": session_expired,
        "display_name": None,
        "greeting": (
            f"{_india_greeting()}! 👋 Welcome to our store. I can help you discover products, "
            "explore categories, and find options that fit your budget. "
            "Choose anything below whenever you're ready."
        ),
        "cart_status": "not_checked",
        "cart_item_count": 0,
        "cart_quantity": 0,
        "suggestions": _welcome_suggestions(False),
    }


def _cart_service_url():
    configured_url = _cart_endpoint()
    return configured_url


@assistant_bp.get("/welcome")
def welcome():
    """Return a guest or authenticated welcome after validating the token with Auth Service."""
    token = request.headers.get("Authorization")
    try:
        # Optional mode permits a missing token, but invalid/expired tokens raise.
        # Handle those here so stale sessions receive the public guest welcome.
        verify_jwt_in_request(optional=True)
    except (JWTExtendedException, ExpiredSignatureError):
        return jsonify(_guest_welcome(session_expired=True)), 200

    token_identity = get_jwt_identity()
    if token_identity is None or not token:
        return jsonify(_guest_welcome()), 200

    # Ask Auth Service to validate the account/session and return its stored email.
    # This also respects the Auth Service token blocklist after logout.
    try:
        profile_response = requests.get(
            f"{AUTH_SERVICE_URL}/api/v1/auth/profile",
            headers={"Authorization": token},
            timeout=PRODUCT_REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        return jsonify(_guest_welcome(session_expired=True)), 200

    if profile_response.status_code != 200:
        return jsonify(_guest_welcome(session_expired=True)), 200

    try:
        profile = profile_response.json()
    except ValueError:
        return jsonify(_guest_welcome(session_expired=True)), 200

    if not isinstance(profile, dict):
        return jsonify(_guest_welcome(session_expired=True)), 200

    role = str(profile.get("role") or "user").lower()
    if role != "user":
        display_name = profile.get("display_name") or "there"
        return jsonify({
            "authenticated": True,
            "session_expired": False,
            "display_name": display_name,
            "greeting": (
                f"{_india_greeting()}, {display_name}! 👋 Welcome back. I can help you browse "
                "the product catalogue whenever you're ready."
            ),
            "cart_status": "not_applicable",
            "cart_item_count": 0,
            "cart_quantity": 0,
            "suggestions": _welcome_suggestions(False),
        }), 200

    display_name = str(profile.get("display_name") or "").strip() or "there"
    cart_status = "unavailable"
    cart_item_count = 0
    cart_quantity = 0

    cart_url = _cart_service_url()
    if cart_url:
        try:
            cart_response = requests.get(
                cart_url,
                headers={"Authorization": token},
                timeout=PRODUCT_REQUEST_TIMEOUT,
            )
            if cart_response.status_code == 200:
                items = cart_response.json()
                if isinstance(items, list):
                    cart_item_count = len(items)
                    for item in items:
                        if isinstance(item, dict):
                            try:
                                cart_quantity += max(int(item.get("quantity", 0)), 0)
                            except (TypeError, ValueError):
                                continue
                    cart_status = "has_items" if cart_item_count else "empty"
        except (requests.RequestException, ValueError, TypeError):
            # Cart lookup is optional for the welcome; do not block the chat.
            pass

    if cart_status == "has_items":
        cart_line = (
            f" I noticed {cart_quantity} item(s) across {cart_item_count} "
            "product line(s) in your cart. You can view it or keep shopping."
        )
    elif cart_status == "empty":
        cart_line = " Your cart is empty right now, so feel free to explore products."
    else:
        cart_line = ""

    return jsonify({
        "authenticated": True,
        "session_expired": False,
        "display_name": display_name,
        "greeting": (
            f"{_india_greeting()}, {display_name}! 👋 Welcome back. I'm ready to help you shop."
            f"{cart_line}"
        ),
        "cart_status": cart_status,
        "cart_item_count": cart_item_count,
        "cart_quantity": cart_quantity,
        "suggestions": _welcome_suggestions(True),
    }), 200


def admin_required(view):
    """Require a valid Auth-Service access token carrying role=admin."""
    @wraps(view)
    @jwt_required()
    def wrapped(*args, **kwargs):
        if get_jwt().get("role") != "admin":
            return jsonify({"error": "Administrator access required"}), 403
        try:
            reviewer_id = int(get_jwt_identity())
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid reviewer identity"}), 403
        return view(reviewer_id=reviewer_id, *args, **kwargs)
    return wrapped


@assistant_bp.get("/admin/db-identity")
@admin_required
def database_identity_diagnostic(reviewer_id):
    """Return database role identity only when the temporary diagnostic is enabled."""
    enabled = os.getenv("DB_IDENTITY_DIAGNOSTIC_ENABLED", "false").strip().lower()
    if enabled not in {"1", "true", "yes", "on"}:
        return jsonify({"error": "Not found"}), 404

    try:
        identity = db.session.execute(
            text(
                "SELECT current_user AS current_user, "
                "session_user AS session_user"
            )
        ).mappings().one()
        return jsonify({
            "database_identity": {
                "current_user": identity["current_user"],
                "session_user": identity["session_user"],
            }
        }), 200
    except Exception:
        db.session.rollback()
        # Do not return database error details or connection information.
        return jsonify({"error": "Database identity check failed"}), 503


@assistant_bp.post("/chat")
@jwt_required(optional=True)
def chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "request body must be a JSON object"}), 400
    message = data.get("message")
    conversation_id = data.get("conversation_id")

    if not isinstance(message, str) or not message.strip():
        return jsonify({"error": "message is required"}), 400

    # Conversation IDs are opaque UUIDs, not authentication credentials.
    # They are always combined with the verified JWT identity in the service.
    if conversation_id is not None:
        if not isinstance(conversation_id, str):
            return jsonify({"error": "conversation_id must be a UUID string"}), 400
        try:
            from uuid import UUID
            conversation_id = str(UUID(conversation_id))
        except (TypeError, ValueError, AttributeError):
            return jsonify({"error": "conversation_id must be a valid UUID"}), 400
    else:
        from uuid import uuid4
        conversation_id = str(uuid4())

    # Never trust a user_id supplied in the request body. Authenticated identity
    # must come from the verified Auth-Service JWT; no token means guest chat.
    token_identity = get_jwt_identity()
    if token_identity is None:
        user_id = None
    else:
        try:
            user_id = int(token_identity)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid authenticated user identity"}), 401

        # A locally valid JWT may already have been revoked by Auth Service.
        # Check the authoritative profile endpoint before allowing user-scoped
        # chat actions such as cart and order access.
        try:
            profile_response = requests.get(
                f"{AUTH_SERVICE_URL}/api/v1/auth/profile",
                headers={"Authorization": request.headers.get("Authorization", "")},
                timeout=PRODUCT_REQUEST_TIMEOUT,
            )
        except requests.RequestException:
            return jsonify({
                "error": "Authentication service is temporarily unavailable",
                "code": "AUTH_SERVICE_UNAVAILABLE",
            }), 503

        if profile_response.status_code != 200:
            return jsonify({
                "error": "Your session has expired. Please log in again.",
                "code": "SESSION_EXPIRED",
            }), 401

    guest_owner = None
    if user_id is None:
        guest_token = request.headers.get("X-Guest-Conversation-Token")
        if guest_token:
            guest_owner = resolve_guest_conversation_owner(guest_token)
            if guest_owner is None:
                return jsonify({"error": "Guest conversation credential is invalid or expired"}), 401

    try:
        if guest_owner is not None:
            result = process_user_message(user_id, message, conversation_id, guest_owner.id)
        else:
            result = process_user_message(user_id, message, conversation_id)
    except PermissionError:
        # Do not reveal whether another identity owns the supplied UUID.
        return jsonify({"error": "Conversation not found"}), 404
    except Exception:
        # Keep unexpected worker/database failures observable in server logs while
        # returning a stable, non-sensitive API response to the chat client.
        db.session.rollback()
        logger.exception("Assistant chat processing failed")
        return jsonify({
            "error": "The assistant could not complete this message right now. Please retry.",
            "code": "CHAT_PROCESSING_FAILED",
            "retryable": True,
        }), 503

    result["conversation_id"] = conversation_id
    return jsonify(result)


@assistant_bp.get("/training/review-intents")
@admin_required
def training_review_intents(reviewer_id):
    """Return the trusted intent catalogue to authenticated administrators."""
    return jsonify({
        "intents": sorted(SUPPORTED_REVIEW_INTENTS),
        "total": len(SUPPORTED_REVIEW_INTENTS),
    }), 200



@assistant_bp.get("/training/readiness")
@admin_required
def training_readiness(reviewer_id):
    """Return per-intent counts using the same deduplication rules as ML training."""
    minimum_examples = 10
    reviewed_rows = (
        AssistantTrainingLog.query
        .filter(
            AssistantTrainingLog.actual_intent.is_not(None),
            AssistantTrainingLog.reviewer_user_id.is_not(None),
            AssistantTrainingLog.reviewed_at.is_not(None),
        )
        .all()
    )

    # Match assistant-ml-pipeline/intent_scope.py: normalize case/whitespace,
    # exclude messages with conflicting human labels, then count unique messages.
    message_labels = {}
    reviewed_record_counts = {intent: 0 for intent in SUPPORTED_REVIEW_INTENTS}
    for item in reviewed_rows:
        intent = (item.actual_intent or "").strip().casefold()
        message = re.sub(r"\s+", " ", (item.user_message or "").casefold()).strip()
        if intent not in reviewed_record_counts or not message:
            continue
        reviewed_record_counts[intent] += 1
        message_labels.setdefault(message, set()).add(intent)

    unique_counts = {intent: 0 for intent in SUPPORTED_REVIEW_INTENTS}
    conflicting_messages = 0
    for labels in message_labels.values():
        if len(labels) != 1:
            conflicting_messages += 1
            continue
        unique_counts[next(iter(labels))] += 1

    pending_counts = {intent: 0 for intent in SUPPORTED_REVIEW_INTENTS}
    pending_rows = (
        AssistantTrainingLog.query
        .filter(AssistantTrainingLog.actual_intent.is_(None))
        .all()
    )
    for item in pending_rows:
        predicted = (item.predicted_intent or "").strip().casefold()
        if predicted in pending_counts:
            pending_counts[predicted] += 1

    classes = []
    eligible_classes = 0
    reviewed_classes = 0
    for intent in sorted(SUPPORTED_REVIEW_INTENTS):
        count = unique_counts[intent]
        if count >= minimum_examples:
            status = "eligible"
            eligible_classes += 1
        elif count == 0:
            status = "not_started"
        else:
            status = "needs_examples"
        if count > 0:
            reviewed_classes += 1
        classes.append({
            "intent": intent,
            "reviewed_unique_examples": count,
            "reviewed_records": reviewed_record_counts[intent],
            "pending_review_records": pending_counts[intent],
            "minimum_required": minimum_examples,
            "additional_examples_needed": max(0, minimum_examples - count),
            "status": status,
        })

    return jsonify({
        "classes": classes,
        "registered_intent_classes": len(SUPPORTED_REVIEW_INTENTS),
        "reviewed_intent_classes": reviewed_classes,
        "eligible_intent_classes": eligible_classes,
        "minimum_examples_per_intent": minimum_examples,
        "minimum_eligible_classes": 2,
        "minimum_class_requirements_met": eligible_classes >= 2,
        "total_reviewed_unique_examples": sum(unique_counts.values()),
        "total_pending_review_records": len(pending_rows),
        "conflicting_message_groups_excluded": conflicting_messages,
    }), 200


@assistant_bp.get("/training/review-queue")
@admin_required
def training_review_queue(reviewer_id):
    """List training examples for an authenticated administrator to review."""
    status = request.args.get("status", "pending").strip().lower()
    if status not in {"pending", "reviewed", "all"}:
        return jsonify({"error": "status must be pending, reviewed, or all"}), 400

    intent_filter = request.args.get("intent", "").strip().lower()
    if intent_filter and intent_filter not in SUPPORTED_REVIEW_INTENTS:
        return jsonify({"error": "intent is not in the supported catalogue"}), 400

    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 100)
        offset = max(int(request.args.get("offset", 0)), 0)
    except (TypeError, ValueError):
        return jsonify({"error": "limit and offset must be integers"}), 400

    query = AssistantTrainingLog.query
    if status == "pending":
        query = query.filter(AssistantTrainingLog.actual_intent.is_(None))
    elif status == "reviewed":
        query = query.filter(AssistantTrainingLog.actual_intent.is_not(None))

    if intent_filter:
        if status == "pending":
            query = query.filter(AssistantTrainingLog.predicted_intent == intent_filter)
        elif status == "reviewed":
            query = query.filter(AssistantTrainingLog.actual_intent == intent_filter)
        else:
            query = query.filter(or_(
                AssistantTrainingLog.actual_intent == intent_filter,
                AssistantTrainingLog.predicted_intent == intent_filter,
            ))

    total = query.count()
    records = (
        query.order_by(AssistantTrainingLog.created_at.asc(), AssistantTrainingLog.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return jsonify({
        "items": [{
            "id": item.id,
            "user_message": item.user_message,
            "predicted_intent": item.predicted_intent,
            "confidence_score": item.confidence_score,
            "actual_intent": item.actual_intent,
            "model_version": item.model_version,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "reviewer_user_id": item.reviewer_user_id,
            "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
        } for item in records],
        "total": total,
        "limit": limit,
        "offset": offset,
        "status": status,
    }), 200


@assistant_bp.post("/training/<int:record_id>/review")
@admin_required
def review_training_record(reviewer_id, record_id):
    """Review any supported assistant intent and retain reviewer audit metadata."""
    data = request.get_json(silent=True) or {}
    actual_intent = data.get("actual_intent")

    if not isinstance(actual_intent, str):
        return jsonify({"error": "actual_intent is required"}), 400

    actual_intent = actual_intent.strip().lower()
    if actual_intent not in SUPPORTED_REVIEW_INTENTS:
        return jsonify({
            "error": "Unsupported intent",
            "allowed_intents": sorted(SUPPORTED_REVIEW_INTENTS),
        }), 400

    record = db.session.get(AssistantTrainingLog, record_id)
    if record is None:
        return jsonify({"error": "Training record not found"}), 404

    reviewed_at = datetime.utcnow()
    updated = (
        AssistantTrainingLog.query
        .filter_by(id=record_id, actual_intent=None)
        .update({
            AssistantTrainingLog.actual_intent: actual_intent,
            AssistantTrainingLog.reviewer_user_id: reviewer_id,
            AssistantTrainingLog.reviewed_at: reviewed_at,
        }, synchronize_session=False)
    )

    if updated != 1:
        db.session.rollback()
        return jsonify({"error": "Training record has already been reviewed"}), 409

    db.session.commit()
    return jsonify({
        "message": "Training record reviewed successfully",
        "id": record_id,
        "actual_intent": actual_intent,
        "reviewer_user_id": reviewer_id,
        "reviewed_at": reviewed_at.isoformat(),
    }), 200



# Conversation history is identity-scoped. UUIDs are identifiers only; guest
# access additionally requires the separate high-entropy credential.
from uuid import UUID
from app.services.guest_conversation_tokens import (
    issue_guest_conversation_token,
    resolve_guest_conversation_owner,
)
from app.services.conversation_history import (
    get_conversation,
    list_conversations,
    list_messages,
)


def _conversation_identity():
    token_identity = get_jwt_identity()
    if token_identity is not None:
        try:
            user_id = int(token_identity)
        except (TypeError, ValueError):
            return None, (jsonify({"error": "Invalid authenticated user identity"}), 401)
        try:
            profile_response = requests.get(
                f"{AUTH_SERVICE_URL}/api/v1/auth/profile",
                headers={"Authorization": request.headers.get("Authorization", "")},
                timeout=PRODUCT_REQUEST_TIMEOUT,
            )
        except requests.RequestException:
            return None, (jsonify({
                "error": "Authentication service is temporarily unavailable",
                "code": "AUTH_SERVICE_UNAVAILABLE",
            }), 503)
        if profile_response.status_code != 200:
            return None, (jsonify({
                "error": "Your session has expired. Please log in again.",
                "code": "SESSION_EXPIRED",
            }), 401)
        try:
            profile = profile_response.json()
        except ValueError:
            profile = None
        if not isinstance(profile, dict) or str(profile.get("role") or "user").lower() != "user":
            return None, (jsonify({"error": "Customer conversation history is not available for this account"}), 403)
        return {"user_id": user_id, "guest_owner_id": None}, None

    guest_token = request.headers.get("X-Guest-Conversation-Token")
    owner = resolve_guest_conversation_owner(guest_token)
    if owner is None:
        return None, (jsonify({"error": "A valid guest conversation credential is required"}), 401)
    return {"user_id": None, "guest_owner_id": owner.id}, None


def _owned_conversation(conversation_id):
    try:
        normalized_id = str(UUID(conversation_id))
    except (TypeError, ValueError, AttributeError):
        return jsonify({"error": "Conversation not found"}), 404
    identity, error = _conversation_identity()
    if error:
        return error
    session = get_conversation(
        user_id=identity["user_id"],
        guest_owner_id=identity["guest_owner_id"],
        conversation_id=normalized_id,
    )
    return session if session is not None else (jsonify({"error": "Conversation not found"}), 404)


@assistant_bp.post("/guest-owner")
@jwt_required(optional=True)
def create_guest_conversation_owner():
    if get_jwt_identity() is not None:
        return jsonify({"error": "Guest credentials are only issued to guest sessions"}), 409
    token, owner = issue_guest_conversation_token()
    return jsonify({
        "guest_token": token,
        "expires_at": owner.expires_at.isoformat(),
    }), 201


@assistant_bp.get("/conversations")
@jwt_required(optional=True)
def conversation_history():
    identity, error = _conversation_identity()
    if error:
        return error
    try:
        conversations, next_cursor, has_more = list_conversations(
            user_id=identity["user_id"],
            guest_owner_id=identity["guest_owner_id"],
            limit=request.args.get("limit"),
            cursor=request.args.get("cursor"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({
        "conversations": conversations,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }), 200


@assistant_bp.get("/conversations/<conversation_id>/messages")
@jwt_required(optional=True)
def conversation_messages(conversation_id):
    session = _owned_conversation(conversation_id)
    if isinstance(session, tuple):
        return session
    try:
        messages, next_cursor, has_more = list_messages(
            session,
            limit=request.args.get("limit"),
            cursor=request.args.get("cursor"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({
        "conversation_id": session.conversation_id,
        "title": session.title or "New conversation",
        "messages": messages,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }), 200


@assistant_bp.patch("/conversations/<conversation_id>")
@jwt_required(optional=True)
def rename_conversation(conversation_id):
    session = _owned_conversation(conversation_id)
    if isinstance(session, tuple):
        return session
    data = request.get_json(silent=True)
    title = data.get("title") if isinstance(data, dict) else None
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
        return jsonify({"error": "title must contain 1 to 120 characters"}), 400
    session.title = title.strip()
    session.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"conversation_id": session.conversation_id, "title": session.title}), 200


def _set_conversation_archived(conversation_id, archived):
    session = _owned_conversation(conversation_id)
    if isinstance(session, tuple):
        return session
    session.archived_at = datetime.utcnow() if archived else None
    session.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({
        "conversation_id": session.conversation_id,
        "archived": archived,
    }), 200


@assistant_bp.post("/conversations/<conversation_id>/archive")
@jwt_required(optional=True)
def archive_conversation(conversation_id):
    return _set_conversation_archived(conversation_id, True)


@assistant_bp.post("/conversations/<conversation_id>/restore")
@jwt_required(optional=True)
def restore_conversation(conversation_id):
    return _set_conversation_archived(conversation_id, False)


@assistant_bp.delete("/conversations/<conversation_id>")
@jwt_required(optional=True)
def delete_conversation(conversation_id):
    session = _owned_conversation(conversation_id)
    if isinstance(session, tuple):
        return session
    session.deleted_at = datetime.utcnow()
    session.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"conversation_id": session.conversation_id, "deleted": True}), 200

