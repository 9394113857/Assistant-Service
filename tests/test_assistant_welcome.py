import unittest
from datetime import timedelta
from unittest.mock import Mock, patch

from app import create_app
from flask_jwt_extended import create_access_token


class AssistantWelcomeTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(testing=True)
        self.client = self.app.test_client()

    def auth_headers(self):
        with self.app.app_context():
            token = create_access_token(identity="123")
        return {"Authorization": f"Bearer {token}"}

    def test_guest_gets_public_welcome_without_profile_or_cart_lookup(self):
        with patch("app.routes.assistant_routes._india_greeting", return_value="Good afternoon 🌤"):
            with patch("app.routes.assistant_routes.requests.get") as get_request:
                response = self.client.get("/api/v1/assistant/welcome")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertFalse(payload["authenticated"])
        self.assertEqual(payload["cart_status"], "not_checked")
        self.assertIn("Good afternoon", payload["greeting"])
        self.assertEqual([group["title"] for group in payload["suggestions"]], ["Discover"])
        get_request.assert_not_called()

    @patch("app.routes.assistant_routes._india_greeting", return_value="Good afternoon 🌤")
    @patch("app.routes.assistant_routes._cart_endpoint", return_value="https://cart.example/api/cart/")
    @patch("app.routes.assistant_routes.requests.get")
    def test_authenticated_user_gets_name_and_cart_aware_suggestions(self, get_request, _cart_url, _greeting):
        profile = Mock(status_code=200)
        profile.json.return_value = {
            "user_id": "123",
            "role": "user",
            "email": "maya@example.com",
            "display_name": "Maya",
        }
        cart = Mock(status_code=200)
        cart.json.return_value = [
            {"name": "Laptop", "quantity": 2},
            {"name": "Mouse", "quantity": 1},
        ]
        get_request.side_effect = [profile, cart]

        response = self.client.get(
            "/api/v1/assistant/welcome",
            headers=self.auth_headers(),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["authenticated"])
        self.assertIn("Good afternoon", payload["greeting"])
        self.assertIn("Maya", payload["greeting"])
        self.assertEqual(payload["cart_status"], "has_items")
        self.assertEqual(payload["cart_item_count"], 2)
        self.assertEqual(payload["cart_quantity"], 3)
        self.assertEqual(
            [group["title"] for group in payload["suggestions"]],
            ["Discover", "My shopping", "My orders"],
        )
        self.assertEqual(get_request.call_count, 2)

    @patch("app.routes.assistant_routes._india_greeting", return_value="Good afternoon 🌤")
    @patch("app.routes.assistant_routes._cart_endpoint", return_value="https://cart.example/api/cart/")
    @patch("app.routes.assistant_routes.requests.get")
    def test_authenticated_user_with_empty_cart_gets_neutral_welcome(self, get_request, _cart_url, _greeting):
        profile = Mock(status_code=200)
        profile.json.return_value = {
            "user_id": "123",
            "role": "user",
            "email": "maya@example.com",
            "display_name": "Maya",
        }
        cart = Mock(status_code=200)
        cart.json.return_value = []
        get_request.side_effect = [profile, cart]

        response = self.client.get(
            "/api/v1/assistant/welcome",
            headers=self.auth_headers(),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["cart_status"], "empty")
        self.assertIn("Your cart is empty", payload["greeting"])
        self.assertTrue(payload["authenticated"])

    def test_expired_access_token_gets_guest_welcome_fallback(self):
        with self.app.app_context():
            token = create_access_token(
                identity="123",
                expires_delta=timedelta(seconds=-1),
            )

        response = self.client.get(
            "/api/v1/assistant/welcome",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertFalse(payload["authenticated"])
        self.assertTrue(payload["session_expired"])
        self.assertEqual(payload["cart_status"], "not_checked")
        self.assertEqual([group["title"] for group in payload["suggestions"]], ["Discover"])

    @patch("app.routes.assistant_routes.requests.get")
    def test_revoked_or_unavailable_auth_profile_falls_back_to_guest(self, get_request):
        profile = Mock(status_code=401)
        get_request.return_value = profile

        response = self.client.get(
            "/api/v1/assistant/welcome",
            headers=self.auth_headers(),
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertFalse(payload["authenticated"])
        self.assertTrue(payload["session_expired"])
        self.assertEqual(payload["cart_status"], "not_checked")
        get_request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
