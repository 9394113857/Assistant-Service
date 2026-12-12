"""Regression coverage for named product discovery, detail and price requests."""

import unittest
from unittest.mock import patch

from app.intents.product_handler import ProductHandler
from app.services.intent_registry import get_intent_handler
from app.services.intent_service import detect_intent


class NamedProductRequestTests(unittest.TestCase):
    def test_three_customer_phrases_route_to_the_expected_product_intents(self):
        cases = {
            "I want to buy Gaming Laptop Pro": "product_detail",
            "Show me details of Gaming Laptop Pro": "product_detail",
            "What is the price of Gaming Laptop Pro?": "product_price",
        }

        for message, expected_intent in cases.items():
            with self.subTest(message=message):
                self.assertEqual(detect_intent(message)[0], expected_intent)

    def test_named_purchase_request_does_not_mutate_the_cart(self):
        message = "I want to buy Gaming Laptop Pro"

        with patch(
            "app.intents.product_handler.handle_product_detail_request",
            return_value="Gaming Laptop Pro\\nPrice: ₹75,000",
        ) as detail_handler, patch(
            "app.intents.product_handler.handle_product_request"
        ) as product_listing:
            response = get_intent_handler("product_detail").handle(
                user_id=123, message=message
            )

        self.assertIn("Gaming Laptop Pro", response)
        detail_handler.assert_called_once_with(message)
        product_listing.assert_not_called()

    def test_detail_and_price_requests_use_the_exact_product_detail_handler(self):
        handler = ProductHandler()
        messages = (
            "Show me details of Gaming Laptop Pro",
            "What is the price of Gaming Laptop Pro?",
        )

        for message in messages:
            with self.subTest(message=message):
                with patch(
                    "app.intents.product_handler.handle_product_detail_request",
                    return_value="Gaming Laptop Pro\\nPrice: ₹75,000",
                ) as detail_handler, patch(
                    "app.intents.product_handler.handle_product_request"
                ) as product_listing:
                    response = handler.handle(user_id=123, message=message)

                self.assertIn("Gaming Laptop Pro", response)
                detail_handler.assert_called_once_with(message)
                product_listing.assert_not_called()


if __name__ == "__main__":
    unittest.main()
