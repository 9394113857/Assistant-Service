import unittest

from app.services.conversation_memory import (
    answer_profile_question,
    extract_conversation_profile,
)


class ConversationMemoryTests(unittest.TestCase):
    def test_extracts_name_and_budget_from_separate_user_turns(self):
        history = [
            "user: Hi, my name is Rahul. I'm looking for a gaming laptop.",
            "assistant: Here are some laptops.",
            "user: My budget is ₹80,000.",
            "assistant: Here are matching products.",
        ]
        self.assertEqual(
            extract_conversation_profile(history),
            {"name": "Rahul", "budget": "₹80,000"},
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

    def test_ignores_assistant_generated_profile_claims(self):
        self.assertEqual(
            extract_conversation_profile([
                "assistant: Your name is Rahul and your budget is ₹80,000.",
            ]),
            {},
        )


if __name__ == "__main__":
    unittest.main()
