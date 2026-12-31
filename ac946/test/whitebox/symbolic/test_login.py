# Story #2 (login) - symbolic execution path tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestLoginSymbolic(unittest.TestCase):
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

    # Symbolic (Path 1) - blank email or password
    def test_path_p1_missing_credentials(self):
        result = self.auth.login("", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Email and password are required.")

    # Symbolic (Path 2) - users.json has broken JSON
    def test_path_p2_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store contains invalid JSON.")

    # Symbolic (Path 3) - users.json isn't a list
    def test_path_p3_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store format is invalid.")

    # Symbolic (Path 4) - email isn't in users.json
    def test_path_p4_unknown_email(self):
        result = self.auth.login("nobody@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "No account found with that email.")

    # Symbolic (Path 5) - account is locked and time hasn't reached locked_until
    def test_path_p5_account_currently_locked(self):
        users = self._load_users()
        users[0]["locked_until"] = (self.now + timedelta(minutes=5)).isoformat()
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Account is locked due to too many failed attempts. Please try again later.",
        )

    # Symbolic (Path 6) - missing salt or hash on the user record
    def test_path_p6_corrupted_credentials(self):
        users = self._load_users()
        users[0]["password_hash"] = ""
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Account credentials are invalid or corrupted.")

    # Symbolic (Path 7) - wrong password, still under 3 failed attempts
    def test_path_p7_wrong_password_under_limit(self):
        result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Incorrect password. 2 attempt(s) remaining before lockout.",
        )

    # Symbolic (Path 8) - 3rd wrong password triggers the 15-minute lockout
    def test_path_p8_wrong_password_locks_account(self):
        users = self._load_users()
        users[0]["failed_attempts"] = 2
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Account locked for 15 minutes after 3 failed attempts.",
        )

    # Symbolic (Path 9) - lock expired, wrong password resets count then records fail 1
    def test_path_p9_expired_lock_then_wrong_password(self):
        users = self._load_users()
        users[0]["failed_attempts"] = 3
        users[0]["locked_until"] = self.now.isoformat()
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 1)

    # Symbolic (Path 10) - lock expired, right password clears lock and logs in
    def test_path_p10_expired_lock_then_success(self):
        users = self._load_users()
        users[0]["failed_attempts"] = 3
        users[0]["locked_until"] = self.now.isoformat()
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertIsNone(self._load_users()[0]["locked_until"])

    # Symbolic (Path 11) - unlocked, 0 fails, right password skips extra save
    def test_path_p11_clean_success(self):
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["email"], "alice@example.com")

    # Symbolic (Path 12) - previous failed attempts get cleared on valid login
    def test_path_p12_success_resets_failed_attempts(self):
        users = self._load_users()
        users[0]["failed_attempts"] = 1
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 0)

    # Symbolic (Path 13) - bad locked_until text is ignored and cleared on valid login
    def test_path_p13_corrupt_lock_timestamp_cleared_on_success(self):
        users = self._load_users()
        users[0]["locked_until"] = "not-a-timestamp"
        self._save_users(users)
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertIsNone(self._load_users()[0]["locked_until"])


if __name__ == "__main__":
    unittest.main()