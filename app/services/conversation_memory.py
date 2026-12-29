import re


_NAME_PATTERN = re.compile(
    r"\bmy name is\s+([A-Za-z][A-Za-z'-]{0,39})",
    re.IGNORECASE,
)
_BUDGET_PATTERN = re.compile(
    r"\b(?:my\s+)?budget\s*(?:is|of|to|:)?\s*(?:₹\s*|INR\s*)?([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs)?"
    r"|\bwith\s+a\s+budget\s+of\s*(?:₹\s*|INR\s*)?([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs)?",
    re.IGNORECASE,
)
# A decimal point between digits is part of a product specification (15.6-inch),
# not the end of the shopping-interest phrase.
_INTEREST_END = r"(?=[!?;]|,(?!\d)|\.(?!\d)|\s+and\s+my\s+(?:budget|name)\b|\s+with\s+a\s+budget\b|$)"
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
    r"\bbudget i (?:mentioned|shared)\b|"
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
            amount_text = budget_match.group(1) or budget_match.group(3)
            unit_text = budget_match.group(2) or budget_match.group(4)
            amount = float(amount_text.replace(",", ""))
            unit = (unit_text or "").lower()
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


def build_shopping_onboarding_response(message, previous_messages):
    """Acknowledge explicit shopping details and ask only for missing essentials."""
    current_profile = extract_conversation_profile([f"user: {message}"])
    next_step_request = bool(re.search(
        r"\b(what|how)\b.*\b(next|recommend|suggest|do now)\b|\bwhat would you recommend\b|\bwhat should i do next\b|"
        r"\b(?:can|could|would) you help me\b.*\b(find|shop|choose|discover)\b|\bhelp me\b.*\b(find|shop|choose|discover)\b",
        message or "",
        re.IGNORECASE,
    ))
    if not any(current_profile.get(key) for key in ("name", "interest", "budget")) and not next_step_request:
        return None, []

    current_context = list(previous_messages or []) + [f"user: {message}"]
    profile = extract_conversation_profile(current_context)
    if next_step_request and (profile.get("interest") or profile.get("budget")):
        interest = profile.get("interest", "products")
        budget = profile.get("budget")
        budget_text = f" within {budget}" if budget else ""
        greeting = f"Based on what you've shared, you're exploring {interest}{budget_text}. "
        return (
            greeting + "I'd suggest starting with products that match your requirements, then checking their specifications and available alternatives.",
            [
                {"label": "Show matching products", "message": f"Show me {interest}{budget_text}"},
                {"label": "Explore alternatives", "message": f"Find alternatives to {interest}{budget_text}"},
                {"label": "Update my budget", "message": "I want to increase my budget"},
            ],
        )

    # A budget disclosure attached to an explicit catalogue request must not
    # divert the shopper into onboarding; let product discovery handle it.
    has_catalogue_action = bool(re.search(
        r"\b(show|find|search|browse|list|recommend|display|get)\b",
        message or "",
        re.IGNORECASE,
    )) and bool(re.search(
        r"\b(products?|laptops?|phones?|mobiles?|smartphones?|headphones?|earbuds?|tablets?|tvs?|cameras?|monitors?|printers?)\b",
        message or "",
        re.IGNORECASE,
    ))
    if has_catalogue_action:
        return None, []

    name = profile.get("name")
    interest = profile.get("interest")
    budget = profile.get("budget")
    if interest and budget:
        greeting = f"Hi {name}! " if name else "Great! "
        response = (
            f"{greeting}You're looking for {interest}, and your budget is {budget}. "
            "I'll keep both in mind while we explore matching products."
        )
        return response, [
            {"label": "Show matching products", "message": f"Find {interest} within {budget}"},
            {"label": "Change my budget", "message": "I want to change my budget"},
            {"label": "Explore another category", "message": "I want to explore another product category"},
        ]

    if interest:
        greeting = f"Nice to meet you, {name}! " if name else "I'd be happy to help! "
        return (
            f"{greeting}You're looking for {interest}. What's your maximum budget?",
            [
                {"label": "Under ₹30,000", "message": "My budget is ₹30,000"},
                {"label": "Under ₹60,000", "message": "My budget is ₹60,000"},
                {"label": "Under ₹1,00,000", "message": "My budget is ₹1 lakh"},
            ],
        )

    if budget:
        greeting = f"Thanks, {name}! " if name else "Got it! "
        return (
            f"{greeting}Your maximum budget is {budget}. What type of product are you shopping for?",
            [
                {"label": "Gaming laptop", "message": "I'm looking for a gaming laptop"},
                {"label": "Smartphone", "message": "I'm looking for a smartphone"},
                {"label": "Headphones", "message": "I'm looking for headphones"},
            ],
        )

    greeting = f"Nice to meet you, {name}! " if name else "I'd love to help you shop! "
    return (
        f"{greeting}What product or category are you interested in, and what's your budget?",
        [
            {"label": "Gaming laptop", "message": "I'm looking for a gaming laptop"},
            {"label": "Smartphone", "message": "I'm looking for a smartphone"},
            {"label": "Browse products", "message": "Show me all products"},
        ],
    )


def answer_profile_question(message, previous_messages):
    """Answer explicit profile-recall questions without inventing missing details."""
    text = (message or "").strip()
    asks_name = bool(_NAME_QUESTION.search(text))
    asks_budget = bool(_BUDGET_QUESTION.search(text)) or bool(
        re.search(r"\b(?:current|latest|maximum|max)\s+budget\b", text, re.IGNORECASE)
    ) or (
        asks_name and bool(re.search(r"\band\s+(?:my\s+)?budget\b", text, re.IGNORECASE))
    )
    asks_interest = bool(_INTEREST_QUESTION.search(text)) or bool(
        re.search(r"\bshopping\s+categor(?:y|ies)\b|\bwhich\s+product\s+categor(?:y|ies)\s+(?:am|was)\s+i\s+interested\s+in\b|\b(?:what|which)\s+(?:[a-z0-9-]+\s+)?(?:laptops?|phones?|mobiles?|smartphones?|tablets?|computers?)\s+(?:(?:was|were|am)\s+i|i\s+(?:was|were|am))\s+looking\s+for\b", text, re.IGNORECASE)
    ) or (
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
        bool(re.search(r"\bwhat am i\b", text, re.IGNORECASE))
        and bool(re.search(r"\b(?:looking for|shopping for)\b", text, re.IGNORECASE))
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
