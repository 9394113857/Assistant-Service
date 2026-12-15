"""Free-first, process-local conversational context.

This deliberately avoids external LLM/API calls. Context is keyed by a caller-provided
conversation ID (or authenticated user ID) and is best-effort: it resets on restart
and is not shared across multiple service instances.
"""
import re
from collections import OrderedDict

_MAX_CONVERSATIONS = 500
_contexts = OrderedDict()
_NAME_PATTERN = re.compile(
    r"^\\s*(?:my name is|i am|i'm|call me)\\s+([A-Za-z][A-Za-z .'-]{0,39})[.! ]*?$",
    re.IGNORECASE,
)


def _context_for(conversation_key):
    key = str(conversation_key or "anonymous")
    context = _contexts.pop(key, {})
    _contexts[key] = context
    while len(_contexts) > _MAX_CONVERSATIONS:
        _contexts.popitem(last=False)
    return key, context


def handle_small_talk(message, conversation_key):
    """Return a local response for greetings, thanks, and name introductions."""
    text = (message or "").strip()
    key, context = _context_for(conversation_key)

    name_match = _NAME_PATTERN.match(text)
    if name_match:
        name = name_match.group(1).strip(" .")
        if name:
            context["name"] = name[:40]
            return f"Nice to meet you, {context['name']}! 😊 How can I help you today?"

    name = context.get("name")
    normalized = re.sub(r"[^a-z ]", "", text.lower()).strip()
    if normalized in {"hi", "hello", "hey", "hii", "good morning", "good afternoon", "good evening"}:
        return f"Hey {name}! 😊 How can I help you today?" if name else "Hey there! 😊 How can I help you today?"
    if normalized in {"thanks", "thank you", "thanks a lot", "thank you so much"}:
        return f"You're welcome, {name}! 😊" if name else "You're very welcome! 😊"
    if normalized in {"bye", "goodbye", "see you"}:
        return f"See you, {name}! Have a great day. 👋" if name else "See you! Have a great day. 👋"
    return None
