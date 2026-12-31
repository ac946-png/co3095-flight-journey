# Story #31 (password_reset) - white-box branch coverage tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestPasswordResetBranches(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 22)
        self.now = datetime(2026, 12, 22, 12, 0, 0)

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

    # Branch coverage - hits non-string and blank email checks in request_password_reset
    def test_branch_request_missing_or_non_string_email(self):
        self.assertFalse(self.auth.request_password_reset(123, now=self.now)["success"])
        self.assertFalse(self.auth.request_password_reset("   ", now=self.now)["success"])

    # Branch coverage - hits missing file, JSONDecodeError and ValueError on request
    def test_branch_request_store_load_errors(self):
        os.remove(self.store_path)
        self.assertFalse(self.auth.request_password_reset("alice@example.com", now=self.now)["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad json")
        self.assertFalse(self.auth.request_password_reset("alice@example.com", now=self.now)["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write('{"not": "a list"}')
        self.assertFalse(self.auth.request_password_reset("alice@example.com", now=self.now)["success"])

    # Branch coverage - skips bad rows, handles unknown email and tests default now=None
    def test_branch_request_skips_bad_rows_and_default_now(self):
        users = self._load_users()
        self._save_users(["bad-row", {"email": 999}] + users)

        self.assertFalse(self.auth.request_password_reset("nobody@example.com", now=self.now)["success"])
        self.assertTrue(self.auth.request_password_reset("alice@example.com")["success"])

    # Branch coverage - hits non-string and blank input checks in reset_password
    def test_branch_reset_missing_or_non_string_inputs(self):
        self.assertFalse(self.auth.reset_password(123, "123456", "NewPass123", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("   ", "123456", "NewPass123", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("alice@example.com", 123456, "NewPass123", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("alice@example.com", "   ", "NewPass123", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("alice@example.com", "123456", 12345678, now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("alice@example.com", "123456", "", now=self.now)["success"])

    # Branch coverage - hits missing file, JSONDecodeError and ValueError on reset
    def test_branch_reset_store_load_errors(self):
        os.remove(self.store_path)
        self.assertFalse(
            self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
        )

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad json")
        self.assertFalse(
            self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
        )

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write('{"not": "a list"}')
        self.assertFalse(
            self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
        )

    # Branch coverage - skips bad rows and non-string emails, handles no match
    def test_branch_reset_skips_bad_rows_and_unknown_user(self):
        users = self._load_users()
        self._save_users(["bad-row", {"email": 999}] + users)

        self.assertFalse(
            self.auth.reset_password("nobody@example.com", "123456", "NewPass123", now=self.now)["success"]
        )
        self.assertFalse(
            self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
        )

    # Branch coverage - hits missing, non-string, corrupt and expired reset code metadata
    def test_branch_reset_missing_or_corrupt_code_metadata(self):
        for field, value in [
            ("reset_code_hash", None),
            ("reset_code_hash", ""),
            ("reset_code_salt", 123),
            ("reset_code_expires_at", ""),
        ]:
            users = self._load_users()
            users[0]["reset_code_hash"] = "abc"
            users[0]["reset_code_salt"] = "def"
            users[0]["reset_code_expires_at"] = (self.now + timedelta(minutes=10)).isoformat()
            users[0][field] = value
            self._save_users(users)
            self.assertFalse(
                self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
            )

        users = self._load_users()
        users[0]["reset_code_hash"] = "abc"
        users[0]["reset_code_salt"] = "def"
        users[0]["reset_code_expires_at"] = "not-a-date"
        self._save_users(users)
        self.assertFalse(
            self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
        )

        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        self.assertFalse(
            self.auth.reset_password(
                "alice@example.com", code, "NewPass123", now=self.now + timedelta(minutes=15)
            )["success"]
        )

    # Branch coverage - hits code length, isascii, isdigit and wrong-hash branches
    def test_branch_reset_code_format_and_mismatch(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        wrong_code = "000000" if code != "000000" else "111111"

        for bad in ["12345", "\u0661\u0662\u0663\u0664\u0665\u0666", "abcdef", wrong_code]:
            with self.subTest(code=bad):
                self.assertFalse(
                    self.auth.reset_password("alice@example.com", bad, "NewPass123", now=self.now)["success"]
                )

    # Branch coverage - hits short, no-uppercase and no-digit new password branches
    def test_branch_reset_password_validation(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        for weak in ["Pass1", "password1", "Password"]:
            with self.subTest(password=weak):
                self.assertFalse(
                    self.auth.reset_password("alice@example.com", code, weak, now=self.now)["success"]
                )

    # Branch coverage - hits corrupt credentials, current/previous reuse and default now=None
    def test_branch_reset_corrupted_credentials_and_password_reuse(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        self.assertFalse(
            self.auth.reset_password("alice@example.com", code, "Pass1234", now=self.now)["success"]
        )

        # Save original salt/hash, test missing salt and non-string hash branches
        original = self._load_users()
        saved_salt = original[0]["password_salt"]
        saved_hash = original[0]["password_hash"]

        for salt, pw_hash in [("", saved_hash), (saved_salt, 123)]:
            users = self._load_users()
            users[0]["password_salt"] = salt
            users[0]["password_hash"] = pw_hash
            self._save_users(users)
            self.assertFalse(
                self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)["success"]
            )

        # Restore credentials and complete first reset (prev_* absent)
        users = self._load_users()
        users[0]["password_salt"] = saved_salt
        users[0]["password_hash"] = saved_hash
        self._save_users(users)
        self.assertTrue(
            self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)["success"]
        )

        # Second reset hits prev_* present (matching then non-matching) with default now=None
        code2 = self.auth.request_password_reset("alice@example.com")["reset_code"]
        self.assertFalse(self.auth.reset_password("alice@example.com", code2, "Pass1234")["success"])
        self.assertTrue(self.auth.reset_password("alice@example.com", code2, "ThirdPass9")["success"])


if __name__ == "__main__":
    unittest.main()