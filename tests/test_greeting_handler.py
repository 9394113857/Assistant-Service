import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import Mock, patch
from flask import Flask

from app.intents.greeting_handler import GreetingHandler, _india_greeting


class GreetingHandlerTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)

    def test_india_time_greeting_covers_all_four_periods(self):
        zone = ZoneInfo("Asia/Kolkata")
        self.assertIn("Good morning", _india_greeting(datetime(2026, 12, 31, 9, 0, tzinfo=zone)))
        self.assertIn("Good afternoon", _india_greeting(datetime(2026, 12, 31, 13, 0, tzinfo=zone)))
        self.assertIn("Good evening", _india_greeting(datetime(2026, 12, 31, 18, 0, tzinfo=zone)))
        self.assertIn("Good night", _india_greeting(datetime(2026, 12, 31, 22, 0, tzinfo=zone)))
        self.assertIn("Good night", _india_greeting(datetime(2026, 12, 31, 3, 0, tzinfo=zone)))

    @patch("app.intents.greeting_handler._india_greeting", return_value="Good afternoon 🌤")
    @patch("app.intents.greeting_handler.requests.get")
    def test_authenticated_greeting_uses_customer_display_name(self, get_profile, _time):
        profile = Mock(status_code=200)
        profile.json.return_value = {"role": "user", "display_name": "Testuser"}
        get_profile.return_value = profile
        with self.app.test_request_context("/chat", headers={"Authorization": "Bearer test-token"}):
            result = GreetingHandler().handle(123, "hi")
        self.assertIn("Good afternoon", result)
        self.assertIn("Testuser", result)
        get_profile.assert_called_once()

    @patch("app.intents.greeting_handler._india_greeting", return_value="Good night 🌙")
    def test_guest_greeting_uses_india_time_without_customer_name(self, _time):
        with self.app.test_request_context("/chat"):
            result = GreetingHandler().handle(None, "hello")
        self.assertIn("Good night", result)
        self.assertNotIn("None", result)


if __name__ == "__main__":
    unittest.main()
