import hashlib
import json
import re
import uuid
from urllib.parse import urlsplit, urlunsplit

import requests
from flask import request

from app.intents.base_handler import BaseIntentHandler
from app.services.tool_router import CART_SERVICE_URL, ORDER_SERVICE_URL, PRODUCT_REQUEST_TIMEOUT


def _endpoint(configured_url, path):
    if not configured_url:
        return None
    parsed = urlsplit(configured_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def _cart_fingerprint(items):
    canonical = json.dumps(items, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class CheckoutHandler(BaseIntentHandler):
    """Two-step checkout: preview first, create an order only on explicit confirmation."""

    def handle(self, user_id: int, message: str) -> str:
        if user_id is None:
            return "Please log in to proceed with checkout."

        token = request.headers.get("Authorization")
        if not token:
            return "Your login session could not be verified. Please log in again."

        cart_url = _endpoint(CART_SERVICE_URL or ORDER_SERVICE_URL, "/api/cart/")
        checkout_url = _endpoint(ORDER_SERVICE_URL, "/api/checkout/")
        if not cart_url or not checkout_url:
            return "Order service is not configured. Please check ORDER_SERVICE_URL."

        headers = {"Authorization": token}
        try:
            cart_response = requests.get(
                cart_url, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
            )
            if cart_response.status_code == 401:
                return "Your session has expired. Please log in again."
            if cart_response.status_code != 200:
                return "Could not retrieve your cart for checkout. Please try again."
            items = cart_response.json()
            if not isinstance(items, list):
                return "Cart service returned an unexpected response."
            is_confirmation = bool(re.search(
                r"\b(confirm|place)\s+(?:my\s+)?(?:checkout|order)\b|\bconfirm checkout\b",
                (message or "").lower()
            ))
            if not items and not is_confirmation:
                return "Your cart is empty. Add products before checkout."

            total = 0.0
            lines = ["Please review your checkout summary:"]
            for item in items:
                if not isinstance(item, dict):
                    continue
                try:
                    quantity = int(item.get("quantity", 0))
                    price = float(str(item.get("price", 0)).replace(",", ""))
                    if quantity <= 0 or price < 0:
                        raise ValueError
                except (TypeError, ValueError):
                    return "Your cart contains invalid item details. Please review your cart."
                subtotal = quantity * price
                total += subtotal
                name = item.get("name") or "Product"
                color = item.get("color")
                variant = f" ({color})" if color else ""
                lines.append(f"- {name}{variant} × {quantity}: ₹{subtotal:,.2f}")

            lines.append(f"Total: ₹{total:,.2f}")
            if not re.search(r"\b(confirm|place)\s+(?:my\s+)?(?:checkout|order)\b|\bconfirm checkout\b", (message or "").lower()):
                checkout_request_id = str(uuid.uuid4())
                cart_hash = _cart_fingerprint(items)
                lines.append(f"Checkout reference: {checkout_request_id}")
                lines.append(f"Cart verification: {cart_hash}")
                lines.append(
                    "To place this order, reply exactly in this format: "
                    f"CONFIRM CHECKOUT checkout_id: {checkout_request_id} cart_hash: {cart_hash} "
                    "contact: 9876543210 address: Your full delivery address. "
                    "Keep the same checkout_id if you need to retry this confirmation. "
                    "No order will be created until you explicitly confirm."
                )
                return "\n".join(lines)

            checkout_id_match = re.search(
                r"\bcheckout_id\s*:\s*([0-9a-f-]{36})\b", message or "", re.I
            )
            contact_match = re.search(r"\bcontact\s*:\s*(\+?[\d\s()-]{7,20})", message or "", re.I)
            address_match = re.search(r"\baddress\s*:\s*(.+)$", message or "", re.I | re.S)
            cart_hash_match = re.search(r"\bcart_hash\s*:\s*([0-9a-f]{64})\b", message or "", re.I)
            checkout_request_id = checkout_id_match.group(1) if checkout_id_match else ""
            cart_hash = cart_hash_match.group(1).lower() if cart_hash_match else ""
            contact = re.sub(r"\s+", "", contact_match.group(1)) if contact_match else ""
            address = address_match.group(1).strip() if address_match else ""
            if (
                not checkout_request_id
                or not cart_hash
                or not contact
                or not re.fullmatch(r"\+?\d{7,15}", contact)
                or not address
            ):
                return (
                    "I still need the checkout reference and valid delivery details. "
                    "Please use the exact checkout_id from your checkout summary: "
                    "CONFIRM CHECKOUT checkout_id: YOUR_CHECKOUT_ID cart_hash: YOUR_CART_HASH "
                    "contact: 9876543210 address: Your full delivery address."
                )

            # A non-empty cart must still match the exact preview the customer confirmed.
            # An empty cart is allowed only to let the backend replay the same idempotent
            # checkout after a successful order already cleared it.
            if items and _cart_fingerprint(items) != cart_hash:
                return (
                    "Your cart changed after the checkout preview. No order was placed. "
                    "Please request checkout again, review the updated items and total, then confirm the new reference."
                )

            response = requests.post(
                checkout_url,
                json={"contact": contact, "address": address, "checkout_request_id": checkout_request_id},
                headers=headers,
                timeout=PRODUCT_REQUEST_TIMEOUT,
            )
            if response.status_code == 401:
                return "Your session has expired. Please log in again."
            if response.status_code == 400:
                try:
                    reason = response.json().get("error", "Checkout could not be completed.")
                except (ValueError, AttributeError):
                    reason = "Checkout could not be completed."
                return f"Checkout was not completed: {reason}"
            if response.status_code == 503:
                try:
                    pending = response.json()
                except (ValueError, AttributeError):
                    pending = {}
                if pending.get("status") == "processing":
                    return (
                        f"Checkout for order #{pending.get('order_id')} is still processing. "
                        "No final order confirmation is available yet. Retry the same CONFIRM CHECKOUT "
                        "message with the same checkout_id, contact and address; the backend uses a stable operation key "
                        "to avoid deducting stock twice."
                    )
                return "Checkout is still being verified. Please retry the same confirmation shortly."
            if response.status_code not in (200, 201):
                return "Checkout service could not place your order. Please try again later."

            result = response.json()
            order_id = result.get("order_id")
            return (
                f"Your order #{order_id} has been placed successfully. "
                "Stock is deducted for the confirmed items."
            )
        except requests.Timeout:
            checkout_id = re.search(r"\bcheckout_id\s*:\s*([0-9a-f-]{36})\b", message or "", re.I)
            if checkout_id:
                return (
                    "The checkout result is unverified because the request timed out. "
                    "Please check your order history before doing anything else. If no matching order appears, "
                    f"retry the exact same CONFIRM CHECKOUT message with checkout_id: {checkout_id.group(1)}, " 
                    "and the same contact and address. "
                    "Do not generate a new checkout reference."
                )
            return "Cart or checkout service took too long to respond. No order confirmation was received."
        except requests.RequestException:
            return "A commerce service is temporarily unavailable. No confirmation of an order was received."
        except (ValueError, TypeError):
            return "A commerce service returned invalid data. Please check your cart and order history."
