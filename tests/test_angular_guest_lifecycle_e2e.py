"""Run the actual Angular storefront against an isolated local Assistant-Service.

External readiness/auth dependencies are intercepted by a local mock endpoint.
The Assistant-Service chat API and SQLite database remain real and local.
"""
import json
import os
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.support.ui import WebDriverWait
except ImportError as exc:
    raise unittest.SkipTest(
        "Selenium is required only for the dedicated Angular browser E2E workflow."
    ) from exc

from werkzeug.serving import make_server
from flask_jwt_extended import create_access_token


LOGIN_ACCESS_TOKEN = None

from app import create_app
from app.extensions import db
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage


FRONTEND_DIST = Path(os.environ.get("ANGULAR_DIST", "../angular-ecommerce/dist/e-commerce")).resolve()
FRONTEND_PORT = 4200
BACKEND_PORT = 5000


class AngularHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIST), **kwargs)

    def _mock_response(self):
        original_url = self.headers.get("X-Test-Original-Url", "")
        if self.path.startswith("/__mock__/"):
            if self.command == "POST" and original_url.endswith("/login"):
                body = json.dumps({
                    "access_token": LOGIN_ACCESS_TOKEN,
                    "refresh_token": "isolated-e2e-refresh-token",
                    "userId": 7654321,
                    "role": "user"
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
            elif self.command == "DELETE":
                body = b""
                self.send_response(204)
            else:
                body = b"{}"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)
            return True
        return False

    def do_GET(self):
        if self._mock_response():
            return
        requested = (FRONTEND_DIST / self.path.lstrip("/")).resolve()
        if requested.is_file() and FRONTEND_DIST in requested.parents:
            return super().do_GET()
        self.path = "/"
        return super().do_GET()

    def do_POST(self):
        if self._mock_response():
            return
        self.send_error(404)

    def do_DELETE(self):
        if self._mock_response():
            return
        self.send_error(404)

    def log_message(self, *_args):
        pass


class AngularGuestLifecycleE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (FRONTEND_DIST / "index.html").is_file():
            raise RuntimeError(f"Angular build not found: {FRONTEND_DIST}")

        cls.temp_dir = tempfile.TemporaryDirectory(prefix="angular-guest-e2e-")
        database_path = Path(cls.temp_dir.name) / "assistant-e2e.sqlite"
        cls.app = create_app(testing=True, database_url=f"sqlite:///{database_path}")
        cls.app_context = cls.app.app_context()
        cls.app_context.push()
        db.create_all()
        global LOGIN_ACCESS_TOKEN
        LOGIN_ACCESS_TOKEN = create_access_token(
            identity="7654321",
            additional_claims={"role": "user"},
        )

        cls.backend = make_server("127.0.0.1", BACKEND_PORT, cls.app, threaded=True)
        cls.backend_thread = threading.Thread(target=cls.backend.serve_forever, daemon=True)
        cls.backend_thread.start()

        cls.frontend = ThreadingHTTPServer(("127.0.0.1", FRONTEND_PORT), AngularHandler)
        cls.frontend_thread = threading.Thread(target=cls.frontend.serve_forever, daemon=True)
        cls.frontend_thread.start()

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        cls.driver = webdriver.Chrome(options=options)
        cls.driver.set_window_size(1440, 1000)
        cls.driver.set_script_timeout(30)

        # Route only non-local dependencies to the local mock server.
        # The real Angular -> Assistant-Service requests to port 5000 pass through.
        cls.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
              (() => {
                const originalOpen = XMLHttpRequest.prototype.open;
                const originalSend = XMLHttpRequest.prototype.send;
                XMLHttpRequest.prototype.open = function(method, url, ...rest) {
                  const value = String(url);
                  const local = value.startsWith('http://127.0.0.1:4200/') ||
                                value.startsWith('http://127.0.0.1:5000/') ||
                                value.startsWith('/');
                  this.__e2eOriginalUrl = value;
                  this.__e2eMocked = !local;
                  return originalOpen.call(
                    this, method,
                    this.__e2eMocked ? 'http://127.0.0.1:4200/__mock__/dependency' : url,
                    ...rest
                  );
                };
                XMLHttpRequest.prototype.send = function(body) {
                  if (this.__e2eMocked) {
                    this.setRequestHeader('X-Test-Original-Url', this.__e2eOriginalUrl);
                  }
                  return originalSend.call(this, body);
                };
              })();
            """
        })
        cls.driver.get(f"http://127.0.0.1:{FRONTEND_PORT}/")
        cls.wait = WebDriverWait(cls.driver, 30)
        cls.wait.until(lambda d: d.find_element("css selector", ".chat-launcher").is_displayed())
        cls.wait.until(lambda d: "Getting E-COMM ready" not in d.find_element("tag name", "body").text)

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

    def open_chat(self):
        launcher = self.wait.until(lambda d: d.find_element("css selector", ".chat-launcher"))
        if not self.driver.find_elements("css selector", ".chat-window"):
            # Verify the launcher is actually the topmost hit target. Do not
            # bypass an overlapping storefront control with a JavaScript click.
            self.wait.until(lambda d: d.execute_script("""
                const button = document.querySelector('.chat-launcher');
                if (!button) return false;
                const rect = button.getBoundingClientRect();
                const target = document.elementFromPoint(
                    rect.left + rect.width / 2,
                    rect.top + rect.height / 2
                );
                return target === button || button.contains(target);
            """))
            launcher.click()
        self.wait.until(lambda d: d.find_element("css selector", ".chat-window").is_displayed())

    def send_chat(self, message):
        self.open_chat()
        field = self.wait.until(lambda d: d.find_element("css selector", "input[aria-label='Message the shopping assistant']"))
        field.clear()
        field.send_keys(message)
        self.driver.find_element("css selector", ".send-button").click()
        self.wait.until(lambda d: len(d.find_elements("css selector", ".assistant-row .message-bubble")) > 0)
        self.wait.until(lambda d: not d.find_elements("css selector", ".typing-indicator"))
        return self.driver.execute_script("return localStorage.getItem('assistant_guest_token')")

    def test_actual_angular_guest_refresh_login_logout_new_guest_lifecycle(self):
        first_token = self.send_chat("Hello from the real Angular storefront")
        self.assertRegex(first_token or "", r"^[A-Za-z0-9_-]{32,128}$")

        second_token = self.send_chat("Continue my guest conversation")
        self.assertEqual(second_token, first_token)

        self.driver.refresh()
        self.wait.until(lambda d: d.find_element("css selector", ".chat-launcher").is_displayed())
        reloaded_token = self.send_chat("Continue after refreshing the real storefront")
        self.assertEqual(reloaded_token, first_token)

        # Reload once more to return to the welcome panel, where the real app exposes login.
        self.driver.refresh()
        self.wait.until(lambda d: d.find_element("css selector", ".chat-launcher").is_displayed())
        self.open_chat()
        self.driver.find_element("xpath", "//button[contains(., 'Log in to your account')]").click()
        self.wait.until(lambda d: d.find_element("id", "chat-login-email").is_displayed())
        self.driver.find_element("id", "chat-login-email").send_keys("e2e@example.invalid")
        self.driver.find_element("id", "chat-login-password").send_keys("isolated-test-password")
        self.driver.find_element("css selector", ".chat-login-panel button[type='submit']").click()
        self.wait.until(lambda d: not d.find_elements("css selector", ".chat-login-panel"))
        self.wait.until(lambda d: self.driver.execute_script("return localStorage.getItem('token')") == LOGIN_ACCESS_TOKEN)
        self.assertIsNone(self.driver.execute_script("return localStorage.getItem('assistant_guest_token')"))
        self.assertEqual(
            self.driver.execute_script("return localStorage.getItem('token')"),
            "isolated-e2e-account-token"
        )

        self.driver.find_element("xpath", "//button[contains(., 'Log out')]").click()
        self.wait.until(lambda d: self.driver.execute_script("return localStorage.getItem('token')") is None)
        self.assertIsNone(self.driver.execute_script("return localStorage.getItem('assistant_guest_token')"))

        fresh_guest_token = self.send_chat("I am a new guest after logout")
        self.assertRegex(fresh_guest_token or "", r"^[A-Za-z0-9_-]{32,128}$")
        self.assertNotEqual(fresh_guest_token, first_token)

        with self.app.app_context():
            sessions = ChatSession.query.order_by(ChatSession.id).all()
            hashes = {row.guest_token_hash for row in sessions}
            import hashlib
            self.assertIn(hashlib.sha256(first_token.encode()).hexdigest(), hashes)
            self.assertIn(hashlib.sha256(fresh_guest_token.encode()).hexdigest(), hashes)
            self.assertEqual(len(sessions), 2)
            self.assertTrue(all(row.user_id is None for row in sessions))
            self.assertGreaterEqual(ChatMessage.query.count(), 8)
            for row in sessions:
                self.assertNotIn(first_token, row.guest_token_hash or "")
                self.assertNotIn(fresh_guest_token, row.guest_token_hash or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
