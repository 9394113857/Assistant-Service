import unittest
from unittest.mock import Mock, patch

import requests
from flask import Flask

from app.intents.checkout_handler import CheckoutHandler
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

        self.assertIn("CONFIRM CANCEL ORDER #123", result)
        get.assert_called_once_with(
            "https://orders.example.com/api/orders/123",
            headers={"Authorization": "Bearer test-access-token"},
            timeout=10,
        )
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

        self.assertIn("CONFIRM CANCEL ORDER #9876", result)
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

        self.assertIn("Checkout reference:", result)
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
        message = (
            f"CONFIRM CHECKOUT checkout_id: {checkout_id} "
            "contact: 9876543210 address: 1 Main Road"
        )

        with self._request_context():
            result = CheckoutHandler().handle(7, message)

        self.assertIn("result is unverified", result)
        self.assertIn("check your order history", result)
        self.assertIn(checkout_id, result)
        self.assertIn("Do not generate a new checkout reference", result)
        self.assertEqual(post.call_args.kwargs["json"]["checkout_request_id"], checkout_id)


if __name__ == "__main__":
    unittest.main()
