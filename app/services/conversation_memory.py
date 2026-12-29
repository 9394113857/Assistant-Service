import re


_NAME_PATTERN = re.compile(
    r"\bmy name is\s+([A-Za-z][A-Za-z'-]{0,39})",
    re.IGNORECASE,
)
_BUDGET_PATTERN = re.compile(
    r"\bmy budget is\s*(?:₹\s*|INR\s*)?([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs)?",
    re.IGNORECASE,
)
# A decimal point between digits is part of a product specification (15.6-inch),
# not the end of the shopping-interest phrase.
_INTEREST_END = r"(?=[!?;]|,(?!\d)|\.(?!\d)|\s+and\s+my\s+(?:budget|name)\b|$)"
_INTEREST_PATTERNS = (
    re.compile(r"\b(?:i am|i'm|im) looking for\s+(.+?)" + _INTEREST_END, re.IGNORECASE),
    re.compile(
        r"\b(?:i want to buy|i'd like to buy|i would like to buy|i need|i am interested in|i'm interested in|im interested in|i am shopping for|i'm shopping for)\s+(.+?)"
        + _INTEREST_END,
        re.IGNORECASE,
    ),
)
_INTEREST_QUESTION = re.compile(
    r"\b(?:what (?:am i|i am|i'm|im|was i|i was) (?:looking for|shopping for|interested in)|"
    r"what (?:product|item|category) (?:(?:was|am) i |is my )?(?:looking for|shopping for|interested in)|"
    r"what do i want to buy|what is my shopping interest|"
    r"the (?:product )?category i was shopping for)\b",
    re.IGNORECASE,
)
_NAME_QUESTION = re.compile(
    r"\b(?:what(?:'s| is)|tell me|remember)\s+(?:my\s+)?name\b|"
    r"\bname i introduced myself with\b|\bwho am i\b",
    re.IGNORECASE,
)
_BUDGET_QUESTION = re.compile(
    r"\b(?:what(?:'s| is)|tell me|remember)\s+(?:my\s+)?budget\b|"
    r"\bmy budget\b|\bbudget i (?:mentioned|shared)\b|"
    r"\bhow much (?:can|do) i spend\b",
    re.IGNORECASE,
)


def _clean_interest(value):
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n.,!?;:")
    value = re.sub(r"^(?:a|an|the)\s+", "", value, flags=re.IGNORECASE)
    return value[:100].strip()


def extract_conversation_profile(previous_messages):
    """Extract only explicitly stated name, budget, and shopping interest from user turns."""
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

        for pattern in _INTEREST_PATTERNS:
            interest_match = pattern.search(text)
            if interest_match:
                interest = _clean_interest(interest_match.group(1))
                if interest:
                    profile["interest"] = interest
                break

    return profile


def answer_profile_question(message, previous_messages):
    """Answer explicit profile-recall questions without inventing missing details."""
    text = (message or "").strip()
    asks_name = bool(_NAME_QUESTION.search(text))
    asks_budget = bool(_BUDGET_QUESTION.search(text)) or (
        asks_name and bool(re.search(r"\band\s+budget\b", text, re.IGNORECASE))
    )
    asks_interest = bool(_INTEREST_QUESTION.search(text)) or (
        bool(re.search(r"\bwhat am i\b", text, re.IGNORECASE))
        and bool(re.search(r"\blooking for\b", text, re.IGNORECASE))
    )
    if not asks_name and not asks_budget and not asks_interest:
        return None

    profile = extract_conversation_profile(previous_messages)
    details = []
    if asks_name:
        details.append(f"your name is {profile['name']}" if profile.get("name") else "you haven't told me your name yet")
    if asks_interest:
        details.append(f"you're looking for {profile['interest']}" if profile.get("interest") else "you haven't told me what product you're looking for yet")
    if asks_budget:
        details.append(f"your budget is {profile['budget']}" if profile.get("budget") else "you haven't shared your budget yet")

    if len(details) == 2:
        return f"From our conversation, {details[0]} and {details[1]}."
    if len(details) > 2:
        return f"From our conversation, {', '.join(details[:-1])}, and {details[-1]}."
    return f"From our conversation, {details[0]}."



def build_profile_product_query(message, previous_messages):
    """Build a public catalogue query from an explicitly stated conversation profile.

    This is deliberately limited to profile-recall questions that ask what the
    shopper is looking for. It does not turn account-specific order history or
    private recommendation requests into guest-accessible operations.
    """
    text = (message or "").strip()
    asks_interest = bool(_INTEREST_QUESTION.search(text)) or (
        bool(re.search(r"\\bwhat am i\\b", text, re.IGNORECASE))
        and bool(re.search(r"\\b(?:looking for|shopping for)\\b", text, re.IGNORECASE))
    )
    if not asks_interest:
        return None

    profile = extract_conversation_profile(previous_messages)
    interest = profile.get("interest")
    if not interest:
        return None

    query = f"Show me {interest}"
    budget = profile.get("budget")
    if budget:
        query += f" within {budget}"
    return query
