import unittest
from unittest.mock import MagicMock, patch

from flask import Flask

from app.services.assistant_orchestrator import (
    GUEST_TOKEN_PATTERN,
    _resolve_guest_token,
    hash_guest_token,
    process_user_message,
)


class GuestChatSessionIsolationTests(unittest.TestCase):
    def _run_guest(self, token):
        session = MagicMock(id=101)
        with (
            patch("app.services.assistant_orchestrator.ChatSession") as chat_session,
            patch("app.services.assistant_orchestrator.ChatMessage"),
            patch("app.services.assistant_orchestrator.AssistantTrainingLog"),
            patch("app.services.assistant_orchestrator.db") as mock_db,
            patch("app.services.assistant_orchestrator.resolve_followup", side_effect=lambda message, context: message),
            patch("app.services.assistant_orchestrator.detect_intent_with_source", return_value=("unknown", 0.2, "rule_v4", "rule")),
            patch("app.services.assistant_orchestrator.get_intent_handler") as handler_factory,
            patch("app.services.assistant_orchestrator.get_chat_product_cards", return_value=([], [])),
        ):
            chat_session.query.filter_by.return_value.order_by.return_value.first.return_value = session
            handler_factory.return_value.handle.return_value = "I can help with products, orders, or recommendations."
            result = process_user_message(None, "Hello", guest_token=token)
            filter_args = chat_session.query.filter_by.call_args.kwargs
            mock_db.session.commit.assert_called()
        return result, filter_args

    def test_guest_tokens_are_hashed_before_session_lookup(self):
        token = "a" * 43
        result, filters = self._run_guest(token)

        self.assertIsNone(filters["user_id"])
        self.assertEqual(filters["guest_token_hash"], hash_guest_token(token))
        self.assertNotEqual(filters["guest_token_hash"], token)
        self.assertEqual(result["guest_token"], token)

    def test_different_guest_tokens_select_different_session_keys(self):
        _, first_filters = self._run_guest("a" * 43)
        _, second_filters = self._run_guest("b" * 43)

        self.assertNotEqual(
            first_filters["guest_token_hash"],
            second_filters["guest_token_hash"],
        )

    def test_token_format_accepts_url_safe_opaque_tokens(self):
        self.assertTrue(GUEST_TOKEN_PATTERN.fullmatch("A_b-9" * 9))
        self.assertFalse(GUEST_TOKEN_PATTERN.fullmatch("short"))
        self.assertFalse(GUEST_TOKEN_PATTERN.fullmatch("token with spaces"))

    def test_guest_token_is_read_from_chat_request_body(self):
        token = "browser-token-" + "z" * 32
        app = Flask(__name__)
        with app.test_request_context(
            "/api/v1/assistant/chat",
            method="POST",
            json={"message": "Hello", "guest_token": token},
        ):
            self.assertEqual(_resolve_guest_token(None), token)

    def test_authenticated_sessions_do_not_use_guest_token_hash(self):
        with (
            patch("app.services.assistant_orchestrator.ChatSession") as chat_session,
            patch("app.services.assistant_orchestrator.ChatMessage"),
            patch("app.services.assistant_orchestrator.AssistantTrainingLog"),
            patch("app.services.assistant_orchestrator.db"),
            patch("app.services.assistant_orchestrator.resolve_followup", side_effect=lambda message, context: message),
            patch("app.services.assistant_orchestrator.detect_intent_with_source", return_value=("unknown", 0.2, "rule_v4", "rule")),
            patch("app.services.assistant_orchestrator.get_intent_handler") as handler_factory,
            patch("app.services.assistant_orchestrator.get_chat_product_cards", return_value=([], [])),
        ):
            chat_session.query.filter_by.return_value.order_by.return_value.first.return_value = MagicMock(id=202)
            handler_factory.return_value.handle.return_value = "Hello"
            process_user_message(42, "Hello", guest_token="x" * 43)

            chat_session.query.filter_by.assert_called_once_with(user_id=42)


if __name__ == "__main__":
    unittest.main()
