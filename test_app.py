import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app, db, initialize


class KudosTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = create_app(dict(TESTING=True, SECRET_KEY=secrets.token_hex(),
                                   DATABASE=str(Path(temp.name) / "test.sqlite")))
        self.app.logger.disabled = True
        self.client = self.app.test_client()
        self.password = secrets.token_urlsafe()
        with self.app.app_context():
            initialize(self.password)
        self.client.get("/login")

    def post(self, url, **fields):
        with self.client.session_transaction() as session:
            fields["csrf"] = session["csrf"]
        return self.client.post(url, data=fields)

    def login(self, name="sky"):
        result = self.post("/login", username=name, password=self.password)
        self.assertEqual(result.status_code, 303)

    def send(self, text="Excellent handover", recipient="2", status=303):
        result = self.post("/kudos", recipient_id=recipient, message=text)
        self.assertEqual(result.status_code, status)

    def test_login_csrf_logout(self):
        self.assertEqual(self.client.get("/").status_code, 303)
        self.assertEqual(self.client.post("/login").status_code, 403)
        self.assertEqual(self.post("/login", username="sky", password="wrong").status_code, 401)
        self.login()
        self.assertEqual(self.client.post("/kudos").status_code, 403)
        self.assertIn(b"Fern Rowe", self.client.get("/").data)
        self.post("/logout")
        self.assertEqual(self.client.get("/").location, "/login")

    def test_bad_inputs(self):
        self.login()
        for recipient in ["1", "0", "111", "", "1;3"]:
            self.send(recipient=recipient, status=400)
        for text in ["  ", "x" * 501]:
            self.send(text, status=400)
        self.send("x" * 500)
        self.assertEqual(self.client.get("/?before=-1").status_code, 400)

    def test_visibility_and_escaping(self):
        self.login()
        self.send("<strong>Thanks</strong>")
        self.login("fern")
        response = self.client.get("/")
        self.assertIn(b"&lt;strong&gt;Thanks", response.data)
        self.assertNotIn(b"<strong>Thanks", response.data)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/moderation").status_code, 403)
        self.assertEqual(self.post("/moderation/1", action="hide", reason="spam").status_code, 403)

    def test_limits_and_cursor(self):
        self.login()
        for minute in range(3):
            with patch("app.time", return_value=1_900_000_000 + minute * 61):
                for index in range(5):
                    self.send(f"Thanks {index} day {minute}")
                self.send(f"THANKS   1 day {minute}", status=409)
                self.send("too many", status=429)
        page = self.client.get("/").data
        self.assertIn(b"?before=6", page)
        self.assertIn(b"Thanks 4 day 2", page)
        self.assertNotIn(b"Thanks 4 day 0", page)
        self.assertIn(b"Thanks 4 day 0", self.client.get("/?before=6").data)

    def test_moderation_and_audit(self):
        self.login()
        self.send()
        self.login("wren")

        def act(action, status=303, reason="Review", confirm=""):
            response = self.post("/moderation/1", action=action, reason=reason, confirm=confirm)
            self.assertEqual(response.status_code, status)

        act("hide", 400, reason="")
        act("hide")
        act("hide", 409)
        self.assertIn(b"Excellent handover", self.client.get("/moderation").data)
        self.login("fern")
        self.assertNotIn(b"Excellent handover", self.client.get("/").data)
        self.login("wren")
        act("restore")
        self.assertIn(b"Excellent handover", self.client.get("/").data)
        act("delete", 400)
        act("delete", confirm="yes")
        act("hide", 404)
        self.assertNotIn(b"Excellent handover", self.client.get("/moderation").data)
        with self.app.app_context():
            history = db().execute("SELECT action,actor_id FROM moderation ORDER BY id")
            self.assertEqual([tuple(row) for row in history],
                             [("hide", 3), ("restore", 3), ("delete", 3)])


if __name__ == "__main__":
    unittest.main()
