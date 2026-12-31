import unittest
from unittest.mock import Mock, patch

import requests
from flask import Flask

from app.intents.checkout_handler import CheckoutHandler, _cart_fingerprint
from app.intents.order_handler import OrderHandler


class OrderLifecycleHandlerTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)

    def _request_context(self):
        return self.app.test_request_context(
            "/api/assistant/chat",
            headers={"Authorization": "Bearer test-access-token"},
        )

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_cancellation_process_question_never_calls_order_api(self, get, patch_request):
        with self._request_context():
            result = OrderHandler().handle(
                7, "How do I request cancellation of an order?"
            )

        self.assertIn("ask me to cancel a specific order", result)
        get.assert_not_called()
        patch_request.assert_not_called()

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_cancel_request_requires_confirmation_before_patch(self, get, patch_request):
        order = {"order_id": 123, "status": "placed"}
        response = Mock(status_code=200)
        response.json.return_value = order
        get.return_value = response

        with self._request_context():
            result = OrderHandler().handle(7, "Cancel order #123")

        self.assertIn("[CANCEL_ORDER_CONFIRM:123]", result)
        get.assert_called_once_with(
            "https://orders.example.com/api/orders/123",
            headers={"Authorization": "Bearer test-access-token"},
            timeout=10,
        )
        patch_request.assert_not_called()

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_natural_language_rejection_routes_to_cancellation_options(self, get, patch_request):
        response = Mock(status_code=200)
        response.json.return_value = {"orders": [
            {"order_id": 2040, "status": "placed", "total_price": 21000},
        ]}
        get.return_value = response

        with self._request_context():
            result = OrderHandler().handle(7, "I don't want this order anymore")

        self.assertIn("[CANCEL_ORDER_OPTIONS]", result)
        self.assertIn("Order #2040", result)
        patch_request.assert_not_called()

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_cancel_request_lists_all_eligible_placed_orders_for_button_selection(self, get, patch_request):
        response = Mock(status_code=200)
        response.json.return_value = {"orders": [
            {"order_id": 2033, "status": "placed", "total_price": 75000},
            {"order_id": 2032, "status": "cancelled", "total_price": 50000},
            {"order_id": 2031, "status": "placed", "total_price": 21000},
        ]}
        get.return_value = response

        with self._request_context():
            result = OrderHandler().handle(7, "Cancel my order")

        self.assertIn("[CANCEL_ORDER_OPTIONS]", result)
        self.assertIn("Order #2033", result)
        self.assertIn("Order #2031", result)
        self.assertNotIn("Order #2032", result)
        patch_request.assert_not_called()

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_confirmed_cancellation_fetches_order_by_id_then_patches(self, get, patch_request):
        order_response = Mock(status_code=200)
        order_response.json.return_value = {"order_id": 123, "status": "placed"}
        get.return_value = order_response
        cancel_response = Mock(status_code=200)
        cancel_response.json.return_value = {"stock_restored": True}
        patch_request.return_value = cancel_response

        with self._request_context():
            result = OrderHandler().handle(7, "CONFIRM CANCEL ORDER #123")

        self.assertIn("cancelled successfully", result)
        self.assertIn("stock was restored", result)
        get.assert_called_once_with(
            "https://orders.example.com/api/orders/123",
            headers={"Authorization": "Bearer test-access-token"},
            timeout=10,
        )
        patch_request.assert_called_once_with(
            "https://orders.example.com/api/orders/123/cancel",
            headers={"Authorization": "Bearer test-access-token"},
            timeout=10,
        )

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_explicit_older_order_is_fetched_directly_not_from_current_page(self, get, patch_request):
        response = Mock(status_code=200)
        response.json.return_value = {"order_id": 9876, "status": "placed"}
        get.return_value = response

        with self._request_context():
            result = OrderHandler().handle(7, "Cancel order #9876")

        self.assertIn("[CANCEL_ORDER_CONFIRM:9876]", result)
        self.assertEqual(get.call_args.args[0], "https://orders.example.com/api/orders/9876")
        patch_request.assert_not_called()

    @patch("app.intents.checkout_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.checkout_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.checkout_handler.requests.get")
    def test_checkout_preview_uses_dedicated_cart_service(self, get):
        response = Mock(status_code=200)
        response.json.return_value = [
            {"name": "Laptop", "quantity": 1, "price": 50000}
        ]
        get.return_value = response

        with self._request_context():
            result = CheckoutHandler().handle(7, "Checkout")

        self.assertIn("Proceed to Checkout below", result)
        self.assertNotIn("checkout_id:", result)
        get.assert_called_once_with(
            "https://cart.example.com/api/cart/",
            headers={"Authorization": "Bearer test-access-token"},
            timeout=10,
        )

    @patch("app.intents.checkout_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.checkout_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.checkout_handler.requests.post")
    @patch("app.intents.checkout_handler.requests.get")
    def test_checkout_timeout_is_unverified_and_preserves_same_reference(self, get, post):
        response = Mock(status_code=200)
        response.json.return_value = [
            {"name": "Laptop", "quantity": 1, "price": 50000}
        ]
        get.return_value = response
        post.side_effect = requests.Timeout()
        checkout_id = "a4f5d6e7-1234-4abc-8def-123456789001"
        cart_items = [{"name": "Laptop", "quantity": 1, "price": 50000}]
        cart_hash = _cart_fingerprint(cart_items)
        message = (
            f"CONFIRM CHECKOUT checkout_id: {checkout_id} cart_hash: {cart_hash} "
            "contact: 9876543210 address: 1 Main Road"
        )

        with self._request_context():
            result = CheckoutHandler().handle(7, message)

        self.assertIn("result is unverified", result)
        self.assertIn("check your order history", result)
        self.assertIn(checkout_id, result)
        self.assertIn("Do not generate a new checkout reference", result)
        self.assertEqual(post.call_args.kwargs["json"]["checkout_request_id"], checkout_id)

    @patch("app.intents.checkout_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.checkout_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.checkout_handler.requests.post")
    @patch("app.intents.checkout_handler.requests.get")
    def test_changed_cart_is_not_submitted_for_checkout(self, get, post):
        response = Mock(status_code=200)
        response.json.return_value = [
            {"name": "Laptop", "quantity": 2, "price": 50000}
        ]
        get.return_value = response
        preview_hash = _cart_fingerprint(
            [{"name": "Laptop", "quantity": 1, "price": 50000}]
        )
        message = (
            "CONFIRM CHECKOUT checkout_id: a4f5d6e7-1234-4abc-8def-123456789001 "
            f"cart_hash: {preview_hash} contact: 9876543210 address: 1 Main Road"
        )

        with self._request_context():
            result = CheckoutHandler().handle(7, message)

        self.assertIn("cart changed after the checkout preview", result)
        self.assertIn("No order was placed", result)
        post.assert_not_called()

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_tracking_latest_order_resolves_latest_id_and_reports_unavailable_tracking(self, get):
        list_response = Mock(status_code=200)
        list_response.json.return_value = {"orders": [{"order_id": 2037, "status": "placed"}]}
        detail_response = Mock(status_code=200)
        detail_response.json.return_value = {"order_id": 2037, "status": "placed"}
        get.side_effect = [list_response, detail_response]
        with self._request_context():
            result = OrderHandler().handle(7, "Track my latest order")
        self.assertIn("Order #2037", result)
        self.assertIn("tracking details are not available", result)
        self.assertEqual(get.call_count, 2)

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_payment_status_is_direct_and_does_not_list_orders(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"order_id": 2037, "status": "placed", "payment_status": "paid"}
        get.return_value = response
        with self._request_context():
            result = OrderHandler().handle(7, "What is the payment status of order #2037?")
        self.assertEqual(result, "Payment status for Order #2037: paid.")
        self.assertEqual(get.call_args.args[0], "https://orders.example.com/api/orders/2037")

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_order_status_question_answers_directly_without_listing_orders(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"order_id": 2037, "status": "cancelled"}
        get.return_value = response
        with self._request_context():
            result = OrderHandler().handle(7, "Is order #2037 cancelled now?")
        self.assertEqual(result, "Yes! Order #2037 is cancelled.")
        self.assertEqual(get.call_args.args[0], "https://orders.example.com/api/orders/2037")

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_recent_orders_are_marked_for_interactive_chat_cards(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"orders": [
            {"order_id": 2037, "status": "placed", "total_price": 21000},
            {"order_id": 2036, "status": "cancelled", "total_price": 150000},
        ]}
        get.return_value = response
        with self._request_context():
            result = OrderHandler().handle(7, "Show me my recent orders")
        self.assertIn("[ORDER_CARDS]", result)
        self.assertIn("Order #2037 | Status: placed", result)
        self.assertIn("[/ORDER_CARDS]", result)

    @patch("app.intents.checkout_handler.CART_SERVICE_URL", "https://cart.example.com")
    @patch("app.intents.checkout_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.checkout_handler.requests.get")
    def test_chat_confirmation_without_checkout_form_guides_to_interactive_checkout(self, get):
        response = Mock(status_code=200)
        response.json.return_value = [{"name": "Item-21", "quantity": 1, "price": 21000}]
        get.return_value = response
        with self._request_context():
            result = CheckoutHandler().handle(7, "Confirm checkout")
        self.assertIn("Proceed to Checkout button", result)
        self.assertNotIn("checkout_id:", result)

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_non_cancellation_status_question_reports_actual_status(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"order_id": 2037, "status": "shipped"}
        get.return_value = response
        with self._request_context():
            result = OrderHandler().handle(7, "Is order #2037 shipped?")
        self.assertEqual(result, "Order #2037 is currently shipped.")

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_latest_payment_status_discloses_when_service_has_no_payment_field(self, get):
        list_response = Mock(status_code=200)
        list_response.json.return_value = {"orders": [{"order_id": 2037, "status": "placed"}]}
        detail_response = Mock(status_code=200)
        detail_response.json.return_value = {"order_id": 2037, "status": "placed"}
        get.side_effect = [list_response, detail_response]
        with self._request_context():
            result = OrderHandler().handle(7, "What is the payment status of my latest order?")
        self.assertIn("Order #2037", result)
        self.assertIn("did not provide a payment status", result)
        self.assertNotIn("Your recent orders", result)
        self.assertEqual(get.call_count, 2)

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_generic_order_status_question_does_not_fall_back_to_recent_orders(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {"order_id": 2037, "status": "processing"}
        get.return_value = response
        with self._request_context():
            result = OrderHandler().handle(7, "What is order #2037's status?")
        self.assertEqual(result, "Order #2037 is currently processing.")
        self.assertEqual(get.call_args.args[0], "https://orders.example.com/api/orders/2037")




    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_order_list_uses_five_record_page_and_status_filter(self, get):
        response = Mock(status_code=200)
        response.json.return_value = {
            "orders": [
                {"order_id": 2037, "status": "placed", "total_price": 21000,
                 "created_at": "2026-12-31T10:00:00Z",
                 "items": [{"product_name": "Item-21", "quantity": 2}]}
            ],
            "pagination": {"page": 2, "total_pages": 4},
        }
        get.return_value = response
        with self._request_context():
            result = OrderHandler().handle(7, "Show my placed orders page 2")
        self.assertIn("[ORDER_CARDS]", result)
        self.assertIn("Item-21 × 2", result)
        self.assertIn("[ORDER_PAGINATION:2:4]", result)
        self.assertEqual(get.call_args_list[0].kwargs["params"], {"page": 2, "size": 5, "status": "placed"})

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_multi_order_cancellation_requires_review_then_confirmation(self, get, patch_request):
        first = Mock(status_code=200)
        first.json.return_value = {"order_id": 2037, "status": "placed", "total_price": 21000}
        second = Mock(status_code=200)
        second.json.return_value = {"order_id": 2038, "status": "placed", "total_price": 55000}
        get.side_effect = [first, second]
        with self._request_context():
            result = OrderHandler().handle(7, "Review cancellation for orders #2037, #2038")
        self.assertIn("[CANCEL_ORDER_CONFIRM:2037,2038]", result)
        patch_request.assert_not_called()

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.patch")
    @patch("app.intents.order_handler.requests.get")
    def test_multi_order_cancellation_confirms_all_before_mutating(self, get, patch_request):
        first = Mock(status_code=200)
        first.json.return_value = {"order_id": 2037, "status": "placed"}
        second = Mock(status_code=200)
        second.json.return_value = {"order_id": 2038, "status": "placed"}
        get.side_effect = [first, second]
        cancelled = Mock(status_code=200)
        cancelled.json.return_value = {"stock_restored": True}
        patch_request.return_value = cancelled
        with self._request_context():
            result = OrderHandler().handle(7, "CONFIRM CANCEL ORDERS #2037,#2038")
        self.assertIn("Order #2037: cancelled", result)
        self.assertIn("Order #2038: cancelled", result)
        self.assertEqual(patch_request.call_count, 2)



    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_search_orders_forwards_search_and_status_filters(self, get):
        listing = Mock(status_code=200)
        listing.json.return_value = {
            "orders": [{
                "order_id": 2038, "status": "cancelled", "total_price": 150000,
                "items": [{"product_name": "Gaming Laptop Pro", "color": "Silver", "quantity": 2}]
            }],
            "pagination": {"page": 1, "total_pages": 1},
        }
        detail = Mock(status_code=404)
        get.side_effect = [listing, detail]
        with self._request_context():
            result = OrderHandler().handle(7, "Search my cancelled orders for Gaming Laptop Silver")
        self.assertIn("Gaming Laptop Pro × 2 (Silver)", result)
        self.assertEqual(get.call_args_list[0].kwargs["params"], {
            "page": 1, "size": 5, "status": "cancelled", "search": "gaming laptop silver"
        })

    @patch("app.intents.order_handler.ORDER_SERVICE_URL", "https://orders.example.com")
    @patch("app.intents.order_handler.requests.get")
    def test_order_details_prefer_product_name_and_variant_colour(self, get):
        detail = Mock(status_code=200)
        detail.json.return_value = {
            "order_id": 2038, "status": "cancelled", "total_price": 150000,
            "items": [{
                "product_id": 1, "variant_id": 1, "product_name": "Gaming Laptop Pro",
                "color": "Silver", "quantity": 2, "price": 75000
            }]
        }
        get.return_value = detail
        with self._request_context():
            result = OrderHandler().handle(7, "View order #2038 details")
        self.assertIn("Gaming Laptop Pro (Silver)", result)
        self.assertIn("Quantity 2", result)
        self.assertNotIn("Product ID 1", result)

if __name__ == "__main__":
    unittest.main()