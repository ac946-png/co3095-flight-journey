# Story #2 (login) - black-box specification tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestLoginSpecification(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)
        self.now = datetime(2026, 12, 21, 12, 0, 0)

        user = User("", "Alice", "Smith", "alice@example.com", "")
        self.auth.register_user(user, "Pass1234", "15-06-2005", today=self.today)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_users(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _save_users(self, users):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)

    # Equivalence partitioning - valid login ignores email case and extra spaces
    def test_ep_valid_login_case_insensitive(self):
        result = self.auth.login("  ALICE@Example.COM ", "Pass1234", now=self.now)

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0001")
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertNotIn("password_hash", result["user"])
        self.assertNotIn("password_salt", result["user"])

    # Equivalence partitioning - blank or missing email/password fails
    def test_ep_blank_or_missing_credentials_rejected(self):
        for email, password in [
            ("", "Pass1234"),
            ("   ", "Pass1234"),
            (None, "Pass1234"),
            ("alice@example.com", ""),
            ("alice@example.com", None),
        ]:
            with self.subTest(email=email, password=password):
                result = self.auth.login(email, password, now=self.now)
                self.assertFalse(result["success"])
                self.assertIn("required", result["error"].lower())

    # Equivalence partitioning - unknown email returns its own error
    def test_ep_unknown_email_rejected(self):
        result = self.auth.login("nobody@example.com", "Pass1234", now=self.now)

        self.assertFalse(result["success"])
        self.assertIn("no account", result["error"].lower())

    # Equivalence partitioning - wrong attempts count up and reset on valid login
    def test_ep_wrong_password_tracks_attempts_and_resets_on_success(self):
        first = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        second = self.auth.login("alice@example.com", "Wrong123", now=self.now)

        self.assertFalse(first["success"])
        self.assertIn("2 attempt(s) remaining", first["error"])
        self.assertFalse(second["success"])
        self.assertIn("1 attempt(s) remaining", second["error"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 2)
        self.assertIsNone(self._load_users()[0]["locked_until"])

        ok = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(ok["success"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 0)

    # Boundary value - fails 1 and 2 stay unlocked, fail 3 locks for 15 minutes
    def test_bva_lockout_attempt_count(self):
        fail1 = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        fail2 = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        fail3 = self.auth.login("alice@example.com", "Wrong123", now=self.now)

        self.assertFalse(fail1["success"])
        self.assertFalse(fail2["success"])
        self.assertFalse(fail3["success"])
        self.assertIn("locked for 15 minutes", fail3["error"].lower())

        saved = self._load_users()[0]
        self.assertEqual(saved["failed_attempts"], 3)
        self.assertEqual(
            saved["locked_until"],
            (self.now + timedelta(minutes=15)).isoformat(),
        )

    # Boundary value - still locked at 14m59s, unlocked at exactly 15m00s
    def test_bva_lockout_expiry_time(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        just_before = self.now + timedelta(minutes=14, seconds=59)
        blocked = self.auth.login("alice@example.com", "Pass1234", now=just_before)
        self.assertFalse(blocked["success"])
        self.assertIn("locked", blocked["error"].lower())

        at_expiry = self.now + timedelta(minutes=15)
        allowed = self.auth.login("alice@example.com", "Pass1234", now=at_expiry)
        self.assertTrue(allowed["success"])

        saved = self._load_users()[0]
        self.assertEqual(saved["failed_attempts"], 0)
        self.assertIsNone(saved["locked_until"])

    # Equivalence partitioning - locked and unknown accounts show different errors
    def test_ep_locked_and_unknown_messages_differ(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        locked = self.auth.login(
            "alice@example.com",
            "Pass1234",
            now=self.now + timedelta(minutes=5),
        )
        unknown = self.auth.login(
            "unknown@example.com",
            "Pass1234",
            now=self.now + timedelta(minutes=5),
        )
        self.assertNotEqual(locked["error"], unknown["error"])

    # Equivalence partitioning - wrong password after lock expires starts fresh at 1
    def test_ep_wrong_password_after_lock_expires_restarts_count(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        after_expiry = self.now + timedelta(minutes=15)
        result = self.auth.login("alice@example.com", "Wrong123", now=after_expiry)
        self.assertFalse(result["success"])
        self.assertIn("2 attempt(s) remaining", result["error"])

        saved = self._load_users()[0]
        self.assertEqual(saved["failed_attempts"], 1)
        self.assertIsNone(saved["locked_until"])

    # Equivalence partitioning - missing salt or hash fails cleanly
    def test_ep_corrupted_credentials_rejected(self):
        users = self._load_users()
        users[0]["password_salt"] = ""
        self._save_users(users)

        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("corrupted", result["error"].lower())

    # Equivalence partitioning - broken JSON or non-list file fails safely
    def test_ep_invalid_json_store_rejected(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")
        corrupt = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(corrupt["success"])
        self.assertIn("invalid json", corrupt["error"].lower())

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        wrong_shape = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(wrong_shape["success"])
        self.assertIn("format is invalid", wrong_shape["error"].lower())


if __name__ == "__main__":
    unittest.main()