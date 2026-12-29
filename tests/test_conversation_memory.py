import unittest

from app.services.conversation_memory import (
    answer_profile_question,
    extract_conversation_profile,
)


class ConversationMemoryTests(unittest.TestCase):
    def test_extracts_name_budget_and_shopping_interest_from_one_turn(self):
        history = [
            "user: Hi, my name is Arjun. I'm looking for a gaming laptop and my budget is ₹65,000.",
        ]
        self.assertEqual(
            extract_conversation_profile(history),
            {"name": "Arjun", "interest": "gaming laptop", "budget": "₹65,000"},
        )

    def test_answers_name_interest_and_budget_in_one_question(self):
        history = [
            "user: Hi, my name is Arjun. I'm looking for a gaming laptop and my budget is ₹65,000.",
        ]
        self.assertEqual(
            answer_profile_question(
                "What is my name, what am I looking for, and what is my budget?",
                history,
            ),
            "From our conversation, your name is Arjun, you're looking for gaming laptop, and your budget is ₹65,000.",
        )

    def test_extracts_interest_from_common_shopping_phrases(self):
        self.assertEqual(
            extract_conversation_profile(["user: I want to buy a smartphone."]),
            {"interest": "smartphone"},
        )

    def test_answers_interest_question_without_other_profile_fields(self):
        self.assertEqual(
            answer_profile_question(
                "What am I looking for?",
                ["user: I'm looking for a gaming laptop."],
            ),
            "From our conversation, you're looking for gaming laptop.",
        )

    def test_preserves_decimal_product_specifications(self):
        self.assertEqual(
            extract_conversation_profile([
                "user: I'm looking for a 15.6-inch laptop."
            ]),
            {"interest": "15.6-inch laptop"},
        )

    def test_recognizes_current_tense_product_prefixed_recall_question(self):
        self.assertEqual(
            answer_profile_question(
                "What product am I looking for?",
                ["user: I'm looking for a gaming laptop."],
            ),
            "From our conversation, you're looking for gaming laptop.",
        )

    def test_extracts_name_and_budget_from_separate_user_turns(self):
        history = [
            "user: Hi, my name is Rahul. I'm looking for a gaming laptop.",
            "assistant: Here are some laptops.",
            "user: My budget is ₹80,000.",
            "assistant: Here are matching products.",
        ]
        self.assertEqual(
            extract_conversation_profile(history),
            {"name": "Rahul", "interest": "gaming laptop", "budget": "₹80,000"},
        )

    def test_answers_name_and_budget_recall_question(self):
        history = [
            "user: My name is Rahul.",
            "user: My budget is ₹80,000.",
        ]
        self.assertEqual(
            answer_profile_question("What is my name and budget?", history),
            "From our conversation, your name is Rahul and your budget is ₹80,000.",
        )

    def test_does_not_invent_missing_profile_details(self):
        self.assertEqual(
            answer_profile_question("What is my name and budget?", []),
            "From our conversation, you haven't told me your name yet and you haven't shared your budget yet.",
        )

    def test_normalizes_k_and_lakh_budget_values(self):
        self.assertEqual(
            extract_conversation_profile([
                "user: My budget is 80k.",
                "user: Actually, my budget is 1.2 lakh.",
            ])["budget"],
            "₹120,000",
        )

    def test_recalls_profile_from_refresh_style_shopping_question(self):
        history = [
            "user: Hi, my name is Raghu. I'm looking for a gaming laptop and my budget is ₹65,000.",
        ]
        question = "I'm back after refreshing! Do you remember my name, what I'm shopping for, and my budget?"
        self.assertEqual(
            answer_profile_question(question, history),
            "From our conversation, your name is Raghu, you're looking for gaming laptop, and your budget is ₹65,000.",
        )

    def test_builds_public_catalogue_query_from_recalled_profile(self):
        from app.services.conversation_memory import build_profile_product_query

        history = [
            "user: Hi, my name is Raghu. I'm looking for a gaming laptop and my budget is ₹65,000.",
        ]
        self.assertEqual(
            build_profile_product_query(
                "Do you remember what I'm shopping for?",
                history,
            ),
            "Show me gaming laptop within ₹65,000",
        )

    def test_recalls_name_interest_and_budget_from_diagnostic_wording(self):
        history = [
            "user: My name is Raghu. I'm looking for a gaming laptop and my budget is ₹65,000.",
        ]
        question = (
            "Please tell me the name I introduced myself with, the product category "
            "I was shopping for, and the exact budget I mentioned."
        )
        self.assertEqual(
            answer_profile_question(question, history),
            "From our conversation, your name is Raghu, you're looking for gaming laptop, and your budget is ₹65,000.",
        )

    def test_budget_declaration_with_product_request_is_not_profile_recall(self):
        from app.services.conversation_memory import build_profile_product_query

        message = "My budget is ₹50,000; show me laptops"
        self.assertIsNone(answer_profile_question(message, []))
        self.assertIsNone(build_profile_product_query(message, []))

    def test_ignores_assistant_generated_profile_claims(self):
        self.assertEqual(
            extract_conversation_profile([
                "assistant: Your name is Rahul and your budget is ₹80,000.",
            ]),
            {},
        )

    def test_extracts_budget_from_natural_initial_shopping_intro(self):
        history = [
            "user: Hi! My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000."
        ]
        self.assertEqual(
            extract_conversation_profile(history),
            {"name": "Raghu", "interest": "gaming laptop", "budget": "₹60,000"},
        )

    def test_onboarding_acknowledges_complete_profile_and_offers_next_actions(self):
        from app.services.conversation_memory import build_shopping_onboarding_response

        response, suggestions = build_shopping_onboarding_response(
            "Hi! My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000.",
            [],
        )
        self.assertIn("Raghu", response)
        self.assertIn("gaming laptop", response)
        self.assertIn("₹60,000", response)
        self.assertTrue(any(item["message"].startswith("Find gaming laptop") for item in suggestions))

    def test_onboarding_asks_only_for_budget_when_category_is_known(self):
        from app.services.conversation_memory import build_shopping_onboarding_response

        response, suggestions = build_shopping_onboarding_response(
            "I'm looking for a gaming laptop.",
            [],
        )
        self.assertIn("maximum budget", response)
        self.assertTrue(all("budget" in item["message"].lower() for item in suggestions))

    def test_onboarding_asks_only_for_category_when_budget_is_known(self):
        from app.services.conversation_memory import build_shopping_onboarding_response

        response, suggestions = build_shopping_onboarding_response(
            "My budget is ₹60,000.",
            [],
        )
        self.assertIn("what type of product", response.lower())
        self.assertTrue(any("gaming laptop" in item["message"].lower() for item in suggestions))

    def test_profile_recall_understands_shopping_category_and_current_budget(self):
        history = [
            "user: Hi! My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000."
        ]
        response = answer_profile_question(
            "Before showing products, tell me my name, shopping category, and current budget.",
            history,
        )
        self.assertIn("Raghu", response)
        self.assertIn("gaming laptop", response)
        self.assertIn("₹60,000", response)
        self.assertNotIn("haven't shared your budget", response)

    def test_budget_disclosure_with_actionable_catalogue_request_skips_onboarding(self):
        from app.services.conversation_memory import build_shopping_onboarding_response

        response, suggestions = build_shopping_onboarding_response(
            "My budget is ₹50,000; show me laptops",
            [],
        )
        self.assertIsNone(response)
        self.assertEqual(suggestions, [])


    def test_updates_budget_from_increase_budget_to_phrase(self):
        history = [
            "user: My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000.",
            "user: I can increase my budget to ₹80,000.",
        ]
        self.assertEqual(
            extract_conversation_profile(history),
            {"name": "Raghu", "interest": "gaming laptop", "budget": "₹80,000"},
        )

    def test_recalls_latest_maximum_budget_and_category_question(self):
        history = [
            "user: My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000.",
            "user: I can increase my budget to ₹80,000.",
        ]
        response = answer_profile_question(
            "What is my name, which product category am I interested in, and what is my latest budget?",
            history,
        )
        self.assertIn("Raghu", response)
        self.assertIn("gaming laptop", response)
        self.assertIn("₹80,000", response)

    def test_recalls_laptop_from_natural_what_laptop_question(self):
        history = ["user: I'm looking for a gaming laptop with a budget of ₹80,000."]
        response = answer_profile_question(
            "Do you remember what laptop I was looking for earlier?",
            history,
        )
        self.assertIn("gaming laptop", response)
        self.assertNotIn("₹", response)

    def test_recommends_relevant_next_steps_from_existing_profile(self):
        from app.services.conversation_memory import build_shopping_onboarding_response

        response, suggestions = build_shopping_onboarding_response(
            "What would you recommend I do next?",
            ["user: My name is Raghu. I'm looking for a gaming laptop with a budget of ₹80,000."],
        )
        self.assertIn("gaming laptop", response)
        self.assertIn("₹80,000", response)
        self.assertTrue(any("gaming laptop" in item["message"] for item in suggestions))



if __name__ == "__main__":
    unittest.main()
