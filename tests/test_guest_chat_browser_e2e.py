"""Browser-to-local-Assistant-Service guest identity smoke test.

Runs a real headless Chrome browser against an isolated Flask + SQLite instance.
No production URL, account, credential, or database is used.
"""
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


from app import create_app
from app.extensions import db
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage


FRONTEND_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Guest chat E2E harness</title></head>
<body><main id="result">ready</main></body></html>"""


class FrontendHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = FRONTEND_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class GuestChatBrowserE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Selenium is installed only in the dedicated browser-E2E workflow.
        # Keep imports lazy so the ordinary backend unit-test job can discover
        # this module without requiring browser-test dependencies.
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.support.ui import WebDriverWait
        except ImportError as exc:
            raise unittest.SkipTest(
                "Selenium is required only for the dedicated browser-E2E workflow."
            ) from exc

        cls.temp_dir = tempfile.TemporaryDirectory(prefix="guest-chat-e2e-")
        cls.database_path = os.path.join(cls.temp_dir.name, "guest-chat.sqlite")
        os.environ["AUTH_SERVICE_URL"] = "http://127.0.0.1:9"
        cls.app = create_app(
            testing=True,
            database_url=f"sqlite:///{cls.database_path}",
        )
        cls.app_context = cls.app.app_context()
        cls.app_context.push()
        db.create_all()

        cls.backend = make_server(cls.app, 5000)
        cls.backend_thread = threading.Thread(target=cls.backend.serve_forever, daemon=True)
        cls.backend_thread.start()

        cls.frontend = ThreadingHTTPServer(("127.0.0.1", 4200), FrontendHandler)
        cls.frontend_thread = threading.Thread(target=cls.frontend.serve_forever, daemon=True)
        cls.frontend_thread.start()

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        cls.driver = webdriver.Chrome(options=options)
        cls.driver.set_script_timeout(30)
        cls.driver.get("http://127.0.0.1:4200/")
        WebDriverWait(cls.driver, 10).until(
            lambda browser: browser.find_element("id", "result").text == "ready"
        )

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "driver", None):
            cls.driver.quit()
        if getattr(cls, "frontend", None):
            cls.frontend.shutdown()
            cls.frontend.server_close()
        if getattr(cls, "backend", None):
            cls.backend.shutdown()
            cls.backend.server_close()
        if getattr(cls, "app_context", None):
            db.session.remove()
            db.drop_all()
            cls.app_context.pop()
        if getattr(cls, "temp_dir", None):
            cls.temp_dir.cleanup()

    def browser_send(self, message):
        return self.driver.execute_async_script(
            """
            const done = arguments[arguments.length - 1];
            const message = arguments[0];
            const key = 'assistant_guest_token';
            let token = localStorage.getItem(key);
            if (!token || !/^[A-Za-z0-9_-]{32,128}$/.test(token)) {
              const bytes = new Uint8Array(32);
              crypto.getRandomValues(bytes);
              token = Array.from(bytes, value => value.toString(16).padStart(2, '0')).join('');
              localStorage.setItem(key, token);
            }
            fetch('http://127.0.0.1:5000/api/v1/assistant/chat', {
              method: 'POST',
              headers: {'Content-Type': 'application/json'},
              body: JSON.stringify({message, guest_token: token})
            }).then(async response => {
              const payload = await response.json();
              if (!response.ok) throw new Error('HTTP ' + response.status);
              if (payload.guest_token !== token) throw new Error('Backend token mismatch');
              done({token, payload});
            }).catch(error => done({error: String(error)}));
            """,
            message,
        )

    def test_browser_keeps_guest_session_across_messages_and_reload_then_rotates(self):
        first = self.browser_send("Hello from browser")
        self.assertNotIn("error", first, first)
        original_token = first["token"]
        self.assertEqual(len(original_token), 64)

        second = self.browser_send("Continue my guest conversation")
        self.assertEqual(second["token"], original_token)

        self.driver.refresh()
        reloaded = self.browser_send("Continue after browser refresh")
        self.assertEqual(reloaded["token"], original_token)

        self.driver.execute_script("localStorage.removeItem('assistant_guest_token')")
        fresh_guest = self.browser_send("Start a fresh guest conversation")
        self.assertNotEqual(fresh_guest["token"], original_token)

        with self.app.app_context():
            sessions = ChatSession.query.order_by(ChatSession.id).all()
            self.assertEqual(len(sessions), 2)
            original_session = next(
                row for row in sessions
                if row.guest_token_hash == __import__("hashlib").sha256(
                    original_token.encode("utf-8")
                ).hexdigest()
            )
            fresh_session = next(
                row for row in sessions
                if row.guest_token_hash == __import__("hashlib").sha256(
                    fresh_guest["token"].encode("utf-8")
                ).hexdigest()
            )
            self.assertNotEqual(original_session.id, fresh_session.id)
            self.assertEqual(
                ChatMessage.query.filter_by(session_id=original_session.id).count(),
                6,
            )
            self.assertEqual(
                ChatMessage.query.filter_by(session_id=fresh_session.id).count(),
                2,
            )
            self.assertNotIn(original_token, original_session.guest_token_hash)
            self.assertNotIn(fresh_guest["token"], fresh_session.guest_token_hash)


def make_server(app, port):
    from werkzeug.serving import make_server as werkzeug_make_server
    return werkzeug_make_server("127.0.0.1", port, app, threaded=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
