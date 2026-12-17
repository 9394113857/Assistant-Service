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



class GuestChatSessionDatabaseIntegrationTests(unittest.TestCase):
    """Exercise guest session lookup against a real isolated SQLite database."""

    def setUp(self):
        from app import create_app
        from app.extensions import db

        self.db = db
        self.app = create_app(testing=True)
        self.app_context = self.app.app_context()
        self.app_context.push()
        self.db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        self.db.session.remove()
        self.db.drop_all()
        self.app_context.pop()

        # create_app() attaches a TimedRotatingFileHandler to the shared
        # Flask application logger. Close it after this integration test so
        # the test runner does not retain an open assistant.log descriptor.
        from logging.handlers import TimedRotatingFileHandler

        for handler in list(self.app.logger.handlers):
            if isinstance(handler, TimedRotatingFileHandler):
                self.app.logger.removeHandler(handler)
                handler.flush()
                handler.close()

    def _send_guest_message(self, token, message):
        with (
            patch(
                "app.services.assistant_orchestrator.resolve_followup",
                side_effect=lambda text, context: text,
            ),
            patch(
                "app.services.assistant_orchestrator.detect_intent_with_source",
                return_value=("unknown", 0.2, "rule_v4", "rule"),
            ),
            patch("app.services.assistant_orchestrator.get_intent_handler") as handler_factory,
            patch(
                "app.services.assistant_orchestrator.get_chat_product_cards",
                return_value=([], []),
            ),
        ):
            handler_factory.return_value.handle.return_value = "General shopping help."
            response = self.client.post(
                "/api/v1/assistant/chat",
                json={"message": message, "guest_token": token},
            )
            self.assertEqual(response.status_code, 200)
            return response.get_json()

    def test_same_guest_token_reuses_session_and_different_tokens_are_isolated(self):
        from app.models.chat_session import ChatSession
        from app.models.chat_message import ChatMessage

        first_token = "a" * 64
        second_token = "b" * 64

        first_response = self._send_guest_message(first_token, "First guest message")
        same_guest_response = self._send_guest_message(first_token, "Continue first guest")
        second_response = self._send_guest_message(second_token, "Second guest message")

        first_session = ChatSession.query.filter_by(
            guest_token_hash=hash_guest_token(first_token)
        ).one()
        second_session = ChatSession.query.filter_by(
            guest_token_hash=hash_guest_token(second_token)
        ).one()

        self.assertEqual(first_response["guest_token"], first_token)
        self.assertEqual(same_guest_response["guest_token"], first_token)
        self.assertEqual(second_response["guest_token"], second_token)
        self.assertNotEqual(first_session.id, second_session.id)
        self.assertEqual(
            ChatMessage.query.filter_by(session_id=first_session.id).count(),
            4,
        )
        self.assertEqual(
            ChatMessage.query.filter_by(session_id=second_session.id).count(),
            2,
        )
        self.assertNotIn(first_token, first_session.guest_token_hash)
        self.assertNotIn(second_token, second_session.guest_token_hash)


if __name__ == "__main__":
    unittest.main()
