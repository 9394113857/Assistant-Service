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
            search_match = re.search(
                r"\bsearch\s+(?:my\s+)?(?:(placed|cancelled|canceled|processing|shipped|delivered|failed)\s+)?orders?\s+for\s+(.+?)(?:\s+page\s+\d+)?$",
                text,
            )
            if search_match:
                search_status = search_match.group(1)
                if search_status == "canceled":
                    search_status = "cancelled"
                page_match = re.search(r"\bpage\s+(\d+)\b", text)
                return self._list(
                    base, headers,
                    page=max(1, int(page_match.group(1))) if page_match else 1,
                    status=search_status,
                    search=search_match.group(2).strip(),
                )
            status_filter_match = re.search(
                r"\b(placed|cancelled|canceled|processing|shipped|delivered|failed)\s+orders?\b",
                text,
            )
            if status_filter_match and not re.search(r"\border\s*#?\s*\d+\b", text):
                status_filter = status_filter_match.group(1)
                if status_filter == "canceled":
                    status_filter = "cancelled"
                page_filter = re.search(r"\bpage\s+(\d+)\b", text)
                return self._list(
                    base, headers,
                    page=max(1, int(page_filter.group(1))) if page_filter else 1,
                    status=status_filter,
                )
            if re.search(r"\b(payment|paid|refund)\b", text) and re.search(
                r"\b(status|state|paid|payment|refund)\b", text
            ):
                return self._payment_status(base, headers, detail_match.group(1) if detail_match else None)
            has_order_context = bool(
                detail_match or re.search(r"\b(order|latest|last|recent)\b", text)
            )
            tracking_request = bool(re.search(
                r"\b(track|tracking|shipping|shipment|parcel|package|delivery)\b", text
            ))
            # Delivery/shipment questions need shipment fields, not just the order lifecycle state.
            if tracking_request:
                return self._tracking_status(
                    base, headers, detail_match.group(1) if detail_match else None
                )
            has_explicit_status = bool(re.search(
                r"\b(cancelled|canceled|placed|processing|shipped|delivered|order status|status of order)\b",
                text,
            )) and has_order_context
            has_generic_order_status = bool(
                re.search(r"\b(status|state)\b", text) and has_order_context
            )
            if has_explicit_status or has_generic_order_status:
                return self._order_status(
                    base, headers, detail_match.group(1) if detail_match else None,
                    cancellation_check=("cancelled" in text or "canceled" in text),
                )
            if re.search(r"\b(details?|items?)\b", text):
                if detail_match:
                    return self._details(base, headers, detail_match.group(1))
                if re.search(r"\b(latest|last|recent)\b", text):
                    return self._latest_details(base, headers)
            status_match = re.search(
                r"\b(placed|cancelled|canceled|processing|shipped|delivered|failed)\s+orders?\b",
                text,
            )
            page_match = re.search(r"\bpage\s+(\d+)\b", text)
            requested_status = status_match.group(1) if status_match else None
            if requested_status == "canceled":
                requested_status = "cancelled"
            requested_page = max(1, int(page_match.group(1))) if page_match else 1
            return self._list(base, headers, page=requested_page, status=requested_status)
        except requests.Timeout:
            return "Order service took too long to respond. Please try again."
        except requests.RequestException:
            return "Order service is temporarily unavailable. Please try again later."
        except (ValueError, TypeError):
            return "Order service returned invalid data."

    def _list(self, base, headers, page=1, status=None, search=None):
        params = {"page": max(1, int(page)), "size": 5}
        if status:
            params["status"] = status
        if search:
            params["search"] = search
        response = requests.get(
            base, headers=headers, params=params, timeout=PRODUCT_REQUEST_TIMEOUT
        )
        if response.status_code == 401:
            return "Your session has expired. Please log in again."
        if response.status_code != 200:
            return "Could not fetch your orders. Please try again later."
        payload = response.json()
        orders = payload.get("orders") if isinstance(payload, dict) else None
        if not isinstance(orders, list):
            return "Order service returned an unexpected response."
        pagination = payload.get("pagination") if isinstance(payload, dict) else {}
        pagination = pagination if isinstance(pagination, dict) else {}
        current_page = int(pagination.get("page") or page)
        total_pages = max(1, int(pagination.get("total_pages") or 1))
        heading = f"Your {status or 'recent'} orders:" if status else "Your recent orders:"
        if not orders:
            return heading + "\nNo orders found in this category.\n[ORDER_PAGINATION:%s:%s]" % (current_page, total_pages)
        lines = [heading, "[ORDER_CARDS]"]
        for item in orders:
            if not isinstance(item, dict):
                continue
            order_id = item.get("order_id") or item.get("id")
            if order_id is None:
                continue
            detail_response = requests.get(
                f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
            )
            if detail_response.status_code == 200:
                detail = detail_response.json()
                if isinstance(detail, dict) and str(detail.get("order_id") or detail.get("id")) == str(order_id):
                    item = {**item, **detail}
            total = float(item.get("total_price") or 0)
            order_status = str(item.get("status") or "unknown")
            created = item.get("created_at") or item.get("order_date")
            item_summaries = []
            for order_item in item.get("items") or []:
                if not isinstance(order_item, dict):
                    continue
                name = order_item.get("product_name") or order_item.get("name") or (
                    f"Product ID {order_item.get('product_id')}" if order_item.get("product_id") else "Item"
                )
                quantity = order_item.get("quantity") or 1
                color = order_item.get("color") or order_item.get("variant_color")
                summary = f"{name} × {quantity}"
                if color:
                    summary += f" ({color})"
                item_summaries.append(summary)
            line = f"Order #{order_id} | Status: {order_status} | Total: ₹{total:,.2f}"
            if created:
                line += f" | Date: {created}"
            if item_summaries:
                line += " | Items: " + ", ".join(item_summaries[:3])
            lines.append(line)
        if len(lines) == 2:
            return heading + "\nOrder Service returned records without usable order numbers. Please retry or contact support."
        lines.append("[/ORDER_CARDS]")
        lines.append(f"[ORDER_PAGINATION:{current_page}:{total_pages}]")
        return "\n".join(lines)

    def _fetch_selected_order(self, base, headers, order_id=None):
        """Resolve an explicit ID or latest order, then fetch authoritative details."""
        if order_id is None:
            response = requests.get(base, headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT)
            if response.status_code == 401:
                return None, "Your session has expired. Please log in again."
            if response.status_code != 200:
                return None, "Could not retrieve your recent orders. Please try again."
            payload = response.json()
            orders = payload.get("orders") if isinstance(payload, dict) else None
            if not isinstance(orders, list) or not orders:
                return None, "You have no orders to check."
            order_id = orders[0].get("order_id") if isinstance(orders[0], dict) else None
            if order_id is None:
                return None, "Order service returned an invalid order record."
        response = requests.get(f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT)
        if response.status_code in {401, 403, 404}:
            return None, "That order could not be found for your account."
        if response.status_code != 200:
            return None, "Could not retrieve that order. Please try again."
        order = response.json()
        if not isinstance(order, dict) or str(order.get("order_id") or order.get("id")) != str(order_id):
            return None, "Order service returned an invalid order record."
        return order, None

    def _order_status(self, base, headers, order_id=None, cancellation_check=False):
        order, error = self._fetch_selected_order(base, headers, order_id)
        if error:
            return error
        status = str(order.get("status") or "unknown").replace("_", " ").lower()
        if cancellation_check:
            if status in {"cancelled", "canceled"}:
                return f"Yes! Order #{order.get('order_id')} is cancelled."
            return f"No. Order #{order.get('order_id')} is currently {status}; it has not been cancelled."
        return f"Order #{order.get('order_id')} is currently {status}."

    def _payment_status(self, base, headers, order_id=None):
        order, error = self._fetch_selected_order(base, headers, order_id)
        if error:
            return error
        payment = order.get("payment")
        status = order.get("payment_status") or order.get("payment_state") or (
            payment.get("status") if isinstance(payment, dict) else None
        )
        if status:
            return f"Payment status for Order #{order.get('order_id')}: {str(status).replace('_', ' ')}."
        return f"I found Order #{order.get('order_id')}, but the Order Service did not provide a payment status. I won't guess whether the payment succeeded."

    def _tracking_status(self, base, headers, order_id=None):
        order, error = self._fetch_selected_order(base, headers, order_id)
        if error:
            return error
        tracking = order.get("tracking")
        tracking = tracking if isinstance(tracking, dict) else {}
        status = order.get("shipment_status") or order.get("tracking_status") or order.get("delivery_status") or tracking.get("status")
        tracking_id = order.get("tracking_number") or order.get("tracking_id") or order.get("awb_number") or tracking.get("tracking_number") or tracking.get("tracking_id")
        courier = order.get("courier_name") or order.get("courier") or order.get("shipping_provider") or tracking.get("courier")
        delivery = order.get("expected_delivery_date") or order.get("estimated_delivery") or order.get("delivery_date") or tracking.get("expected_delivery_date")
        lines = [f"Order #{order.get('order_id')} | Order status: {order.get('status', 'unknown')}."]
        if status: lines.append(f"Shipment status: {status}.")
        if tracking_id: lines.append(f"Tracking number: {tracking_id}.")
        if courier: lines.append(f"Courier: {courier}.")
        if delivery: lines.append(f"Expected delivery: {delivery}.")
        if not any((status, tracking_id, courier, delivery)):
            lines.append("Shipment tracking details are not available from the Order Service yet. The order is identified correctly; please check again after it is dispatched.")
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
        latest_id = latest.get("order_id") or latest.get("id")
        if not latest_id:
            return "Order service returned an invalid order record."
        return self._details(base, headers, str(latest_id))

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
            product_name = item.get("product_name") or item.get("name")
            color = item.get("color") or item.get("variant_color")
            item_label = product_name or (
                f"Product ID {item.get('product_id')}" if item.get("product_id") is not None else "Item"
            )
            if color:
                item_label += f" ({color})"
            if not product_name and item.get("product_id") is not None:
                item_label += f" · Variant ID {item.get('variant_id')}"
            lines.append(
                f"- {item_label} | Quantity {item.get('quantity')} "
                f"| Price ₹{float(item.get('price') or 0):,.2f}"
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

        multi_confirmation = re.search(
            r"\bconfirm\s+(?:the\s+)?(?:cancel|cancellation)\s+(?:of\s+)?orders\s*((?:#?\s*\d+\s*,?\s*)+)",
            text,
            re.I,
        )
        if multi_confirmation:
            order_ids = re.findall(r"\d+", multi_confirmation.group(1))
            if not order_ids:
                return "Please select at least one placed order."
            selected_orders = []
            for order_id in order_ids:
                check = requests.get(
                    f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                )
                if check.status_code in {401, 403, 404}:
                    return f"Order #{order_id} could not be verified for your account. No selected orders were cancelled."
                if check.status_code != 200:
                    return "Could not verify every selected order. No selected orders were cancelled."
                order = check.json()
                if str(order.get("order_id")) != str(order_id) or str(order.get("status", "")).lower() != "placed":
                    return f"Order #{order_id} is no longer eligible. No selected orders were cancelled."
                selected_orders.append(order)
            results = []
            for order in selected_orders:
                order_id = str(order["order_id"])
                cancelled = requests.patch(
                    f"{base}{order_id}/cancel", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                )
                if cancelled.status_code == 200:
                    cancel_result = cancelled.json()
                    if isinstance(cancel_result, dict) and cancel_result.get("stock_restored") is True:
                        results.append(f"Order #{order_id}: cancelled; stock restored")
                    else:
                        results.append(f"Order #{order_id}: cancelled; stock restoration not confirmed")
                else:
                    results.append(f"Order #{order_id}: cancellation not confirmed")
            return "Cancellation results:\n" + "\n".join(results) + "\nPlease review your updated recent orders."

        multi_selection = re.search(
            r"\b(?:review|select)\s+(?:cancellation\s+for\s+)?orders?\s*((?:#?\s*\d+\s*,?\s*)+)",
            text,
            re.I,
        )
        if multi_selection:
            order_ids = re.findall(r"\d+", multi_selection.group(1))
            if not order_ids:
                return "Please select at least one placed order."
            selected_orders = []
            for order_id in order_ids:
                selected_response = requests.get(
                    f"{base}{order_id}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                )
                if selected_response.status_code in {401, 403, 404}:
                    return f"Order #{order_id} could not be found for your account."
                if selected_response.status_code != 200:
                    return "Could not verify every selected order. Please try again."
                selected = selected_response.json()
                if str(selected.get("status", "")).lower() != "placed":
                    return f"Order #{order_id} is not eligible for cancellation."
                selected_orders.append(selected)
            lines = [f"[CANCEL_ORDER_CONFIRM:{','.join(order_ids)}]Review these orders before cancelling:"]
            for selected in selected_orders:
                lines.append(f"Order #{selected.get('order_id')} · Total ₹{float(selected.get('total_price') or 0):,.2f}")
                for item in selected.get("items") or []:
                    if isinstance(item, dict):
                        lines.append(f"- {item.get('product_name') or item.get('name') or 'Item'} × {item.get('quantity') or 1}")
            lines.append("Are these the orders you want to cancel? No cancellation has been submitted yet.")
            return "\n".join(lines)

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
                page_match = re.search(r"\bpage\s+(\d+)\b", lower)
                cancel_page = max(1, int(page_match.group(1))) if page_match else 1
                response = requests.get(
                    base, headers=headers,
                    params={"page": cancel_page, "size": 5, "status": "placed"},
                    timeout=PRODUCT_REQUEST_TIMEOUT,
                )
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
                for item in eligible:
                    order_number = item.get("order_id")
                    detail_response = requests.get(
                        f"{base}{order_number}", headers=headers, timeout=PRODUCT_REQUEST_TIMEOUT
                    )
                    if detail_response.status_code == 200:
                        detail = detail_response.json()
                        if isinstance(detail, dict) and str(detail.get("order_id")) == str(order_number):
                            item = {**item, **detail}
                    total = float(item.get("total_price") or 0)
                    created = item.get("created_at") or item.get("order_date")
                    item_names = [
                        f"{order_item.get('product_name') or order_item.get('name') or 'Item'} × {order_item.get('quantity') or 1}"
                        for order_item in (item.get("items") or [])
                        if isinstance(order_item, dict)
                    ]
                    summary = ", ".join(item_names[:3])
                    suffix = f" | Items: {summary}" if summary else ""
                    date_suffix = f" | Date: {created}" if created else ""
                    lines.append(
                        f"Order #{order_number} | Total: ₹{total:,.2f}{date_suffix}{suffix}"
                    )
                lines.append("[/CANCEL_ORDER_OPTIONS]")
                pagination = payload.get("pagination") if isinstance(payload, dict) else {}
                pagination = pagination if isinstance(pagination, dict) else {}
                current_page = int(pagination.get("page") or cancel_page)
                total_pages = max(1, int(pagination.get("total_pages") or 1))
                lines.append(f"[ORDER_PAGINATION:{current_page}:{total_pages}]")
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
