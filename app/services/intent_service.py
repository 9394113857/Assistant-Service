import re

"""Rule-based intent detection for the web assistant.

Keep intent names aligned with app/services/intent_registry.py.
"""


def detect_intent(message: str):
    """Return (intent, confidence_score, model_version)."""
    msg = re.sub(r"\s+", " ", (message or "").lower().strip())

    if not msg:
        return "unknown", 0.0, "rule_v4"

    if any(p in msg for p in (
        "who made you", "who built you", "who created you", "who developed you",
        "who are you", "your name"
    )):
        return "assistant_identity", 0.99, "rule_v4"

    about_patterns = (
        r"\bwhat can you (?:do|help me with|help with)\b",
        r"\bhow can you help(?: me)?\b",
        r"\bwhat (?:services|features) do you offer\b",
        r"\bwhat (?:services and features|capabilities) (?:are available|do you have)\b",
        r"\btell me about your capabilities\b",
        r"\b(?:tell me about|information about) (?:your )?services\b",
        r"\bwhat do you offer\b",
        r"^#?(?:about|help|features)$",
    )
    if any(re.search(pattern, msg) for pattern in about_patterns) or re.search(
        r"\bhelp me with something else\b|\bstart over\b", msg
    ):
        return "assistant_about", 0.98, "rule_v4"

    if re.search(r"\b(explain that|in simpler words|in simpler terms|simpler words)\b", msg):
        return "clarification", 0.90, "rule_v4"

    greeting_patterns = (
        r"^(hi+|hello+|hey+|hii+|heyy+)\b",
        r"^(good morning|good afternoon|good evening|good night)\b",
        r"\bhow are you\b",
        r"\b(thank you|thanks|thx)\b",
        r"^fine[!. ]*$",
    )
    if any(re.search(pattern, msg) for pattern in greeting_patterns):
        return "greeting", 0.96, "rule_v4"

    # Explicit order lifecycle actions take precedence over generic order lookup.
    if re.search(r"\b(confirm|place)\s+(?:my\s+)?(?:checkout|order)\b|\bconfirm checkout\b", msg):
        return "checkout_confirm", 0.98, "rule_v5"
    if re.search(r"\b(checkout|proceed to checkout|go to checkout)\b", msg):
        return "checkout", 0.97, "rule_v5"
    if re.search(r"\b(cancel|cancellation)\b.*\b(order|purchase)\b|\b(cancel my (?:last|latest) order)\b", msg):
        return "cancel_order", 0.97, "rule_v5"
    if re.search(r"\b(order|orders)\b.*\b(details?|items?)\b|\b(details?|items?)\b.*\b(order|orders)\b", msg):
        return "show_order_details", 0.94, "rule_v5"

    # Discount calculations are estimates only and never mutate cart prices.
    if re.search(r"\\b(discount|save|savings)\\b", msg) and re.search(r"\\b(cart|basket)\\b", msg):
        return "calculate_cart_discount", 0.98, "rule_v5"

    # Cart mutations must be detected before the generic cart/basket lookup.
    # Also accept concise commands such as "remove Gaming Laptop Pro" when the
    # shopper is clearly issuing a cart-item action without saying "from my cart".
    remove_cart_pattern = (
        r"\b(remove|delete|discard)\b.*\b(cart|basket|item|product)\b|"
        r"\b(remove|delete|discard)\b.*\bfrom\s+(?:my\s+)?(?:cart|basket)\b"
    )
    remove_named_item_pattern = (
        r"^(?:please\s+)?(?:remove|delete|discard)\s+"
        r"(?!(?:(?:my|the)\s+)?(?:order|account|profile|address|message|file|history)\b)"
        r"[a-z0-9][a-z0-9\s'&().-]*$"
    )
    if re.search(remove_cart_pattern, msg) or re.search(remove_named_item_pattern, msg):
        return "remove_from_cart", 0.98, "rule_v5"

    quantity_action = r"\b(increase|decrease|raise|lower|reduce|increment|decrement|set|change|update|make)\b"
    quantity_target = r"\b(quantity|qty|cart|basket|to\s+\d+|by\s+\d+)\b"
    if re.search(quantity_action, msg) and re.search(quantity_target, msg):
        return "update_cart_quantity", 0.98, "rule_v5"

    if re.search(r"\b(add|put|move|include)\b.*\b(cart|basket)\b", msg):
        return "add_to_cart", 0.96, "rule_v4"
    if re.search(r"\b(cart|basket)\b", msg):
        return "view_cart", 0.94, "rule_v4"

    if re.search(r"\b(in stock|available in stock|stock availability|how many .*available)\b", msg):
        return "product_stock", 0.94, "rule_v4"

    if re.search(r"\b(compare|comparison|difference between|which is better)\b", msg):
        return "product_compare", 0.93, "rule_v4"

    if re.search(r"\b(alternatives?|similar products?|other options)\b", msg):
        return "product_alternatives", 0.92, "rule_v4"

    if re.search(r"\b(details?|specifications?|specs)\b", msg) and re.search(
        r"\b(product|item|laptop|phone|mobile|smartphone|tablet|camera|tv)\b", msg
    ):
        return "product_detail", 0.92, "rule_v4"

    if re.search(r"\b(price|cost|how much)\b", msg) and re.search(
        r"\b(product|item|this|that|it|laptop|phone|mobile|smartphone|tablet|camera|tv)\b",
        msg,
    ):
        return "product_price", 0.92, "rule_v4"

    public_patterns = (
        (r"\b(weather|temperature)\b|\b(is it|will it be) (?:hot|cold|raining|rainy|sunny|windy)\b", "weather"),
        (r"\b(wiki|wikipedia)\b", "wikipedia"),
        (r"\b(movie|film)\b", "movie"),
        (r"\b(book)\b", "book"),
        (r"\b(synonym|synonyms)\b", "synonym"),
        (r"\b(meaning|define|definition)\b", "meaning"),
        (r"\b(news|headlines)\b", "news"),
        (r"\b(joke|jokes)\b", "joke"),
        (r"\b(fact|facts)\b", "random_fact"),
        (r"\b(quote|quotes)\b", "quote"),
        (r"\b(corona|covid|coronastats)\b", "covid_stats"),
    )
    for pattern, intent in public_patterns:
        if re.search(pattern, msg):
            return intent, 0.94, "rule_v4"

    if re.search(r"\b(track|tracking)\b", msg):
        return "track_order", 0.92, "rule_v4"

    if re.search(r"\b(order|orders)\b", msg):
        return "show_orders", 0.92, "rule_v4"

    if re.search(r"\b(costliest|most expensive|highest[- ]priced|highest price|priciest|dearest)\b", msg):
        return "costliest_product", 0.94, "rule_v4"

    if re.search(
        r"\b(personalized|personalised|my recommendations|recommendations for me|"
        r"based on my (orders|history|purchases)|recommend|recommendation|suggest)\b",
        msg,
    ):
        return "recommend_product", 0.92, "rule_v4"

    if re.search(
        r"\b(help me choose|help choosing|choose a suitable|select a product|"
        r"for programming|for office work|for gaming|for photography|for video editing|"
        r"for graphic design|for students?|for daily use|for work)\b",
        msg,
    ):
        return "product_advice", 0.90, "rule_v4"

    if re.search(r"\b(cheapest|cheaper|lowest[- ]priced|lowest price|least expensive)\b", msg):
        return "cheaper_product", 0.94, "rule_v4"

    if re.search(
        r"\b(cheap|affordable|budget|under|below|less than|within|up to|"
        r"between|from|above|over|more than|greater than|at least|minimum price|"
        r"maximum|minimum|max|min)\b",
        msg,
    ):
        return "cheaper_product", 0.92, "rule_v4"

    category_pattern = (
        r"\b(phones?|mobiles?|smartphones?|laptops?|computers?|"
        r"earbuds?|headphones?|tablets?|watches?|electronics|accessories|"
        r"tvs?|televisions?|monitors?|printers?|cameras?|projectors?|"
        r"gaming consoles?|playstation|xbox)\b"
    )
    if re.search(category_pattern, msg):
        return "product_category", 0.90, "rule_v4"

    if re.search(
        r"\b(product|products|catalog|catalogue|items|inventory|"
        r"what do you sell|what can i buy)\b",
        msg,
    ):
        return "show_products", 0.90, "rule_v4"

    factual_pattern = (
        r"\b(capital of|what is|what are|who is|where is|when was|"
        r"how does|why does|which country|which city)\s+"
        r"(?!this\b|that\b|it\b|there\b)([a-z0-9][a-z0-9 _'-]{1,})"
    )
    if re.search(factual_pattern, msg):
        return "general_knowledge", 0.82, "rule_v4"

    return "unknown", 0.0, "rule_v4"
