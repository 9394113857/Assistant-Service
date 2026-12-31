import logging
import math
import re

from app.services.ml_intent_scope import (
    SUPPORTED_REVIEW_INTENTS,
    model_matches_supported_scope,
)
from app.services.ml_model_loader import get_model

logger = logging.getLogger(__name__)

ML_CONFIDENCE_THRESHOLD = 0.60
RULE_OVERRIDE_THRESHOLD = 0.95

"""Rule-based intent detection for the web assistant.

Keep intent names aligned with app/services/intent_registry.py.
"""


def _detect_rule_intent(message: str):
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

    # Basic component explanations are general knowledge, not catalogue searches.
    if re.search(r"\bwhat does (?:ram|memory|ssd|storage|cpu|processor|gpu|graphics) do\b", msg):
        return "general_knowledge", 0.97, "rule_v6"

    # A greeting prefix must not swallow a message that also contains a
    # concrete catalogue request (for example, "Hi, I'm looking for a laptop").
    catalogue_action = re.search(
        r"\b(show|find|search|browse|list|display|looking for|want|need|do you have|recommend|suggest)\b",
        msg,
    )
    catalogue_subject = re.search(
        r"\b(products?|catalogue|catalog|laptops?|computers?|phones?|mobiles?|smartphones?|headphones?|earbuds?|tablets?|cameras?|tvs?|monitors?|printers?|gaming consoles?|item[- ]?\d+)\b",
        msg,
    )
    has_catalogue_request = bool(catalogue_action and catalogue_subject)

    # Login is an explicit UI action, not an unknown/general conversation.
    login_patterns = (
        r"^(?:please\s+)?(?:login|log\s*in|sign\s*in|signin|show\s+(?:me\s+)?login|open\s+login)(?:\s+now)?[.!?]*$",
        r"^(?:i\s+(?:want|need)\s+to\s+(?:login|log\s*in|sign\s*in)|please\s+(?:login|log\s*in|sign\s*in)|can\s+you\s+(?:show|open)\s+(?:the\s+)?login)(?:\s+now)?[.!?]*$",
    )
    if any(re.fullmatch(pattern, msg) for pattern in login_patterns):
        return "login", 0.99, "rule_v10"

    greeting_patterns = (
        r"^(hi+|hello+|hey+|hii+|heyy+)\b",
        r"^(good morning|good afternoon|good evening|good night)\b",
        r"\bhow are you\b",
        r"\b(thank you|thanks|thx)\b",
        r"^fine[!. ]*$",
    )
    if not has_catalogue_request and any(re.search(pattern, msg) for pattern in greeting_patterns):
        return "greeting", 0.96, "rule_v4"

    # Short customer phrases such as "orders", "my order", and "recent orders"
    # should open the order centre without technical wording.
    if re.fullmatch(r"(?:my\s+)?(?:orders?|recent\s+orders?)", msg):
        return "show_orders", 0.98, "rule_v8"

    # Explicit order lifecycle actions take precedence over generic order lookup.
    if re.fullmatch(r"(?:please\s+)?cancel(?:\s+(?:an?|my|the|this|that)\s+)?(?:order)?", msg):
        return "cancel_order", 0.98, "rule_v8"

    if re.search(r"\b(confirm|place)\s+(?:my\s+)?(?:checkout|order)\b|\bconfirm checkout\b", msg):
        return "checkout_confirm", 0.98, "rule_v5"
    if re.search(r"\b(checkout|proceed to checkout|go to checkout)\b", msg):
        return "checkout", 0.97, "rule_v5"
    if re.search(
        r"\b(cancel|cancellation)\b.*\b(order|purchase)\b|"
        r"\b(cancel my (?:last|latest|recent) order)\b|"
        r"\b(?:i\s+)?(?:do not|don\x27t|dont|no longer)\s+(?:want|need)\s+"
        r"(?:this|that|the|my)\s+(?:order|purchase)\b",
        msg,
    ):
        return "cancel_order", 0.97, "rule_v5"
    if re.search(
        r"\b(?:show|view|list|see)\b.*\b(?:placed|cancelled|canceled|processing|shipped|delivered|failed)\s+orders?\b",
        msg,
    ) or re.fullmatch(r"(?:my\s+)?(?:placed|cancelled|canceled|processing|shipped|delivered|failed)\s+orders?", msg):
        return "show_orders", 0.98, "rule_v8"

    # Search requests and explicit all-orders commands share the order-list handler.
    if re.search(r"\bsearch\s+(?:my\s+)?(?:(?:placed|cancelled|canceled|processing|shipped|delivered|failed)\s+)?orders?\s+for\s+\S+", msg):
        return "show_orders", 0.99, "rule_v9"
    if re.fullmatch(r"(?:show\s+)?(?:all\s+)?(?:my\s+)?orders?", msg):
        return "show_orders", 0.98, "rule_v9"

    # Payment and direct order-status questions must not fall through to order listing.
    if re.search(
        r"\b(payment|paid|refund)\b.*\b(status|state|successful|complete|completed|received)\b|"
        r"\b(?:status|state)\s+of\s+(?:my\s+)?payment\b",
        msg,
    ):
        return "payment_status", 0.98, "rule_v7"

    if re.search(
        r"\b(?:is|was|has)\s+(?:my\s+)?order\s*#?\d+\b.*\b(cancelled|canceled|placed|processing|shipped|delivered)\b|"
        r"\b(?:status|state)\s+of\s+(?:order\s*#?\d+|my\s+(?:latest|recent|last)\s+order)\b|"
        r"\border\s*#?\d+\b.*\b(?:status|state)\b",
        msg,
    ):
        return "order_status", 0.98, "rule_v7"

    # Delivery and parcel questions must be classified before the broad factual-question rule.
    track_order_pattern = (
        r"\b(track|tracking|shipping)\b|"
        r"\b(?:delivery|shipment)\s+(?:status|update|details)\b|"
        r"\bstatus\s+of\s+(?:my|the)\s+(?:(?:latest|recent|last)\s+)?order\b|"
        r"\bwhere(?:\x27s| is)\s+(?:(?:my|the)\s+)?(?:(?:latest|recent|last)\s+)?(?:package|parcel|shipment|order)\b"
    )
    if re.search(track_order_pattern, msg):
        return "track_order", 0.97, "rule_v5"

    if re.search(r"\b(order|orders)\b.*\b(details?|items?)\b|\b(details?|items?)\b.*\b(order|orders)\b", msg):
        return "show_order_details", 0.94, "rule_v5"

    if re.search(r"\b(?:show|view|list|see)\b.*\borders?\b", msg):
        return "show_orders", 0.96, "rule_v8"

    # Discount calculations are estimates only and never mutate cart prices.
    if re.search(r"\b(discount|save|savings|off)\b", msg) and re.search(r"\b(cart|basket)\b", msg):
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

    # A named-product purchase request is product discovery, not consent to
    # mutate the cart. The shopper must use an explicit add-to-cart action.
    named_purchase_pattern = (
        r"\b(?:i\s+)?(?:want|would like|wish)\s+to\s+(?:buy|purchase)\s+"
        r"(?!(?:this|that|the|a|an)\s+(?:product|item|one)\b)"
        r"[a-z0-9][a-z0-9\s'&().-]*"
    )
    if re.search(named_purchase_pattern, msg):
        return "product_detail", 0.92, "rule_v5"

    buy_product_pattern = (
        r"\b(?:i\s+)?(?:want|would like|wish)\s+to\s+(?:buy|purchase)\s+"
        r"(?:(?:this|that|the|a|an)\s+)?(?:product|item|one)\b"
    )
    # Mentioning an Add to Cart button while browsing is a request for
    # catalogue cards, not consent to mutate the cart. Keep explicit item-level
    # add commands (for example, "Add Item-21 to my cart") on the cart path.
    catalogue_card_request = bool(
        re.search(r"\b(show|find|search|browse|list|display)\b", msg)
        and re.search(
            r"\b(all\s+)?(products|laptops|computers|phones|mobiles|smartphones|headphones|earbuds|tablets|cameras|tvs|monitors|printers)\b",
            msg,
        )
        and re.search(
            r"\badd[- ]to[- ]cart\s+(buttons?|controls?|options?|actions?)\b|"
            r"\b(buttons?|controls?|options?|actions?)\b.*\badd[- ]to[- ]cart\b",
            msg,
        )
    )
    if (
        not catalogue_card_request
        and (
            re.search(r"\b(add|put|move|include)\b.*\b(cart|basket)\b", msg)
            or re.search(buy_product_pattern, msg)
        )
    ):
        return "add_to_cart", 0.96, "rule_v5"
    if re.search(r"\b(cart|basket)\b", msg) and not catalogue_card_request:
        return "view_cart", 0.94, "rule_v4"

    if re.search(r"\b(in stock|available in stock|stock availability|how many .*available)\b", msg):
        return "product_stock", 0.97, "rule_v6"

    if re.search(r"\b(colou?rs?|variants?|available options)\b", msg) and re.search(
        r"\b(item[- ]?\d+|laptop|phone|mobile|smartphone|tablet|camera|tv|monitor)\b",
        msg,
    ):
        return "product_detail", 0.97, "rule_v6"

    if re.search(
        r"\b(storage|ram|memory|processor|graphics|gpu|cpu|display|screen|battery|weight|warranty)\b",
        msg,
    ) and re.search(
        r"\b(laptop|phone|mobile|smartphone|tablet|camera|tv|monitor|item[- ]?\d+|it|this|that)\b",
        msg,
    ):
        return "product_detail", 0.97, "rule_v6"

    if re.search(r"\b(compare|comparison|difference between|which is better)\b|\bis\s+.+\s+better\b", msg):
        return "product_compare", 0.97, "rule_v6"

    if re.search(r"\b(alternatives?|similar products?|other options|another option)\b", msg):
        return "product_alternatives", 0.97, "rule_v6"

    if re.search(r"\b(details?|specifications?|specs)\b", msg) and re.search(
        r"\b(product|item|laptop|phone|mobile|smartphone|tablet|camera|tv)\b", msg
    ):
        return "product_detail", 0.97, "rule_v6"

    # Named model searches should reach the exact catalogue lookup even when
    # the model name is not one of the known generic product categories.
    if re.search(
        r"\b(?:show me|find|search for|do you have)\s+(?:the\s+)?[a-z][a-z0-9-]*\s+[a-z]*\d+[a-z0-9-]*\b",
        msg,
    ):
        return "product_detail", 0.97, "rule_v6"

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

    # Purchase-history recommendations are private account operations. Keep
    # them separate from public catalogue recommendations for guests.
    if re.search(
        r"\b(recommend|suggest)\b.*\b(?:based on my (?:previous |past )?(?:orders|history|purchases)|"
        r"from my (?:previous |past )?(?:orders|purchases))\b",
        msg,
    ):
        return "recommendation", 0.98, "rule_v6"

    if re.search(
        r"\b(personalized|personalised|my recommendations|recommendations for me|"
        r"recommend|recommendation|suggest)\b",
        msg,
    ):
        return "recommend_product", 0.92, "rule_v4"

    # Match common purchase-history forms, including the past-tense "purchased".
    if re.search(r"\b(order|orders|purchas(?:e|es|ed|ing))\b", msg):
        return "show_orders", 0.96, "rule_v5"

    if re.search(r"\b(costliest|most expensive|highest[- ]priced|highest price|priciest|dearest)\b", msg):
        return "costliest_product", 0.94, "rule_v4"

    if re.search(
        r"\b(help me choose|help choosing|choose a suitable|select a product|"
        r"what should i check|what to check|before choosing|before buying|"
        r"for programming|for office work|for gaming|for photography|for video editing|"
        r"for graphic design|for students?|for daily use|for work)\b",
        msg,
    ):
        return "product_advice", 0.97, "rule_v6"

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



def detect_intent_with_source(message: str):
    """Detect an intent using the validated dynamic registered-class model.

    Deterministic rules continue to own intents outside the model class list. For
    classes present in the validated artifact, a confident model prediction is used unless
    it conflicts with a very strong existing rule for a sensitive cart/order
    action. Any missing, invalid, low-confidence, or failing model safely
    falls back to the existing rule detector.
    """
    rule_intent, rule_confidence, rule_version = _detect_rule_intent(message)
    normalized = re.sub(r"\s+", " ", (message or "").lower().strip())

    if not normalized:
        return rule_intent, rule_confidence, rule_version, "rule"

    # Preserve every existing deterministic intent outside the trained model class list. The classifier must not absorb them.
    if rule_intent not in SUPPORTED_REVIEW_INTENTS and rule_intent != "unknown":
        return rule_intent, rule_confidence, rule_version, "rule"

    model, loaded_model_version = get_model()
    if model is None:
        return rule_intent, rule_confidence, rule_version, "rule"

    try:
        if not model_matches_supported_scope(model):
            logger.warning("Runtime ML model rejected because its classes do not match the approved scope.")
            return rule_intent, rule_confidence, rule_version, "rule"

        predicted_values = model.predict([normalized])
        probability_values = model.predict_proba([normalized])
        classes = getattr(model, "classes_", None)
        if classes is None:
            named_steps = getattr(model, "named_steps", {})
            classifier = named_steps.get("classifier") if hasattr(named_steps, "get") else None
            classes = getattr(classifier, "classes_", None)

        class_names = [str(label) for label in classes]
        if rule_intent != "unknown" and rule_intent not in class_names:
            return rule_intent, rule_confidence, rule_version, "rule"

        if len(predicted_values) == 0 or len(probability_values) == 0 or len(probability_values[0]) == 0:
            raise ValueError("The ML model returned an empty prediction.")

        predicted_intent = str(predicted_values[0])
        if predicted_intent not in class_names:
            raise ValueError("The ML prediction is outside the approved class list.")

        probability_row = list(probability_values[0])
        if len(probability_row) != len(class_names):
            raise ValueError("The ML probability output does not match the model classes.")

        confidence = float(probability_row[class_names.index(predicted_intent)])
        if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
            raise ValueError("The ML model returned an invalid confidence score.")

        if confidence < ML_CONFIDENCE_THRESHOLD:
            logger.info(
                "Runtime ML prediction below confidence threshold: intent=%s confidence=%.3f "
                "threshold=%.3f; falling back to rule intent=%s confidence=%.3f.",
                predicted_intent,
                confidence,
                ML_CONFIDENCE_THRESHOLD,
                rule_intent,
                rule_confidence,
            )
            return rule_intent, rule_confidence, rule_version, "rule"

        # The model may not invent a consequential mutation. Adding to a
        # cart, cancelling an order, or initiating checkout requires the
        # existing explicit rule signal; the model cannot create that signal.
        if predicted_intent in {"add_to_cart", "cancel_order", "checkout", "checkout_confirm"} and rule_intent != predicted_intent:
            logger.info(
                "ML mutation prediction %s blocked because the explicit rule signal was %s.",
                predicted_intent,
                rule_intent,
            )
            return rule_intent, rule_confidence, rule_version, "rule"

        # Keep high-confidence existing cart/order/checkout rules as a safety guard
        # when the ML model disagrees. A future model-quality milestone can
        # relax this only after per-class evaluation proves it safe.
        if (
            rule_intent in class_names
            and rule_confidence >= RULE_OVERRIDE_THRESHOLD
            and predicted_intent != rule_intent
        ):
            logger.info(
                "ML prediction %s overridden by strong rule %s (confidence %.3f).",
                predicted_intent,
                rule_intent,
                rule_confidence,
            )
            return rule_intent, rule_confidence, rule_version, "rule"

        logger.info(
            "Runtime ML intent detected: intent=%s confidence=%.3f model_version=%s",
            predicted_intent,
            confidence,
            loaded_model_version,
        )
        return predicted_intent, confidence, loaded_model_version, "ml"

    except Exception:
        logger.exception("Runtime ML intent prediction failed; using rule-based fallback.")
        return rule_intent, rule_confidence, rule_version, "rule"


def detect_intent(message: str):
    """Return the legacy deterministic rule result for compatibility callers."""
    return _detect_rule_intent(message)
