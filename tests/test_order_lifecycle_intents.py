import unittest

from app.services.assistant_orchestrator import guest_login_message
from app.services.intent_service import detect_intent
from app.services.intent_registry import INTENT_HANDLER_MAP
from app.services.ml_intent_scope import INITIAL_ML_INTENTS, SUPPORTED_REVIEW_INTENTS


class OrderLifecycleIntentTests(unittest.TestCase):
    def test_guest_checkout_and_confirmation_are_protected(self):
        self.assertEqual(detect_intent("Checkout")[0], "checkout")
        self.assertEqual(
            detect_intent(
                "CONFIRM CHECKOUT checkout_id: a4f5d6e7-1234-4abc-8def-123456789001 "
                "contact: 9876543210 address: 1 Main Road"
            )[0],
            "checkout_confirm",
        )
        self.assertEqual(
            guest_login_message("checkout"),
            "Please log in to proceed with checkout.",
        )
        self.assertEqual(
            guest_login_message("checkout_confirm"),
            "Please log in before confirming checkout.",
        )

    def test_guest_cancellation_and_order_details_are_protected(self):
        self.assertEqual(detect_intent("Cancel my last order")[0], "cancel_order")
        self.assertEqual(detect_intent("Show order #123 details")[0], "show_order_details")
        self.assertEqual(
            guest_login_message("cancel_order"),
            "Please log in to cancel your order.",
        )
        self.assertEqual(
            guest_login_message("show_order_details"),
            "Please log in to view your order details.",
        )

    def test_public_product_browsing_remains_public(self):
        self.assertEqual(detect_intent("Show all products")[0], "show_products")
        self.assertIsNone(guest_login_message("show_products"))

    def test_lifecycle_intents_are_registered_for_dynamic_model_with_handlers(self):
        for intent in ("checkout", "checkout_confirm", "show_order_details"):
            self.assertIn(intent, SUPPORTED_REVIEW_INTENTS)
            self.assertNotIn(intent, INITIAL_ML_INTENTS)
            self.assertIn(intent, INTENT_HANDLER_MAP)

    def test_every_reviewable_intent_has_a_registered_handler(self):
        self.assertTrue(set(SUPPORTED_REVIEW_INTENTS).issubset(set(INTENT_HANDLER_MAP)))

    def test_payment_and_direct_order_status_intents_are_deterministic(self):
        self.assertEqual(detect_intent("What is the payment status of my latest order?")[0], "payment_status")
        self.assertEqual(detect_intent("Is order #2037 cancelled now?")[0], "order_status")
        self.assertEqual(detect_intent("What is order #2037's status?")[0], "order_status")
        self.assertEqual(detect_intent("Track my latest order")[0], "track_order")
        self.assertEqual(detect_intent("All Orders")[0], "show_orders")
        self.assertEqual(detect_intent("Search my orders for 2038")[0], "show_orders")
        self.assertEqual(detect_intent("Search my cancelled orders for Gaming Laptop")[0], "show_orders")
        self.assertEqual(guest_login_message("payment_status"), "Please log in to check your payment status.")
        self.assertEqual(guest_login_message("order_status"), "Please log in to check your order status.")


if __name__ == "__main__":
    unittest.main()
