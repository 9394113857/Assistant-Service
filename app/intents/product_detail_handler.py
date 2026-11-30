import os
import re

import requests

from app.services.tool_router import PRODUCT_REQUEST_TIMEOUT


PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL")


def handle_product_detail_request(message: str) -> str:
    """Return one matched product with its variant colors and per-color stock."""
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
            # Support either a single-product response or a wrapped catalogue.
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
            f"**{name}**",
            f"- Price: ₹{float(product['price']):,.2f}".replace(".00", "")
            if product.get("price") is not None
            else "- Price: Not available",
        ]

        category = product.get("category")
        if category:
            lines.append(f"- Category: {category}")

        description = str(product.get("description") or "").strip()
        if description:
            lines.append(f"- Description: {description}")

        variants = product.get("variants")
        if isinstance(variants, list) and variants:
            lines.append("- Available color variants:")
            total_stock = 0
            stock_known = True
            seen_variants = set()
            for variant in variants:
                if not isinstance(variant, dict):
                    continue
                color = str(variant.get("color") or "").strip()
                if not color:
                    continue
                stock = variant.get("stock")
                variant_id = variant.get("variant_id", variant.get("id"))
                identity = (str(variant_id), color.casefold())
                if identity in seen_variants:
                    continue
                seen_variants.add(identity)

                if isinstance(stock, int):
                    total_stock += stock
                    stock_label = "Out of stock" if stock <= 0 else f"{stock} available"
                else:
                    stock_known = False
                    stock_label = "Stock quantity not provided"
                lines.append(f"  - {color}: {stock_label}")

            if not seen_variants:
                lines.append("  - Color variants are not listed for this product.")
            elif stock_known:
                lines.append(f"- Total available stock across variants: {total_stock}")
        else:
            # Legacy product.color is retained for older catalogue records.
            legacy_color = str(product.get("color") or "").strip()
            if legacy_color:
                lines.append(f"- Color: {legacy_color}")
            else:
                lines.append("- Available colors: No color variants are listed.")

        return "\n".join(lines)

    except requests.Timeout:
        return "Product service took too long to respond. Please try again."
    except requests.RequestException:
        return "Product service is temporarily unavailable. Please try again later."
    except (ValueError, TypeError):
        return "Product service returned invalid product data."
