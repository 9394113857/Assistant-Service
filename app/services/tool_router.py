import os
import re

import requests
from flask import request

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL")
CART_SERVICE_URL = os.getenv("CART_SERVICE_URL")
RECO_SERVICE_URL = os.getenv("RECO_SERVICE_URL")

PRODUCT_REQUEST_TIMEOUT = 10


def _product_price(product):
    """Return a numeric price for sorting/filtering, or None when invalid."""
    try:
        value = product.get("price")
        if value is None:
            return None
        if isinstance(value, str):
            value = re.sub(r"[^0-9.]", "", value)
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_product_price(value):
    """Format product prices consistently as Indian Rupees."""
    amount = _product_price({"price": value})
    if amount is None:
        return str(value) if value is not None else "N/A"
    formatted_amount = f"{amount:,.0f}" if amount.is_integer() else f"{amount:,.2f}"
    return f"₹{formatted_amount}"


def _normalize_category(value):
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").lower()))


def _matches_product_query(product, message, catalog_categories=None):
    """Match requested categories using catalogue labels and safe aliases."""
    text = (message or "").lower()
    category = _normalize_category(product.get("category"))
    product_text = " ".join(
        str(product.get(field, "") or "")
        for field in ("name", "category")
    ).lower()
    product_words = {
        word.rstrip("s") for word in re.findall(r"[a-z0-9]+", product_text)
    }

    # Prefer exact category labels that actually exist in the current catalogue.
    requested_catalog_categories = set()
    for label in catalog_categories or []:
        normalized = _normalize_category(label)
        if normalized and re.search(
            r"\b" + re.escape(normalized).replace(r"\ ", r"\s+") + r"\b",
            text,
        ):
            requested_catalog_categories.add(normalized)

    if requested_catalog_categories:
        return category in requested_catalog_categories

    alias_patterns = {
        r"\bsmart[\s-]*phones?\b": {"smart", "smartphone", "phone", "mobile", "cellphone"},
        r"\bmobile[\s-]*phones?\b": {"mobile", "phone", "smartphone", "cellphone"},
        r"\bphones?\b": {"phone", "mobile", "smartphone", "cellphone"},
        r"\bmobiles?\b": {"mobile", "phone", "smartphone", "cellphone"},
        r"\blaptops?\b": {"laptop", "computer", "notebook"},
        r"\bcomputers?\b": {"computer", "laptop", "notebook"},
        r"\bheadphones?\b": {"headphone", "headset", "earphone", "earbud"},
        r"\bearbuds?\b": {"earbud", "earphone", "headphone"},
        r"\btablets?\b": {"tablet", "ipad"},
        r"\bsmart[\s-]*watches?\b": {"smartwatch", "watch"},
        r"\bwatches?\b": {"watch", "smartwatch"},
        r"\belectronics\b": {"electronics"},
        r"\baccessories\b": {"accessory", "accessories"},
        r"\b(tvs?|televisions?)\b": {"tv", "television"},
        r"\bmonitors?\b": {"monitor", "display"},
        r"\bprinters?\b": {"printer"},
        r"\bcameras?\b": {"camera", "dslr", "mirrorless"},
        r"\b(gaming consoles?|playstation|xbox)\b": {"console", "playstation", "xbox"},
        r"\bprojectors?\b": {"projector"},
    }

    requested_aliases = set()
    for pattern, aliases in alias_patterns.items():
        if re.search(pattern, text):
            requested_aliases.update(aliases)

    # Keep major-product searches from accidentally returning their accessories
    # as primary products (for example, a phone case in a smartphone search).
    requested_family = _major_product_family({"name": text})
    if requested_family:
        # Preserve meaningful subcategory qualifiers such as "gaming" in
        # "gaming laptop"; a generic laptop must not be presented as a gaming laptop.
        product_details = " ".join(
            str(product.get(field, "") or "")
            for field in ("name", "category", "description")
        ).lower()
        specific_modifiers = {
            "gaming", "business", "workstation", "ultrabook", "student",
            "professional", "creator", "rugged",
        }
        requested_modifiers = {
            word for word in re.findall(r"[a-z0-9]+", text)
            if word in specific_modifiers
        }
        return (
            _major_product_family(product) == requested_family
            and requested_modifiers.issubset(set(re.findall(r"[a-z0-9]+", product_details)))
        )

    if requested_aliases:
        return bool(product_words.intersection(requested_aliases))

    # Conservative fallback for a product name explicitly mentioned by the user.
    ignored_words = {
        "show", "list", "find", "get", "display", "all", "available",
        "some", "me", "the", "for", "with", "please", "i", "want",
        "looking", "search", "products", "product", "items", "category",
        "under", "below", "within", "budget", "cheap", "cheapest", "cheaper",
        "costliest", "expensive", "priciest", "affordable", "lowest", "highest",
        "price", "low", "less", "than", "up", "to", "over", "above", "between",
        "from", "and", "maximum", "minimum", "recommend", "recommendation",
        "suggest", "do", "you", "have", "any", "is", "your", "what", "are",
        "a", "an", "programming", "office", "work", "daily", "usage",
    }
    query_words = {
        word.rstrip("s")
        for word in re.findall(r"[a-z0-9]+", text)
        if len(word) > 2 and word not in ignored_words
    }
    if not query_words:
        return True
    return bool(query_words.intersection(product_words))


def _parse_price_amount(value, unit=""):
    amount = float(str(value).replace(",", ""))
    unit = (unit or "").lower()
    if unit in {"k", "thousand"}:
        amount *= 1000
    elif unit in {"lakh", "lac", "l"}:
        amount *= 100000
    return amount


def _extract_price_bounds(message):
    """Extract a lower/upper price range from common customer phrasing."""
    text = (message or "").lower()

    amount = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lac|l)?"

    between_match = re.search(
        r"\bbetween\s+" + amount + r"\s+(?:and|to|-)\s+" + amount + r"\b",
        text,
    )
    if between_match:
        lower = _parse_price_amount(between_match.group(1), between_match.group(2))
        upper = _parse_price_amount(between_match.group(3), between_match.group(4))
        return {
            "lower": min(lower, upper),
            "upper": max(lower, upper),
            "lower_inclusive": True,
            "upper_inclusive": True,
        }

    # Also accept shorthand ranges such as "₹20k-₹50k".
    shorthand_match = re.search(
        r"(?<![a-z0-9])" + amount + r"\s*(?:-|to)\s*" + amount + r"\b",
        text,
    )
    if shorthand_match:
        lower = _parse_price_amount(shorthand_match.group(1), shorthand_match.group(2))
        upper = _parse_price_amount(shorthand_match.group(3), shorthand_match.group(4))
        return {
            "lower": min(lower, upper),
            "upper": max(lower, upper),
            "lower_inclusive": True,
            "upper_inclusive": True,
        }

    # Accept both "within ₹60,000" and "within my ₹60,000 budget".
    within_budget_match = re.search(
        r"\bwithin\s+(?:my\s+)?" + amount + r"\s+budget\b",
        text,
    )
    if within_budget_match:
        value = _parse_price_amount(within_budget_match.group(1), within_budget_match.group(2))
        return {
            "lower": None,
            "upper": value,
            "lower_inclusive": True,
            "upper_inclusive": True,
        }

    bound_match = re.search(
        r"\b(under|below|less than|up to|within|maximum(?: budget)?(?: of)?|"
        r"max(?: budget)?(?: of)?|above|over|more than|greater than|at least|"
        r"minimum(?: budget)?(?: of)?|min(?: budget)?(?: of)?|budget(?:\s+(?:is|to|of))?)\b\s*" + amount,
        text,
    )
    if not bound_match:
        return None

    operator = bound_match.group(1)
    value = _parse_price_amount(bound_match.group(2), bound_match.group(3))
    if operator in {"above", "over", "more than", "greater than"}:
        return {
            "lower": value,
            "upper": None,
            "lower_inclusive": False,
            "upper_inclusive": True,
        }
    if operator.startswith("at least") or operator.startswith("minimum") or operator.startswith("min"):
        return {
            "lower": value,
            "upper": None,
            "lower_inclusive": True,
            "upper_inclusive": True,
        }
    if operator in {"up to", "within"} or operator.startswith("maximum") or operator.startswith("max") or operator.startswith("budget"):
        return {
            "lower": None,
            "upper": value,
            "lower_inclusive": True,
            "upper_inclusive": True,
        }
    return {
        "lower": None,
        "upper": value,
        "lower_inclusive": True,
        "upper_inclusive": False,
    }


def _extract_price_limit(message):
    """Backward-compatible helper returning the requested single price bound."""
    bounds = _extract_price_bounds(message)
    if not bounds:
        return None
    return bounds["upper"] if bounds["upper"] is not None else bounds["lower"]



# Cross-sell only from major products. Small accessories never trigger another
# recommendation carousel, which keeps the shopping conversation lightweight.
_RELATED_PRODUCT_TERMS = {
    "smartphone": ("case", "cover", "screen protector", "tempered glass", "charger", "power bank", "earbuds", "headphones"),
    "laptop": ("mouse", "keyboard", "laptop bag", "sleeve", "cooling pad", "usb hub", "laptop stand", "external drive"),
    "tv": ("soundbar", "speaker", "hdmi cable", "tv mount", "wall mount", "streaming stick"),
    "monitor": ("monitor arm", "hdmi cable", "webcam", "speaker"),
    "printer": ("ink", "toner", "printer paper"),
    "camera": ("tripod", "memory card", "camera bag", "camera lens"),
    "gaming console": ("controller", "gaming headset", "game"),
    "projector": ("projector screen", "hdmi cable", "mount", "speaker"),
}

def _major_product_family(product):
    product_name = str(product.get("name", "") or "").lower()
    accessory_markers = (
        "phone case", "case", "cover", "screen protector", "tempered glass",
        "charger", "power bank", "earbud", "headphone", "mouse", "keyboard",
        "laptop bag", "sleeve", "cooling pad", "usb hub", "laptop stand",
        "external drive", "soundbar", "speaker", "hdmi cable", "tv mount",
        "wall mount", "streaming stick", "monitor arm", "webcam", "ink",
        "toner", "printer paper", "tripod", "memory card", "camera bag",
        "camera lens", "controller", "gaming headset", "projector screen",
    )
    if any(marker in product_name for marker in accessory_markers):
        return None

    text = " ".join(str(product.get(field, "") or "") for field in ("name", "category", "description")).lower()
    patterns = (
        ("smartphone", r"\b(smart ?phones?|mobile phones?|cell ?phones?|phones?|mobiles?)\b"),
        ("laptop", r"\b(laptops?|notebook computers?)\b"),
        ("tv", r"\b(tvs?|televisions?)\b"),
        ("monitor", r"\b(monitors?|displays?)\b"),
        ("printer", r"\b(printers?)\b"),
        ("camera", r"\b(cameras?|dslr|mirrorless)\b"),
        ("gaming console", r"\b(playstation|xbox|nintendo switches?|gaming consoles?)\b"),
        ("projector", r"\b(projectors?)\b"),
    )
    for family, pattern in patterns:
        if re.search(pattern, text):
            return family
    return None


def _related_products(products, catalogue, message=""):
    """Return add-ons only when the customer explicitly asks about a major product."""
    requested_family = _major_product_family({"name": message})
    if not requested_family:
        return []

    families = {
        family
        for product in products
        if isinstance(product, dict)
        for family in [_major_product_family(product)]
        if family == requested_family
    }
    if not families:
        return []

    terms = tuple(term for family in families for term in _RELATED_PRODUCT_TERMS[family])
    selected_ids = {str(p.get("id")) for p in products if p.get("id") is not None}
    selected_names = {str(p.get("name", "")).strip().lower() for p in products}
    suggestions = []
    seen = set()
    for candidate in catalogue:
        if not isinstance(candidate, dict):
            continue
        candidate_id = str(candidate.get("id")) if candidate.get("id") is not None else None
        candidate_name = str(candidate.get("name", "")).strip()
        candidate_text = " ".join(
            str(candidate.get(field, "") or "")
            for field in ("name", "category", "description")
        ).lower()
        if not candidate_name or candidate_name.lower() in selected_names:
            continue
        if candidate_id and candidate_id in selected_ids:
            continue
        if not any(term in candidate_text for term in terms):
            continue
        key = candidate_id or candidate_name.lower()
        if key in seen:
            continue
        seen.add(key)
        suggestions.append(candidate)
        if len(suggestions) == 3:
            break
    return suggestions

def handle_product_request(message=""):
    """Fetch catalogue products and apply category, budget, range and price ranking."""
    if not PRODUCT_SERVICE_URL:
        return "Product service is not configured. Please check PRODUCT_SERVICE_URL."

    try:
        response = requests.get(PRODUCT_SERVICE_URL, timeout=PRODUCT_REQUEST_TIMEOUT)
        response.raise_for_status()
        products = response.json()

        if not isinstance(products, list):
            return "Product service returned an unexpected response."
        if not products:
            return "No products available right now."

        all_products = products

        normalized_message = (message or "").lower()
        catalog_categories = list(dict.fromkeys(
            product.get("category")
            for product in products
            if isinstance(product, dict) and product.get("category")
        ))

        # If the customer names a specific catalogue product, prefer that exact
        # product over the broader category (e.g. "Gaming Laptop Pro" vs all laptops).
        explicit_product_matches = []
        generic_product_names = {
            "laptop", "computer", "phone", "mobile", "smartphone",
            "tablet", "camera", "tv", "monitor", "printer",
        }
        specific_category_modifiers = (
            "gaming", "business", "workstation", "ultrabook", "student",
            "professional", "creator", "rugged",
        )
        for product in products:
            product_name = str(product.get("name", "") or "").strip()
            normalized_name = product_name.lower()
            # A generic catalogue item such as "Laptop" is not an exact
            # product-name request when the shopper specifies "gaming laptop".
            has_specific_modifier = any(
                re.search(
                    r"\b" + re.escape(modifier) + r"\s+" + re.escape(normalized_name) + r"\b",
                    normalized_message,
                )
                for modifier in specific_category_modifiers
            )
            if normalized_name in generic_product_names and has_specific_modifier:
                continue
            if product_name and re.search(
                r"(?<![a-z0-9])" + re.escape(normalized_name) + r"(?![a-z0-9])",
                normalized_message,
            ):
                explicit_product_matches.append(product)

        if explicit_product_matches:
            longest_name = max(
                len(str(product.get("name", ""))) for product in explicit_product_matches
            )
            products = [
                product for product in explicit_product_matches
                if len(str(product.get("name", ""))) == longest_name
            ]

        # Apply a category filter only when the customer actually names one.
        category_filtered = False
        category_patterns = (
            r"\bsmart[\s-]*phones?\b", r"\bmobile[\s-]*phones?\b",
            r"\bphones?\b", r"\bmobiles?\b", r"\blaptops?\b",
            r"\bcomputers?\b", r"\bheadphones?\b", r"\bearbuds?\b",
            r"\btablets?\b", r"\bsmart[\s-]*watches?\b", r"\bwatches?\b",
            r"\belectronics\b", r"\baccessories\b", r"\b(tvs?|televisions?)\b",
            r"\bmonitors?\b", r"\bprinters?\b", r"\bcameras?\b",
            r"\b(gaming consoles?|playstation|xbox)\b", r"\bprojectors?\b",
        )
        has_known_category = any(
            re.search(pattern, normalized_message) for pattern in category_patterns
        )
        has_catalog_category = any(
            re.search(
                r"\b" + re.escape(_normalize_category(category)).replace(r"\ ", r"\s+") + r"\b",
                normalized_message,
            )
            for category in catalog_categories
            if _normalize_category(category)
        )
        if (not explicit_product_matches) and (has_known_category or has_catalog_category):
            products = [
                product for product in products
                if _matches_product_query(product, normalized_message, catalog_categories)
            ]
            if not products:
                return (
                    "There are currently no available products matching that category in the catalogue. "
                    "Please try again later or explore another category."
                )
            category_filtered = True

        # Keep the category result set so a budget miss can fall back to relevant
        # products in the same category instead of returning an empty list.
        category_products = list(products)
        budget_fallback = False
        price_bounds = _extract_price_bounds(normalized_message)
        if price_bounds:
            lower = price_bounds["lower"]
            upper = price_bounds["upper"]
            products = [
                product for product in products
                if _product_price(product) is not None
                and (
                    lower is None
                    or (
                        _product_price(product) >= lower
                        if price_bounds["lower_inclusive"]
                        else _product_price(product) > lower
                    )
                )
                and (
                    upper is None
                    or (
                        _product_price(product) <= upper
                        if price_bounds["upper_inclusive"]
                        else _product_price(product) < upper
                    )
                )
            ]
            if not products:
                # For an upper-budget miss, retain the category results and
                # clearly disclose that the displayed alternatives may exceed it.
                if category_filtered and lower is None and upper is not None:
                    products = category_products
                    budget_fallback = True
                else:
                    if lower is not None and upper is not None:
                        range_label = (
                            f"between {_format_product_price(lower)} and "
                            f"{_format_product_price(upper)}"
                        )
                    elif upper is not None:
                        range_label = (
                            f"at or below {_format_product_price(upper)}"
                            if price_bounds["upper_inclusive"]
                            else f"below {_format_product_price(upper)}"
                        )
                    else:
                        range_label = (
                            f"at or above {_format_product_price(lower)}"
                            if price_bounds["lower_inclusive"]
                            else f"above {_format_product_price(lower)}"
                        )
                    return (
                        f"No products were found {range_label} in the selected category. "
                        "Try a different budget or category."
                    )

        costliest = re.search(
            r"\b(costliest|most expensive|highest[- ]priced|highest price|priciest|dearest)\b",
            normalized_message,
        )
        cheapest = re.search(
            r"\b(cheapest|cheaper|lowest[- ]priced|lowest price|least expensive)\b",
            normalized_message,
        )

        if costliest:
            products = sorted(
                products,
                key=lambda product: (
                    _product_price(product) is None,
                    -_product_price(product) if _product_price(product) is not None else 0,
                ),
            )
            heading = "Here are the highest-priced matching products:"
        elif cheapest or price_bounds:
            products = sorted(
                products,
                key=lambda product: (
                    _product_price(product) is None,
                    _product_price(product) if _product_price(product) is not None else float("inf"),
                ),
            )
            if budget_fallback:
                heading = (
                    "No products in the requested category fit your budget of "
                    f"{_format_product_price(price_bounds['upper'])}. "
                    "Here are the available products in that category; check each price because "
                    "these alternatives may exceed your budget:"
                )
            else:
                heading = "Here are the matching products, sorted by lowest price:"
        else:
            heading = "Here are the matching products:"

        result = heading + "\n"
        show_details = bool(re.search(r"\b(details?|specifications?|specs)\b", normalized_message))
        for product in products[:10]:
            name = product.get("name", "Unknown")
            price = _format_product_price(product.get("price"))
            category = product.get("category")
            category_label = f" | Category: {category}" if category else ""
            variants = product.get("variants")
            variant_labels = []
            if isinstance(variants, list):
                seen_colors = set()
                for variant in variants:
                    if not isinstance(variant, dict):
                        continue
                    color = str(variant.get("color") or "").strip()
                    if color and color.casefold() not in seen_colors:
                        seen_colors.add(color.casefold())
                        stock = variant.get("stock")
                        if isinstance(stock, int):
                            stock_label = "out of stock" if stock <= 0 else f"{stock} in stock"
                            variant_labels.append(f"{color} ({stock_label})")
                        else:
                            variant_labels.append(color)
            if not variant_labels:
                legacy_color = str(product.get("color") or "").strip()
                if legacy_color:
                    variant_labels.append(legacy_color)
            colors_label = f" | Colors: {', '.join(variant_labels)}" if variant_labels else " | Colors: Not listed"
            description = str(product.get("description", "") or "").strip()
            details_label = f" | Description: {description}" if show_details and description else ""
            result += f"- {name} | Price: {price}{category_label}{colors_label}{details_label}\n"
            if show_details and not description:
                result += "  Additional specifications are not available in the current catalogue.\n"

        # Keep add-ons out of the main results. The storefront chat UI renders
        # this marked section as a collapsed, customer-controlled disclosure.
        related = (
            []
            if budget_fallback
            else _related_products(products[:10], catalogue=all_products, message=normalized_message)
        )
        if related:
            result += "\n__RELATED_PRODUCTS__\nYou may also need (optional):\n"
            for product in related:
                name = product.get("name", "Unknown")
                price = _format_product_price(product.get("price"))
                category = product.get("category")
                category_label = f" | Category: {category}" if category else ""
                result += f"- {name} | Price: {price}{category_label}\n"
        return result.rstrip()

    except requests.Timeout:
        return "Product service took too long to respond. Please try again."
    except requests.RequestException:
        return "Product service is temporarily unavailable. Please try again later."
    except (ValueError, TypeError):
        return "Product service returned invalid product data."



def get_chat_product_cards(response_text):
    """Attach trusted catalogue IDs and variant choices to text-rendered product results."""
    if not isinstance(response_text, str) or not PRODUCT_SERVICE_URL:
        return [], []

    sections = response_text.split("__RELATED_PRODUCTS__", 1)
    def requested_names(section):
        names = []
        for line in section.splitlines():
            match = re.match(r"^\s*-\s*(.*?)\s*\|\s*Price:", line)
            if match:
                names.append(match.group(1).strip())
        return names

    main_names = requested_names(sections[0])
    related_names = requested_names(sections[1]) if len(sections) > 1 else []
    if not main_names and not related_names:
        return [], []

    try:
        catalogue_response = requests.get(
            PRODUCT_SERVICE_URL, timeout=PRODUCT_REQUEST_TIMEOUT
        )
        catalogue_response.raise_for_status()
        catalogue = catalogue_response.json()
        if not isinstance(catalogue, list):
            return [], []
    except (requests.RequestException, ValueError, TypeError):
        return [], []

    by_name = {
        str(item.get("name", "")).strip().casefold(): item
        for item in catalogue
        if isinstance(item, dict) and item.get("name")
    }

    def serialize(names):
        cards = []
        for name in names:
            product = by_name.get(name.casefold())
            if not product or product.get("id") is None:
                continue
            variants = []
            catalogue_variants = product.get("variants")
            if not isinstance(catalogue_variants, list):
                catalogue_variants = []
            for variant in catalogue_variants:
                if not isinstance(variant, dict):
                    continue
                if variant.get("variant_id") is None or not variant.get("color"):
                    continue
                variants.append({
                    "variant_id": variant["variant_id"],
                    "color": str(variant["color"]),
                    "stock": variant.get("stock"),
                })
            cards.append({
                "product_id": product["id"],
                "name": str(product.get("name", name)),
                "price": product.get("price"),
                "category": product.get("category"),
                "variants": variants,
            })
        return cards

    return serialize(main_names), serialize(related_names)


def _get_order_list_url():
    """Build the current Cart & Order list endpoint from its configured service URL."""
    from urllib.parse import urlsplit, urlunsplit

    if not ORDER_SERVICE_URL:
        return None

    parsed = urlsplit(ORDER_SERVICE_URL.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None

    # Older deployments may have configured a legacy /api/v1/orders/list URL.
    # The current Cart & Order API exposes the authenticated list at /api/orders/.
    return urlunsplit((parsed.scheme, parsed.netloc, "/api/orders/", "", ""))


def handle_order_request(user_id: int):
    """Fetch the authenticated user's recent orders from Cart & Order Service."""
    if user_id is None:
        return "Please login to access your orders."

    order_list_url = _get_order_list_url()
    if not order_list_url:
        return "Order service is not configured. Please check ORDER_SERVICE_URL."

    token = request.headers.get("Authorization")
    if not token:
        return "Please login to access your orders."

    try:
        response = requests.get(
            order_list_url,
            headers={"Authorization": token},
            timeout=PRODUCT_REQUEST_TIMEOUT,
        )
        if response.status_code == 401:
            return "Your session has expired. Please login again."
        if response.status_code == 403:
            return "You are not authorized to access these orders."
        if response.status_code != 200:
            return "Could not fetch orders. Please try again later."

        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("orders"), list):
            return "Order service returned an unexpected response."

        orders = payload["orders"]
        if not orders:
            return "You have no orders."

        lines = ["Your recent orders:"]
        for order in orders[:5]:
            if not isinstance(order, dict):
                continue
            order_id = order.get("order_id") or order.get("id")
            status = order.get("status", "unknown")
            if order_id is not None:
                lines.append(f"- Order #{order_id} | Status: {status}")

        return "\n".join(lines) if len(lines) > 1 else "You have no orders."
    except requests.Timeout:
        return "Order service took too long to respond. Please try again."
    except requests.RequestException:
        return "Order service is temporarily unavailable. Please try again later."
    except (ValueError, TypeError):
        return "Order service returned invalid order data."

def handle_recommendation_request(user_id: int):
    try:
        token = request.headers.get("Authorization")
        headers = {"Authorization": token} if token else {}
        response = requests.get(
            f"{RECO_SERVICE_URL}/{user_id}",
            headers=headers,
            timeout=PRODUCT_REQUEST_TIMEOUT,
        )
        if response.status_code != 200:
            return "Recommendation service unavailable."
        recommendations = response.json()
        if not recommendations:
            return "No recommendations available yet."
        result = "Recommended for you:\n"
        for recommendation in recommendations[:5]:
            result += f"- Product ID: {recommendation.get('product_id')}\n"
        return result
    except Exception:
        return "Could not fetch recommendations."
