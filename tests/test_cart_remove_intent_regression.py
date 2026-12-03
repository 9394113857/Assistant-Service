import unittest

from app.services.intent_service import detect_intent


class ConciseCartRemovalIntentTests(unittest.TestCase):
    def test_named_product_removal_does_not_require_the_words_cart_or_basket(self):
        phrases = (
            "Remove Gaming Laptop Pro",
            "Please remove Gaming Laptop Pro",
            "Delete the Gaming Laptop Pro",
            "Discard Gaming Laptop Pro",
        )
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertEqual(detect_intent(phrase)[0], "remove_from_cart")

    def test_generic_item_removal_is_routed_to_cart_handler(self):
        self.assertEqual(detect_intent("Remove this item")[0], "remove_from_cart")
        self.assertEqual(detect_intent("Please delete my item")[0], "remove_from_cart")

    def test_non_cart_removal_requests_are_not_misclassified(self):
        self.assertNotEqual(detect_intent("Delete my account")[0], "remove_from_cart")
        self.assertNotEqual(detect_intent("Remove my order")[0], "remove_from_cart")
        self.assertNotEqual(detect_intent("Delete the address")[0], "remove_from_cart")

    def test_explicit_cart_removal_and_cart_view_remain_unchanged(self):
        self.assertEqual(
            detect_intent("Remove Gaming Laptop Pro from my cart")[0],
            "remove_from_cart",
        )
        self.assertEqual(detect_intent("Show my cart")[0], "view_cart")


if __name__ == "__main__":
    unittest.main()
