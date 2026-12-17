import unittest
from unittest.mock import Mock, patch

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
    def test_guest_request_ignores_client_supplied_user_id(self, process_message):
        process_message.return_value = {
            "response": "Hello",
            "intent": "greeting",
            "confidence": 0.96,
            "model_version": "rule_v4",
            "guest_token": "g" * 43,
        }

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"user_id": 9876, "message": "Hello", "guest_token": "g" * 43},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["guest_token"], "g" * 43)
        process_message.assert_called_once_with(None, "Hello", guest_token="g" * 43)

    @patch("app.routes.assistant_routes.requests.get")
    @patch("app.routes.assistant_routes.process_user_message")
    def test_authenticated_request_uses_jwt_identity_not_body_user_id(
        self, process_message, auth_profile
    ):
        process_message.return_value = {
            "response": "Your orders",
            "intent": "show_orders",
            "confidence": 0.92,
            "model_version": "rule_v4",
        }
        auth_profile.return_value = Mock(status_code=200)

        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"user_id": 9876, "message": "Show my orders", "guest_token": "x" * 43},
            headers=self.headers("123"),
        )

        self.assertEqual(response.status_code, 200)
        process_message.assert_called_once_with(123, "Show my orders", guest_token=None)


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

    def test_chat_requires_a_non_empty_message(self):
        response = self.client.post(
            "/api/v1/assistant/chat",
            json={"message": "   "},
        )

        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
