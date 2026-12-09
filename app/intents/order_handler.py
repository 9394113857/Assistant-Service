import re
from urllib.parse import urlsplit, urlunsplit

import requests
from flask import request

from app.intents.base_handler import BaseIntentHandler
from app.services.tool_router import ORDER_SERVICE_URL, PRODUCT_REQUEST_TIMEOUT


def _order_endpoint(path):
    if not ORDER_SERVICE_URL:
        return None
    parsed = urlsplit(ORDER_SERVICE_URL.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


class OrderHandler(BaseIntentHandler):
    def handle(self, user_id: int, message: str) -> str:
        if user_id is None:
            return "Please log in to access your orders."
        token = request.headers.get("Authorization")
        if not token:
            return "Your login session could not be verified. Please log in again."

        base = _order_endpoint("/api/orders/")
        if not base:
            return "Order service is not configured. Please check ORDER_SERVICE_URL."
        headers = {"Authorization": token}
        text = (message or "").lower()

        try:
            cancellation_request = (
                r"\b(cancel|cancellation)\b|"
                r"\b(?:i\s+)?(?:do not|don\x27t|dont|no longer)\s+(?:want|need)\s+"
                r"(?:this|that|the|my)\s+(?:order|purchase)\b"
            )
            if re.search(cancellation_request, text):
                return self._cancel(base, headers, message)
            detail_match = re.search(r"\border\s*#?\s*(\d+)\b", text)
            if re.search(r"\b(details?|items?)\b", text):
                if detail_match:
                    return self._details(base, headers, detail_match.group(1))
                if re.search(r"\b(latest|last|recent)\b", text):
                    return self._latest_details(base, headers)
            return self._list(base, headers)
        except requests.Timeout:
            return "Order service took too long to respond. Please try again."
        except requests.RequestException:
            return "Order service is temporarily unavailable. Please try again later."
        except (ValueError, TypeError):
            return "Order service returned invalid data."

    def _list(self, base, headers):
        response = requests.get(base, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT)
        if response.status_code == 401:
            return "Your session has expired. Please log in again."
        if response.status_code != 200:
            return "Could not fetch your orders. Please try again later."
        payload = response.json()
        orders = payload.get("orders") if isinstance(payload, dict) else None
        if not isinstance(orders, list):
            return "Order service returned an unexpected response."
        if not orders:
            return "You have no orders."
        lines = ["Your recent orders:"]
        for item in orders[:10]:
            if isinstance(item, dict):
                lines.append(
                    f"- Order #{item.get('order_id')} | Status: {item.get('status')} "
                    f"| Total: ₹{float(item.get('total_price') or 0):,.2f}"
                )
        return "\n".join(lines)

    def _latest_details(self, base, headers):
        response = requests.get(base, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT)
        if response.status_code != 200:
            return "Could not retrieve your recent orders. Please try again."
        payload = response.json()
        orders = payload.get("orders") if isinstance(payload, dict) else None
        if not isinstance(orders, list) or not orders:
            return "You have no orders to display."
        latest = orders[0]
        if not latest.get("order_id"):
            return "Order service returned an invalid order record."
        return self._details(base, headers, str(latest["order_id"]))

    def _details(self, base, headers, order_id):
        response = requests.get(
            f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
        )
        if response.status_code in {401, 403, 404}:
            return "That order could not be found for your account."
        if response.status_code != 200:
            return "Could not retrieve order details. Please try again."
        order = response.json()
        lines = [
            f"Order #{order.get('order_id')} | Status: {order.get('status')}",
            f"Total: ₹{float(order.get('total_price') or 0):,.2f}",
            "Items:",
        ]
        for item in order.get("items", []):
            lines.append(
                f"- Product ID {item.get('product_id')} | Variant ID {item.get('variant_id')} "
                f"| Quantity {item.get('quantity')} | Price ₹{float(item.get('price') or 0):,.2f}"
            )
        return "\n".join(lines)

    def _cancel(self, base, headers, message):
        text = (message or "").strip()
        lower = text.lower()

        # Process questions are informational and must never trigger a mutation.
        if re.search(
            r"\b(how\s+(?:do|can)\s+i|what\s+is\s+the\s+process|"
            r"steps?\s+to|process\s+for)\b",
            lower,
        ):
            return (
                "To cancel an order, ask me to cancel a specific order. "
                "I will show the order and ask you to confirm before submitting cancellation."
            )

        confirmation = re.search(
            r"\bconfirm\s+(?:the\s+)?(?:cancel|cancellation)\s+"
            r"(?:of\s+)?order\s*#?\s*(\d+)\b",
            text,
            re.I,
        )
        explicit = re.search(r"\border\s*#?\s*(\d+)\b", text, re.I)

        if not confirmation:
            if explicit:
                order_id = explicit.group(1)
                selected_response = requests.get(
                    f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                )
                if selected_response.status_code in {401, 403, 404}:
                    return "That order could not be found for your account."
                if selected_response.status_code != 200:
                    return "Could not verify that order. Please try again."
                selected = selected_response.json()
            else:
                response = requests.get(base, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT)
                if response.status_code == 401:
                    return "Your session has expired. Please log in again."
                if response.status_code != 200:
                    return "Could not retrieve your orders to identify the cancellation request."
                payload = response.json()
                orders = payload.get("orders") if isinstance(payload, dict) else None
                if not isinstance(orders, list):
                    return "Order service returned an unexpected response."
                eligible = [
                    item for item in orders
                    if isinstance(item, dict) and str(item.get("status", "")).lower() == "placed"
                    and item.get("order_id") is not None
                ]
                if not eligible:
                    return "I couldn't find an eligible placed order to cancel in your recent orders."
                lines = [
                    "Choose the placed order you want to cancel:",
                    "[CANCEL_ORDER_OPTIONS]",
                ]
                for item in eligible[:10]:
                    order_number = item.get("order_id")
                    total = float(item.get("total_price") or 0)
                    item_names = [
                        str(order_item.get("product_name") or order_item.get("name") or "Item")
                        for order_item in (item.get("items") or [])
                        if isinstance(order_item, dict)
                    ]
                    summary = ", ".join(item_names[:3])
                    suffix = f" | Items: {summary}" if summary else ""
                    lines.append(
                        f"Order #{order_number} | Total: ₹{total:,.2f}{suffix}"
                    )
                lines.append("[/CANCEL_ORDER_OPTIONS]")
                return "\n".join(lines)

            order_id = selected.get("order_id", order_id if explicit else None)
            if not order_id:
                return "Order service returned an invalid order record."
            if str(selected.get("status", "")).lower() != "placed":
                return f"Order #{order_id} cannot be cancelled because its status is {selected.get('status')}."
            total = float(selected.get("total_price") or 0)
            items = selected.get("items") if isinstance(selected.get("items"), list) else []
            item_lines = [
                f"- {item.get('product_name') or item.get('name') or 'Item'} × {item.get('quantity', 1)}"
                for item in items if isinstance(item, dict)
            ]
            details = "\n".join(item_lines)
            return (
                f"[CANCEL_ORDER_CONFIRM:{order_id}]"
                f"Please review Order #{order_id} before cancelling.\n"
                f"Total: ₹{total:,.2f}\n"
                f"{details + chr(10) if details else ''}"
                "Choose Confirm Cancellation only if you want to proceed. "
                "No cancellation has been submitted yet."
            )

        order_id = confirmation.group(1)
        # Fetch by ID instead of searching only the current page of the order list.
        # The authenticated detail endpoint enforces that this order belongs to the user.
        selected_response = requests.get(
            f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
        )
        if selected_response.status_code in {401, 403, 404}:
            return "That order could not be found for your account."
        if selected_response.status_code != 200:
            return "Could not verify that order before cancellation. Please try again."
        selected = selected_response.json()
        if str(selected.get("order_id")) != str(order_id):
            return "Order service returned a mismatched order record."
        if selected.get("status") != "placed":
            return f"Order #{order_id} cannot be cancelled because its status is {selected.get('status')}."

        cancel_response = requests.patch(
            f"{base}{order_id}/cancel",
            headers=headers,
            timeout=PRODUCT_REQUEST_TIMEOUT,
        )
        if cancel_response.status_code == 401:
            return "Your session has expired. Please log in again."
        if cancel_response.status_code == 404:
            return "That order could not be found for your account."
        if cancel_response.status_code != 200:
            return "The order could not be cancelled. Please check its status or contact support."
        result = cancel_response.json()
        if result.get("stock_restored") is True:
            return (
                f"Order #{order_id} has been cancelled successfully. "
                "The Product Service confirmed that the ordered variant stock was restored."
            )
        return (
            f"Order #{order_id} is marked cancelled, but stock restoration was not confirmed. "
            "Please contact support before assuming inventory is correct."
        )
