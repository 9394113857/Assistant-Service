import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services.assistant_orchestrator import process_user_message


class CurrentTurnProfileRecallTests(unittest.TestCase):
    def test_budget_increase_in_current_turn_is_used_for_profile_recall(self):
        prior_messages = [
            SimpleNamespace(
                role="user",
                message=(
                    "Hi! My name is Raghu. I'm looking for a gaming laptop "
                    "with a budget of ₹60,000."
                ),
            ),
            SimpleNamespace(
                role="assistant",
                message="Your budget is ₹60,000. I can help find gaming laptops.",
            ),
        ]
        query_mock = Mock()
        query_mock.filter_by.return_value = query_mock
        query_mock.order_by.return_value = query_mock
        query_mock.limit.return_value = query_mock
        query_mock.all.return_value = prior_messages
        fake_session = SimpleNamespace(id=44, title="Gaming laptop shopping", updated_at=None)
        db_session = Mock()

        class FakeChatMessage:
            id = Mock()
            query = query_mock

            def __init__(self, **values):
                self.__dict__.update(values)

        with (
            patch("app.services.assistant_orchestrator._resolve_chat_session", return_value=fake_session),
            patch("app.services.assistant_orchestrator.ChatMessage", FakeChatMessage),
            patch("app.services.assistant_orchestrator.db", SimpleNamespace(session=db_session)),
            patch("app.services.assistant_orchestrator.detect_intent_with_source",
                  return_value=("unknown", 0.1, "test", "rule")),
            patch("app.services.assistant_orchestrator.resolve_followup", side_effect=lambda message, _history: message),
            patch("app.services.assistant_orchestrator.get_chat_product_cards", return_value=([], [])),
            patch("app.services.assistant_orchestrator.AssistantTrainingLog"),
        ):
            result = process_user_message(
                None,
                (
                    "I can increase my budget to ₹80,000. Do you remember my name, "
                    "which laptop I was looking for, and my latest budget?"
                ),
                conversation_id="123e4567-e89b-42d3-a456-426614174000",
            )

        self.assertIn("Raghu", result["response"])
        self.assertIn("gaming laptop", result["response"])
        self.assertIn("₹80,000", result["response"])
        self.assertNotIn("₹60,000", result["response"])

    def test_profile_recall_does_not_replace_latest_budget_with_older_value(self):
        from app.services.conversation_memory import answer_profile_question

        history = [
            "user: My name is Raghu. I'm looking for a gaming laptop with a budget of ₹60,000.",
            "assistant: I will remember your budget.",
            "user: I can increase my budget to ₹80,000.",
        ]
        response = answer_profile_question(
            "What is my name, which laptop was I looking for, and what is my latest budget?",
            history,
        )

        self.assertIn("Raghu", response)
        self.assertIn("gaming laptop", response)
        self.assertIn("₹80,000", response)
        self.assertNotIn("₹60,000", response)


if __name__ == "__main__":
    unittest.main()
