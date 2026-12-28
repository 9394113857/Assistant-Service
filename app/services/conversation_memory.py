import re


_NAME_PATTERN = re.compile(
    r"\bmy name is\s+([A-Za-z][A-Za-z'-]{0,39})",
    re.IGNORECASE,
)
_BUDGET_PATTERN = re.compile(
    r"\bmy budget is\s*(?:₹\s*|INR\s*)?([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs)?",
    re.IGNORECASE,
)
_NAME_QUESTION = re.compile(r"\b(?:what(?:'s| is)|tell me)\s+(?:my\s+)?name\b|\bwho am i\b", re.IGNORECASE)
_BUDGET_QUESTION = re.compile(r"\b(?:what(?:'s| is)|tell me)\s+(?:my\s+)?budget\b|\bhow much (?:can|do) i spend\b", re.IGNORECASE)


def extract_conversation_profile(previous_messages):
    """Extract only explicitly stated name and budget facts from user turns."""
    profile = {}
    for entry in previous_messages or []:
        text = str(entry).strip()
        if ":" in text:
            role, text = text.split(":", 1)
            if role.strip().lower() != "user":
                continue

        name_match = _NAME_PATTERN.search(text)
        if name_match:
            profile["name"] = name_match.group(1).strip().title()

        budget_match = _BUDGET_PATTERN.search(text)
        if budget_match:
            amount = float(budget_match.group(1).replace(",", ""))
            unit = (budget_match.group(2) or "").lower()
            if unit == "k":
                amount *= 1000
            elif unit in {"lakh", "lakhs"}:
                amount *= 100000
            profile["budget"] = f"₹{amount:,.0f}"

    return profile


def answer_profile_question(message, previous_messages):
    """Answer explicit profile-recall questions without inventing missing details."""
    text = (message or "").strip()
    asks_name = bool(_NAME_QUESTION.search(text))
    asks_budget = bool(_BUDGET_QUESTION.search(text)) or (
        asks_name and bool(re.search(r"\\band\\s+budget\\b", text, re.IGNORECASE))
    )
    if not asks_name and not asks_budget:
        return None

    profile = extract_conversation_profile(previous_messages)
    details = []
    if asks_name:
        details.append(f"your name is {profile['name']}" if profile.get("name") else "you haven't told me your name yet")
    if asks_budget:
        details.append(f"your budget is {profile['budget']}" if profile.get("budget") else "you haven't shared your budget yet")

    if len(details) == 2:
        return f"From our conversation, {details[0]} and {details[1]}."
    return f"From our conversation, {details[0]}."
