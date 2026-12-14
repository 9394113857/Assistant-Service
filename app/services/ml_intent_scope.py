"""Trusted Assistant-Service intent catalogue and dynamic model checks.

The review catalogue is intentionally narrower than every legacy handler alias.
A label must be present here and have an application handler before it can be
included in a promoted ML artifact.
"""

SUPPORTED_REVIEW_INTENTS = (
    "add_to_cart",
    "assistant_about",
    "assistant_identity",
    "cancel_order",
    "checkout",
    "checkout_confirm",
    "cheaper_product",
    "clarification",
    "costliest_product",
    "general_knowledge",
    "greeting",
    "product_advice",
    "product_alternatives",
    "product_category",
    "product_compare",
    "product_detail",
    "product_price",
    "product_stock",
    "recommend_product",
    "show_order_details",
    "show_orders",
    "show_products",
    "track_order",
    "unknown",
    "view_cart",
    "weather",
)

# Preserve the original five-class tuple for legacy callers and tests. New
# runtime/model promotion logic must use SUPPORTED_REVIEW_INTENTS instead.
INITIAL_ML_INTENTS = (
    "add_to_cart",
    "view_cart",
    "show_orders",
    "track_order",
    "cancel_order",
)

LEGACY_ML_INTENTS = frozenset(INITIAL_ML_INTENTS)


def get_model_classes(candidate):
    """Read classes from either a sklearn estimator or a sklearn Pipeline."""
    classes = getattr(candidate, "classes_", None)
    if classes is None:
        named_steps = getattr(candidate, "named_steps", {})
        classifier = named_steps.get("classifier") if hasattr(named_steps, "get") else None
        classes = getattr(classifier, "classes_", None)
    if classes is None:
        return None
    try:
        return tuple(str(label) for label in classes)
    except TypeError:
        return None


def model_matches_supported_scope(candidate):
    """Accept two or more unique classes, all in the trusted review catalogue."""
    classes = get_model_classes(candidate)
    if not classes or len(classes) < 2 or len(classes) != len(set(classes)):
        return False
    return set(classes).issubset(set(SUPPORTED_REVIEW_INTENTS))


def model_matches_initial_scope(candidate):
    """Validate the original five-class artifact contract for legacy callers."""
    classes = get_model_classes(candidate)
    if not classes or len(classes) != len(INITIAL_ML_INTENTS):
        return False
    return set(classes) == set(INITIAL_ML_INTENTS)
