import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services.assistant_orchestrator import process_user_message


class GuestCommerceAuthorizationTests(unittest.TestCase):
    def _run_guest_message(self, message, intent, handler=None):
        query_mock = Mock()
        query_mock.filter_by.return_value = query_mock
        query_mock.order_by.return_value = query_mock
        query_mock.limit.return_value = query_mock
        query_mock.all.return_value = []
        fake_session = SimpleNamespace(id=91, title="Guest shopping", updated_at=None)
        db_session = Mock()
        fake_chat_message = type(
            "FakeChatMessage",
            (),
            {
                "id": SimpleNamespace(desc=lambda: "id-desc"),
                "query": query_mock,
                "__init__": lambda self, **values: self.__dict__.update(values),
            },
        )
        selected_handler = handler or Mock()
        with (
            patch("app.services.assistant_orchestrator._resolve_chat_session", return_value=fake_session),
            patch("app.services.assistant_orchestrator.ChatMessage", fake_chat_message),
            patch("app.services.assistant_orchestrator.db", SimpleNamespace(session=db_session)),
            patch("app.services.assistant_orchestrator.detect_intent_with_source",
                  return_value=(intent, 0.99, "test", "rule")),
            patch("app.services.assistant_orchestrator.resolve_followup", side_effect=lambda text, _history: text),
            patch("app.services.assistant_orchestrator.get_intent_handler", return_value=selected_handler) as get_handler,
            patch("app.services.assistant_orchestrator.get_chat_product_cards", return_value=([], [])),
            patch("app.services.assistant_orchestrator.AssistantTrainingLog"),
        ):
            result = process_user_message(
                None,
                message,
                conversation_id="123e4567-e89b-42d3-a456-426614174099",
            )
        return result, selected_handler, get_handler

    def test_guest_private_commerce_actions_are_stopped_before_handler_execution(self):
        cases = {
            "add_to_cart": ("Add Gaming Laptop Pro to my cart", "Please log in to add products to your cart."),
            "view_cart": ("Show my cart", "Please log in to view your cart."),
            "calculate_cart_discount": ("Calculate a discount on my cart", "Please log in to calculate a discount estimate for your cart."),
            "update_cart_quantity": ("Increase Laptop quantity to 2", "Please log in to update your cart."),
            "remove_from_cart": ("Remove Laptop from my cart", "Please log in to remove items from your cart."),
            "checkout": ("Proceed to checkout", "Please log in to proceed with checkout."),
            "checkout_confirm": ("Confirm checkout", "Please log in before confirming checkout."),
            "show_orders": ("Show my orders", "Please log in to access your orders and personalized recommendations."),
            "track_order": ("Track my order", "Please log in to access your orders and personalized recommendations."),
            "cancel_order": ("Cancel order #2031", "Please log in to cancel your order."),
            "show_order_details": ("Show order #2031 details", "Please log in to view your order details."),
            "recommendation": ("Recommend products based on my past purchases", "Please log in to access your orders and personalized recommendations."),
        }

        for intent, (message, expected_response) in cases.items():
            with self.subTest(intent=intent):
                result, handler, get_handler = self._run_guest_message(message, intent)
                self.assertEqual(result["response"], expected_response)
                self.assertEqual(result["intent"], intent)
                get_handler.assert_not_called()
                handler.handle.assert_not_called()


    def test_guest_general_catalogue_recommendation_is_public(self):
        public_handler = Mock()
        public_handler.handle.return_value = "Here are public catalogue recommendations."
        with patch(
            "app.services.assistant_orchestrator.ProductHandler",
            return_value=public_handler,
        ):
            result, _, _ = self._run_guest_message(
                "Recommend products for me",
                "recommend_product",
            )

        self.assertEqual(result["response"], "Here are public catalogue recommendations.")
        public_handler.handle.assert_called_once_with(
            user_id=None,
            message="Recommend products for me",
        )

    def test_guest_can_still_browse_public_products(self):
        public_handler = Mock()
        public_handler.handle.return_value = "Here are the available products."
        result, handler, get_handler = self._run_guest_message(
            "Show me all products",
            "show_products",
            handler=public_handler,
        )

        self.assertEqual(result["response"], "Here are the available products.")
        get_handler.assert_called_once_with("show_products")
        handler.handle.assert_called_once_with(user_id=None, message="Show me all products")


if __name__ == "__main__":
    unittest.main()
