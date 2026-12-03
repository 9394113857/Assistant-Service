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
        text = (message or "").lower()

        if re.search(r"\\b(discount|save|savings)\\b", text) and re.search(r"\\b(cart|basket)\\b", text):
            return self._calculate_discount(cart_url, headers, message)

        if re.search(r"\b(remove|delete|discard)\b", text):
            return self._remove_from_cart(cart_url, headers, message)
        if re.search(r"\b(increase|decrease|raise|lower|reduce|increment|decrement|set|change|update|make)\b", text):
            return self._update_quantity(cart_url, headers, message)
        if re.search(r"\b(add|put|place|include|move)\b", text):
            return self._add_to_cart(cart_url, headers, message)
        if re.search(r"\b(cart|basket)\b", text):
            return self._view_cart(cart_url, headers)
        return "Would you like to add an item, change a quantity, remove an item, or view your cart?"

    def _calculate_discount(self, cart_url, headers, message):
        """Calculate a temporary estimate from current cart data; never write to the cart."""
        try:
            items, error = self._get_cart_items(cart_url, headers)
            if error:
                return error
            if not items:
                return "Your cart is empty, so there is no discount to calculate."

            subtotal = 0.0
            for item in items:
                if not isinstance(item, dict):
                    continue
                subtotal += float(str(item.get("price", 0)).replace(",", "")) * int(item.get("quantity", 0))

            text = (message or "").casefold()
            percentage_match = re.search(r"\\b(\\d+(?:\\.\\d+)?)\\s*(%|percent)(?![a-z])", text)
            if percentage_match:
                percentage = min(100.0, max(0.0, float(percentage_match.group(1))))
                savings = min(subtotal, subtotal * percentage / 100.0)
                discount_label = f"{percentage:g}%"
            else:
                fixed_match = re.search(
                    r"(?:₹|rs\\.?|rupees?)\\s*([\\d,]+(?:\\.\\d+)?)|"
                    r"\\b([\\d,]+(?:\\.\\d+)?)\\s*(?:rupees?|rs\\.?)\\b|"
                    r"\\b([\\d,]+(?:\\.\\d+)?)\\s+off\\b",
                    text,
                )
                if not fixed_match:
                    return "Tell me a discount to estimate, for example: calculate 10% discount on my cart or ₹5,000 off my cart."
                amount_text = next(group for group in fixed_match.groups() if group)
                amount = max(0.0, float(amount_text.replace(",", "")))
                savings = min(subtotal, amount)
                discount_label = _format_price(amount)

            payable = max(0.0, subtotal - savings)
            return (
                "Temporary cart discount estimate (not applied):\\n"
                f"- Current cart subtotal: {_format_price(subtotal)}\\n"
                f"- Discount: {discount_label}\\n"
                f"- Estimated savings: {_format_price(savings)}\\n"
                f"- Estimated payable: {_format_price(payable)}\\n"
                "This is only a simulation. Your saved cart and checkout prices are unchanged."
            )
        except requests.Timeout:
            return "Cart service took too long to respond. Please try again."
        except (requests.RequestException, ValueError, TypeError):
            return "Could not calculate a discount estimate from your cart. Please try again."

    def _get_cart_items(self, cart_url, headers):
        response = requests.get(cart_url, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT)
        if response.status_code != 200:
            return None, "Could not retrieve your cart. Please try again."
        items = response.json()
        if not isinstance(items, list):
            return None, "Cart service returned an unexpected response."
        return items, None

    def _find_cart_item(self, items, message):
        normalized = (message or "").casefold()
        matches = [
            item for item in items
            if isinstance(item, dict) and item.get("name")
            and re.search(
                r"(?<![a-z0-9])" + re.escape(str(item["name"]).casefold()) + r"(?![a-z0-9])",
                normalized,
            )
        ]
        if not matches and len(items) == 1:
            matches = [items[0]]
        if not matches:
            return None, "Which cart item do you mean? Please include its product name."
        colors = [
            item for item in matches
            if item.get("color") and re.search(
                r"(?<![a-z0-9])" + re.escape(str(item["color"]).casefold()) + r"(?![a-z0-9])",
                normalized,
            )
        ]
        if len(colors) == 1:
            return colors[0], None
        if len(matches) == 1:
            return matches[0], None
        choices = ", ".join(f"{item.get('name')} ({item.get('color')})" for item in matches)
        return None, f"I found multiple matching cart items. Which one do you mean: {choices}?"

    def _update_quantity(self, cart_url, headers, message):
        try:
            items, error = self._get_cart_items(cart_url, headers)
            if error:
                return error
            if not items:
                return "Your cart is empty."
            item, error = self._find_cart_item(items, message)
            if error:
                return error

            text = (message or "").casefold()
            target_match = re.search(r"\b(?:to|at)\s+(\d+)\b", text)
            delta_match = re.search(r"\bby\s+(\d+)\b", text)
            current = int(item.get("quantity", 0))
            if target_match:
                quantity = int(target_match.group(1))
            elif re.search(r"\b(increase|increment|raise)\b", text):
                quantity = current + (int(delta_match.group(1)) if delta_match else 1)
            elif re.search(r"\b(decrease|decrement|reduce|lower)\b", text):
                quantity = current - (int(delta_match.group(1)) if delta_match else 1)
            else:
                number = re.search(r"\b(\d+)\b", text)
                if not number:
                    return "What quantity should I set? For example: set Gaming Laptop Pro quantity to 3."
                quantity = int(number.group(1))

            item_id = item.get("cart_item_id")
            if not isinstance(item_id, int):
                return "This cart item is missing its identifier. Please refresh your cart and try again."
            if quantity <= 0:
                response = requests.delete(
                    f"{cart_url}{item_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                )
                if response.status_code == 200:
                    return f"Removed {item.get('name')} ({item.get('color')}) because its quantity reached zero."
            else:
                response = requests.patch(
                    f"{cart_url}{item_id}", json={"quantity": quantity},
                    headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                )
                if response.status_code == 200:
                    updated = response.json().get("item", {})
                    return (
                        f"Updated {item.get('name')} ({item.get('color')}) quantity "
                        f"to {updated.get('quantity', quantity)}. Your website cart will show the same saved quantity."
                    )
            if response.status_code == 409:
                try:
                    detail = response.json()
                    return (
                        f"That quantity is above available stock. Available stock: "
                        f"{detail.get('available_stock', 'unknown')}; already in cart: "
                        f"{detail.get('already_in_cart', current)}."
                    )
                except ValueError:
                    return "The cart could not be updated because of a stock or checkout restriction."
            if response.status_code == 401:
                return "Your session has expired. Please log in again."
            if response.status_code == 404:
                return "That cart item was not found. Please refresh your cart."
            return "Could not update your cart quantity. Please try again."
        except requests.Timeout:
            return "Cart service took too long to respond. Please try again."
        except (requests.RequestException, ValueError, TypeError):
            return "Cart service is temporarily unavailable. Please try again later."

    def _remove_from_cart(self, cart_url, headers, message):
        try:
            items, error = self._get_cart_items(cart_url, headers)
            if error:
                return error
            if not items:
                return "Your cart is already empty."
            item, error = self._find_cart_item(items, message)
            if error:
                return error
            item_id = item.get("cart_item_id")
            if not isinstance(item_id, int):
                return "This cart item is missing its identifier. Please refresh your cart and try again."
            response = requests.delete(
                f"{cart_url}{item_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
            )
            if response.status_code == 200:
                return f"Removed {item.get('name')} ({item.get('color')}) from your cart. Your website cart will show the same saved change."
            if response.status_code == 401:
                return "Your session has expired. Please log in again."
            if response.status_code == 409:
                return "Your cart cannot be changed while checkout is processing."
            if response.status_code == 404:
                return "That cart item was not found. Please refresh your cart."
            return "Could not remove that item. Please try again."
        except requests.Timeout:
            return "Cart service took too long to respond. Please try again."
        except (requests.RequestException, ValueError, TypeError):
            return "Cart service is temporarily unavailable. Please try again later."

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
            return "\n".join(lines)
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

            quantity_match = re.search(
                r"\bquantity\s*(?:of\s*)?(\d+)\b|\b(\d+)\s*(?:units?|items?)\b",
                normalized,
            )
            quantity = int(next(group for group in quantity_match.groups() if group)) if quantity_match else 1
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
