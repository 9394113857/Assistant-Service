import os
import re

import requests

from app.services.tool_router import PRODUCT_REQUEST_TIMEOUT


PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL")


def _format_price(value):
    """Format a product price without adding Markdown styling."""
    if value is None or value == "":
        return "Not available"

    try:
        amount = float(re.sub(r"[^0-9.]", "", str(value).replace(",", "")))
        return f"₹{amount:,.0f}" if amount.is_integer() else f"₹{amount:,.2f}"
    except (TypeError, ValueError):
        return str(value)


def handle_product_detail_request(message: str) -> str:
    """Return one matched product with plain-text details and variant stock."""
    if not PRODUCT_SERVICE_URL:
        return "Product service is not configured. Please check PRODUCT_SERVICE_URL."

    try:
        response = requests.get(
            PRODUCT_SERVICE_URL,
            timeout=PRODUCT_REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()

        if isinstance(payload, dict):
            if isinstance(payload.get("products"), list):
                products = payload["products"]
            else:
                products = [payload]
        elif isinstance(payload, list):
            products = payload
        else:
            return "Product service returned an unexpected product response."

        normalized_message = (message or "").casefold()
        matches = []
        for product in products:
            if not isinstance(product, dict):
                continue
            name = str(product.get("name") or "").strip()
            if name and re.search(
                r"(?<![a-z0-9])" + re.escape(name.casefold()) + r"(?![a-z0-9])",
                normalized_message,
            ):
                matches.append(product)

        if not matches:
            return (
                "I couldn't find that exact product in the current catalogue. "
                "Please check the product name and try again."
            )

        product = max(matches, key=lambda item: len(str(item.get("name") or "")))
        name = str(product.get("name") or "Unknown product")
        lines = [
            name,
            f"Price: {_format_price(product.get('price'))}",
        ]

        category = str(product.get("category") or "").strip()
        if category:
            lines.append(f"Category: {category}")

        description = str(product.get("description") or "").strip()
        lines.append(
            f"Description: {description}"
            if description
            else "Description: Not provided in the product catalogue."
        )

        # Include only specification fields actually supplied by Product Service.
        # Never infer RAM, storage, processor, graphics, or display details.
        specification_fields = (
            ("processor", "Processor"),
            ("ram", "RAM"),
            ("ram_gb", "RAM"),
            ("memory", "Memory"),
            ("storage", "Storage"),
            ("storage_capacity", "Storage"),
            ("graphics", "Graphics"),
            ("gpu", "GPU"),
            ("display", "Display"),
            ("screen", "Screen"),
            ("battery", "Battery"),
            ("weight", "Weight"),
            ("warranty", "Warranty"),
        )
        seen_specifications = set()
        for field, label in specification_fields:
            value = product.get(field)
            if value is None or value == "" or label in seen_specifications:
                continue
            lines.append(f"{label}: {value}")
            seen_specifications.add(label)

        specifications = product.get("specifications")
        if isinstance(specifications, dict):
            for key, value in specifications.items():
                label = str(key).replace("_", " ").strip().title()
                if value is not None and value != "" and label not in seen_specifications:
                    lines.append(f"{label}: {value}")
                    seen_specifications.add(label)

        variants = product.get("variants")
        if isinstance(variants, list) and variants:
            lines.append("Available colors:")
            total_stock = 0
            stock_known = True
            seen_colors = set()

            for variant in variants:
                if not isinstance(variant, dict):
                    continue
                color = str(variant.get("color") or "").strip()
                if not color or color.casefold() in seen_colors:
                    continue
                seen_colors.add(color.casefold())

                stock = variant.get("stock")
                if isinstance(stock, int) and not isinstance(stock, bool):
                    total_stock += stock
                    stock_label = "Out of stock" if stock <= 0 else f"{stock} available"
                else:
                    stock_known = False
                    stock_label = "Stock quantity not provided"

                lines.append(f"{color}: {stock_label}")

            if not seen_colors:
                lines.append("No color variants are listed for this product.")
            elif stock_known:
                lines.append(f"Total available stock: {total_stock}")
        else:
            legacy_color = str(product.get("color") or "").strip()
            lines.append("Available colors:")
            if legacy_color:
                lines.append(legacy_color)
            else:
                lines.append("No color variants are listed for this product.")

        return "\n".join(lines)

    except requests.Timeout:
        return "Product service took too long to respond. Please try again."
    except requests.RequestException:
        return "Product service is temporarily unavailable. Please try again later."
    except (ValueError, TypeError):
        return "Product service returned invalid product data."
