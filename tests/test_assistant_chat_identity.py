import unittest
from unittest.mock import ANY, Mock, patch
from uuid import UUID

import requests

from app import create_app
from flask_jwt_extended import create_access_token


class AssistantChatIdentityTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.client = self.app.test_client()

    def headers(self, identity):
        with self.app.app_context():
            token = create_access_token(identity=identity)
        return {"Authorization": f"Bearer {token}"}

    @patch("app.routes.assistant_routes.process_user_message")
    def test_guest_request_ignores_client_supplied_user_id_and_gets_conversation_id(self, process_message):
        process_message.return_value = {
            "response": "Hello",
            "intent": "greeting",
            "confidence": 0.96,
            "model_version": "rule_v4",
        }

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"user_id": 9876, "message": "Hello"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        UUID(payload["conversation_id"])
        process_message.assert_called_once_with(None, "Hello", payload["conversation_id"])

    @patch("app.routes.assistant_routes.process_user_message")
    def test_guest_conversation_id_is_forwarded_to_session_scoping(self, process_message):
        process_message.return_value = {"response": "Hello"}
        conversation_id = "123e4567-e89b-42d3-a456-426614174000"

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "Hello", "conversation_id": conversation_id},
        )

        self.assertEqual(response.status_code, 200)
        process_message.assert_called_once_with(None, "Hello", conversation_id)
        self.assertEqual(response.get_json()["conversation_id"], conversation_id)

    def test_invalid_conversation_id_is_rejected(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "Hello", "conversation_id": "not-a-uuid"},
        )

        self.assertEqual(response.status_code, 400)

    @patch("app.routes.assistant_routes.requests.get")
    @patch("app.routes.assistant_routes.process_user_message")
    def test_authenticated_request_uses_jwt_identity_and_conversation_id(
        self, process_message, auth_profile
    ):
        process_message.return_value = {
            "response": "Your orders",
            "intent": "show_orders",
            "confidence": 0.92,
            "model_version": "rule_v4",
        }
        auth_profile.return_value = Mock(status_code=200)
        conversation_id = "123e4567-e89b-42d3-a456-426614174001"

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={
                "user_id": 9876,
                "message": "Show my orders",
                "conversation_id": conversation_id,
            },
            headers=self.headers("123"),
        )

        self.assertEqual(response.status_code, 200)
        process_message.assert_called_once_with(123, "Show my orders", conversation_id)

    @patch("app.routes.assistant_routes.requests.get")
    @patch("app.routes.assistant_routes.process_user_message")
    def test_revoked_session_is_rejected_before_chat_processing(
        self, process_message, auth_profile
    ):
        auth_profile.return_value = Mock(status_code=401)

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "Show my orders"},
            headers=self.headers("123"),
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["code"], "SESSION_EXPIRED")
        process_message.assert_not_called()

    @patch("app.routes.assistant_routes.requests.get")
    @patch("app.routes.assistant_routes.process_user_message")
    def test_auth_service_outage_fails_closed(
        self, process_message, auth_profile
    ):
        auth_profile.side_effect = requests.RequestException("network unavailable")

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "Show my orders"},
            headers=self.headers("123"),
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["code"], "AUTH_SERVICE_UNAVAILABLE")
        process_message.assert_not_called()

    def test_authenticated_request_rejects_non_numeric_jwt_identity(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "Show my orders"},
            headers=self.headers("not-a-user-id"),
        )

        self.assertEqual(response.status_code, 401)

    def test_invalid_bearer_token_is_rejected(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "Hello"},
            headers={"Authorization": "Bearer invalid-token"},
        )

        self.assertIn(response.status_code, (401, 422))

    def test_chat_rejects_non_object_json_body(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            json=["not", "an", "object"],
        )
        self.assertEqual(response.status_code, 400)

    def test_chat_requires_a_non_empty_message(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "   "},
        )

        self.assertEqual(response.status_code, 400)


    @patch("app.routes.assistant_routes.process_user_message")
    def test_unexpected_chat_processing_failure_returns_retryable_service_error(self, process_message):
        process_message.side_effect = RuntimeError("internal database detail")

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "What is my budget?"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["code"], "CHAT_PROCESSING_FAILED")
        self.assertTrue(response.get_json()["retryable"])
        self.assertNotIn("internal database detail", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
