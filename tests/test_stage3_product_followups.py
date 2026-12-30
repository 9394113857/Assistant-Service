import unittest
from unittest.mock import patch

from app.intents.product_handler import ProductHandler
from app.services.followup_resolver import resolve_followup
from app.services.intent_service import _detect_rule_intent
from app.services.public_information_service import get_general_knowledge


class Stage3ProductFollowupTests(unittest.TestCase):

    def test_single_product_pronouns_resolve_to_the_latest_product(self):
        history = [
            "assistant: Here are matching products:\n- Gaming Laptop Pro | Price: ₹75,000"
        ]
        self.assertEqual(
            resolve_followup("Does it have enough storage for gaming?", history),
            "Does Gaming Laptop Pro have enough storage for gaming?",
        )
        self.assertEqual(
            resolve_followup("What should I check before choosing this laptop?", history),
            "What should I check before choosing Gaming Laptop Pro?",
        )

    def test_multiple_products_are_not_guessed_from_a_pronoun(self):
        history = [
            "assistant: Here are matching products:\n"
            "- Gaming Laptop Pro | Price: ₹75,000\n"
            "- Laptop | Price: ₹55,000"
        ]
        self.assertEqual(
            resolve_followup("Does it have enough storage?", history),
            "Does it have enough storage?",
        )

    def test_variant_stock_and_specification_questions_have_product_intents(self):
        cases = {
            "What colours are available for Item-21?": "product_detail",
            "Is Item-21 in stock?": "product_stock",
            "Does Gaming Laptop Pro have enough storage for gaming?": "product_detail",
            "What should I check before choosing Gaming Laptop Pro?": "product_advice",
            "Find a laptop for office work under ₹55,000.": "product_advice",
            "If Gaming Laptop Pro is unavailable, suggest another option.": "product_alternatives",
            "Compare the gaming laptop and regular laptop you found.": "product_compare",
            "Show me the UltraBook Z99, the 2026 edition.": "product_detail",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                intent, confidence, _ = _detect_rule_intent(message)
                self.assertEqual(intent, expected)
                self.assertGreaterEqual(confidence, 0.95)

    def test_ram_question_returns_a_direct_explanation(self):
        response = get_general_knowledge("What does RAM do in a laptop?")
        self.assertIn("short-term working memory", response)
        self.assertIn("not a replacement for SSD storage", response)

    def test_purchase_history_recommendation_is_separate_from_public_recommendation(self):
        private_intent, _, _ = _detect_rule_intent(
            "Recommend a laptop based on my previous orders."
        )
        public_intent, _, _ = _detect_rule_intent("Recommend products for me")
        self.assertEqual(private_intent, "recommendation")
        self.assertEqual(public_intent, "recommend_product")

    def test_ram_definition_is_general_knowledge_not_product_search(self):
        intent, _, _ = _detect_rule_intent("What does RAM do in a laptop?")
        self.assertEqual(intent, "general_knowledge")

    def test_stock_and_variant_questions_use_product_detail_lookup(self):
        handler = ProductHandler()
        with patch(
            "app.intents.product_handler.handle_product_detail_request",
            return_value="Item-21\nAvailable colors:\nBlack: 4 available\nWhite: 6 available",
        ) as detail_lookup:
            response = handler.handle(None, "What colours are available for Item-21?")
        self.assertIn("Black", response)
        self.assertIn("White", response)
        detail_lookup.assert_called_once_with("What colours are available for Item-21?")

    def test_stock_question_uses_live_product_detail_lookup(self):
        handler = ProductHandler()
        with patch(
            "app.intents.product_handler.handle_product_detail_request",
            return_value="Item-21\nTotal available stock: 10",
        ) as detail_lookup:
            response = handler.handle(None, "Is Item-21 in stock?")
        self.assertIn("Total available stock: 10", response)
        detail_lookup.assert_called_once()

    def test_office_laptop_budget_question_searches_catalogue(self):
        handler = ProductHandler()
        with patch(
            "app.intents.product_handler.handle_product_request",
            return_value="Here are matching laptops:\n- Laptop | Price: ₹55,000",
        ) as catalogue:
            response = handler.handle(None, "Find a laptop for office work under ₹55,000.")
        self.assertIn("₹55,000", response)
        catalogue.assert_called_once_with("Find a laptop for office work under ₹55,000.")

    def test_product_advice_returns_a_checklist_instead_of_onboarding(self):
        handler = ProductHandler()
        response = handler.handle(
            None,
            "What should I check before choosing Gaming Laptop Pro?",
        )
        self.assertIn("Gaming Laptop Pro", response)
        self.assertIn("RAM capacity", response)
        self.assertIn("SSD storage", response)
        self.assertNotIn("what is your approximate budget", response.lower())

    def test_alternative_search_does_not_repeat_the_unavailable_product(self):
        handler = ProductHandler()
        catalogue_response = (
            "Here are matching products:\n"
            "- Gaming Laptop Pro | Price: ₹75,000\n"
            "- Laptop | Price: ₹55,000"
        )
        with patch(
            "app.intents.product_handler.handle_product_request",
            return_value=catalogue_response,
        ) as catalogue:
            response = handler.handle(
                None,
                "Find alternatives to gaming laptop within ₹80,000. "
                "Exclude product: Gaming Laptop Pro",
            )
        self.assertIn("- Laptop | Price: ₹55,000", response)
        self.assertNotIn("Gaming Laptop Pro", response)
        catalogue.assert_called_once_with(
            "Find alternatives to gaming laptop within ₹80,000."
        )

    def test_unresolved_product_pronoun_asks_for_clarification(self):
        handler = ProductHandler()
        response = handler.handle(None, "Does it have enough storage?")
        self.assertIn("Which product are you referring to?", response)

    def test_ambiguous_comparison_pronoun_asks_which_product_is_meant(self):
        handler = ProductHandler()
        response = handler.handle(None, "Is that one better?")
        self.assertIn("Which product are you referring to?", response)

    def test_single_product_comparison_followup_asks_for_the_other_product(self):
        handler = ProductHandler()
        response = handler.handle(None, "Is Gaming Laptop Pro better?")
        self.assertIn("Which other product", response)

    def test_missing_requested_specification_is_disclosed(self):
        handler = ProductHandler()
        with patch(
            "app.intents.product_handler.handle_product_detail_request",
            return_value="Gaming Laptop Pro\nDescription: Gaming laptop",
        ):
            response = handler.handle(None, "Does Gaming Laptop Pro have enough storage?")
        self.assertIn("Storage information is not provided", response)

    def test_regular_laptop_comparison_uses_catalogue_specs_for_both_products(self):
        handler = ProductHandler()
        with patch(
            "app.intents.product_handler.handle_product_request",
            return_value=(
                "Here are matching laptops:\n"
                "- Gaming Laptop Pro | Price: ₹75,000 | Category: Electronics\n"
                "- Laptop | Price: ₹55,000 | Category: Uncategorized"
            ),
        ) as catalogue, patch(
            "app.intents.product_handler.handle_product_detail_request",
            side_effect=[
                "Product: Gaming Laptop Pro\nRAM: 16 GB\nStorage: 512 GB SSD",
                "Product: Laptop\nRAM: 8 GB",
            ],
        ) as details:
            response = handler.handle(
                None,
                "Compare the gaming laptop and regular laptop you found.",
            )
        self.assertIn("catalogue-backed comparison", response)
        self.assertIn("Gaming Laptop Pro", response)
        self.assertIn("| RAM | 16 GB | 8 GB |", response)
        self.assertIn("| Storage | 512 GB SSD | Not listed in catalogue |", response)
        catalogue.assert_called_once_with("show me laptops")
        details.assert_any_call("Gaming Laptop Pro")
        details.assert_any_call("Laptop")


if __name__ == "__main__":
    unittest.main()
