import re
from urllib.parse import urlsplit, urlunsplit

import requests
from flask import request

from app.intents.base_handler import BaseIntentHandler
from app.services.tool_router import (
    CART_SERVICE_URL,
    ORDER_SERVICE_URL,
    PRODUCT_SERVICE_URL,
    PRODUCT_REQUEST_TIMEOUT,
)


def _service_endpoint(configured_url, path):
    """Build a current API endpoint from a configured service URL."""
    if not configured_url:
        return None
    parsed = urlsplit(configured_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def _cart_endpoint():
    return _service_endpoint(CART_SERVICE_URL or ORDER_SERVICE_URL, "/api/cart/")


def _format_price(value):
    try:
        return f"₹{float(str(value).replace(',', '')):,.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(value)


class CartHandler(BaseIntentHandler):
    """Handle authenticated cart reads and writes through Cart/Order Service."""

    def handle(self, user_id: int, message: str) -> str:
        if user_id is None:
            return "Please log in to access your cart."

        token = request.headers.get("Authorization")
        if not token:
            return "Your login session could not be verified. Please log in again."

        cart_url = _cart_endpoint()
        if not cart_url:
            return "Cart service is not configured. Please check CART_SERVICE_URL."

        headers = {"Authorization": token}

        if re.search(r"\\b(view|show|display|check|see)\\b", (message or "").lower()) and re.search(
            r"\\b(cart|basket)\\b", (message or "").lower()
        ):
            return self._view_cart(cart_url, headers)

        return self._add_to_cart(cart_url, headers, message)

    def _view_cart(self, cart_url, headers):
        try:
            response = requests.get(
                cart_url, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
            )
            if response.status_code == 401:
                return "Your session has expired. Please log in again."
            if response.status_code == 403:
                return "You are not authorized to view this cart."
            if response.status_code != 200:
                return "Could not retrieve your cart. Please try again later."

            items = response.json()
            if not isinstance(items, list):
                return "Cart service returned an unexpected response."
            if not items:
                return "Your cart is empty."

            lines = ["Here are the items in your cart:"]
            total = 0.0
            for item in items:
                if not isinstance(item, dict):
                    continue
                name = item.get("name") or "Product"
                color = item.get("color")
                quantity = item.get("quantity", 0)
                price = item.get("price", 0)
                try:
                    subtotal = float(str(price).replace(",", "")) * int(quantity)
                    total += subtotal
                    subtotal_label = _format_price(subtotal)
                except (TypeError, ValueError):
                    subtotal_label = "Unavailable"
                variant_label = f" ({color})" if color else ""
                lines.append(
                    f"- {name}{variant_label} × {quantity} | "
                    f"{_format_price(price)} each | Subtotal: {subtotal_label}"
                )
            lines.append(f"Cart total: {_format_price(total)}")
            return "\\n".join(lines)
        except requests.Timeout:
            return "Cart service took too long to respond. Please try again."
        except requests.RequestException:
            return "Cart service is temporarily unavailable. Please try again later."
        except (ValueError, TypeError):
            return "Cart service returned invalid cart data."

    def _add_to_cart(self, cart_url, headers, message):
        if not PRODUCT_SERVICE_URL:
            return "Product service is not configured. Please check PRODUCT_SERVICE_URL."

        try:
            catalogue_response = requests.get(
                PRODUCT_SERVICE_URL, timeout=PRODUCT_REQUEST_TIMEOUT
            )
            catalogue_response.raise_for_status()
            products = catalogue_response.json()
            if not isinstance(products, list):
                return "Product service returned an unexpected catalogue response."

            normalized = (message or "").casefold()
            matches = [
                product for product in products
                if isinstance(product, dict)
                and product.get("name")
                and re.search(
                    r"(?<![a-z0-9])" + re.escape(str(product["name"]).casefold()) + r"(?![a-z0-9])",
                    normalized,
                )
            ]
            if not matches:
                return (
                    "Which product would you like to add? Please provide its exact "
                    "name from the product catalogue."
                )

            product = max(matches, key=lambda item: len(str(item.get("name", ""))))
            variants = product.get("variants")
            if not isinstance(variants, list) or not variants:
                return (
                    f"{product.get('name')} does not have a selectable color variant "
                    "in the current catalogue. Please choose another product for now."
                )

            color_matches = [
                variant for variant in variants
                if isinstance(variant, dict)
                and variant.get("color")
                and re.search(
                    r"(?<![a-z0-9])" + re.escape(str(variant["color"]).casefold()) + r"(?![a-z0-9])",
                    normalized,
                )
            ]
            if len(color_matches) == 1:
                variant = color_matches[0]
            elif len(variants) == 1:
                variant = variants[0]
            else:
                colors = ", ".join(
                    str(v.get("color")) for v in variants
                    if isinstance(v, dict) and v.get("color")
                )
                return (
                    f"Which color of {product.get('name')} would you like? "
                    f"Available colors: {colors}."
                )

            try:
                quantity_match = re.search(r"\\bquantity\\s*(?:of\\s*)?(\\d+)\\b|\\b(\\d+)\\s*(?:units?|items?)\\b", normalized)
                quantity = int(next(group for group in quantity_match.groups() if group)) if quantity_match else 1
            except (AttributeError, StopIteration, ValueError):
                quantity = 1

            if quantity < 1:
                return "Please specify a quantity greater than zero."

            stock = variant.get("stock")
            if isinstance(stock, int):
                if stock <= 0:
                    return f"{product.get('name')} in {variant.get('color')} is out of stock."
                if quantity > stock:
                    return (
                        f"Only {stock} unit(s) of {product.get('name')} in "
                        f"{variant.get('color')} are available."
                    )

            payload = {
                "product_id": product.get("id"),
                "variant_id": variant.get("variant_id"),
                "name": product.get("name"),
                "color": variant.get("color"),
                "price": product.get("price"),
                "quantity": quantity,
            }
            if any(payload.get(key) is None for key in ("product_id", "variant_id", "price")):
                return "The selected product is missing required catalogue details. Please contact support."

            response = requests.post(
                cart_url,
                json=payload,
                headers=headers,
                timeout=PRODUCT_REQUEST_TIMEOUT,
            )
            if response.status_code == 401:
                return "Your session has expired. Please log in again."
            if response.status_code == 403:
                return "You are not authorized to add items to this cart."
            if response.status_code not in {200, 201}:
                return "Could not add this product to your cart. Please try again later."

            return (
                f"Added {quantity} × {product.get('name')} "
                f"({variant.get('color')}) to your cart. "
                "Stock will be checked and deducted only during checkout."
            )
        except requests.Timeout:
            return "A service took too long to respond. Please try again."
        except requests.RequestException:
            return "A commerce service is temporarily unavailable. Please try again later."
        except (ValueError, TypeError):
            return "A commerce service returned invalid product data."
