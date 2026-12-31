# Story #2 (login) - white-box branch coverage tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestLoginBranches(unittest.TestCase):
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

    # Branch coverage - hits non-string and empty email/password checks
    def test_branch_missing_or_non_string_inputs(self):
        self.assertFalse(self.auth.login(123, "Pass1234", now=self.now)["success"])
        self.assertFalse(self.auth.login("   ", "Pass1234", now=self.now)["success"])
        self.assertFalse(self.auth.login("alice@example.com", 123, now=self.now)["success"])
        self.assertFalse(self.auth.login("alice@example.com", "", now=self.now)["success"])

    # Branch coverage - hits missing file, JSONDecodeError and ValueError branches
    def test_branch_store_load_errors(self):
        os.remove(self.store_path)
        self.assertFalse(self.auth.login("alice@example.com", "Pass1234", now=self.now)["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad json")
        self.assertFalse(self.auth.login("alice@example.com", "Pass1234", now=self.now)["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write('{"not": "a list"}')
        self.assertFalse(self.auth.login("alice@example.com", "Pass1234", now=self.now)["success"])

    # Branch coverage - skips bad rows, non-string emails and handles no match
    def test_branch_skips_bad_rows_and_handles_missing_user(self):
        users = self._load_users()
        self._save_users(["bad-row", {"email": 999}] + users)

        self.assertTrue(self.auth.login("alice@example.com", "Pass1234", now=self.now)["success"])
        self.assertFalse(self.auth.login("missing@example.com", "Pass1234", now=self.now)["success"])

    # Branch coverage - hits active lock, expired lock, bad date string and non-string lock
    def test_branch_lockout_active_expired_and_bad_timestamp(self):
        users = self._load_users()
        users[0]["locked_until"] = (self.now + timedelta(minutes=10)).isoformat()
        self._save_users(users)
        self.assertFalse(self.auth.login("alice@example.com", "Pass1234", now=self.now)["success"])

        users[0]["locked_until"] = "not-a-date"
        self._save_users(users)
        ok_bad_ts = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(ok_bad_ts["success"])
        self.assertIsNone(self._load_users()[0]["locked_until"])

        users = self._load_users()
        users[0]["locked_until"] = 12345
        self._save_users(users)
        ok_non_str = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(ok_non_str["success"])
        self.assertIsNone(self._load_users()[0]["locked_until"])

        users = self._load_users()
        users[0]["failed_attempts"] = 3
        users[0]["locked_until"] = (self.now - timedelta(minutes=1)).isoformat()
        self._save_users(users)
        wrong_after = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(wrong_after["success"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 1)

        users = self._load_users()
        users[0]["failed_attempts"] = 3
        users[0]["locked_until"] = (self.now - timedelta(minutes=1)).isoformat()
        self._save_users(users)
        ok_after = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(ok_after["success"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 0)

    # Branch coverage - hits empty and non-string salt or password_hash
    def test_branch_missing_or_bad_salt_and_hash(self):
        for salt, pw_hash in [("", "abc"), ("abc", ""), (123, "abc"), ("abc", None)]:
            with self.subTest(salt=salt, pw_hash=pw_hash):
                users = self._load_users()
                users[0]["password_salt"] = salt
                users[0]["password_hash"] = pw_hash
                self._save_users(users)
                result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
                self.assertFalse(result["success"])

    # Branch coverage - hits bad/negative failed_attempts and lock threshold branch
    def test_branch_invalid_failed_attempts_and_lockout_paths(self):
        for start_count in ["bad", -2]:
            users = self._load_users()
            users[0]["failed_attempts"] = start_count
            users[0]["locked_until"] = None
            self._save_users(users)
            result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
            self.assertFalse(result["success"])
            self.assertEqual(self._load_users()[0]["failed_attempts"], 1)

        users = self._load_users()
        users[0]["failed_attempts"] = 2
        users[0]["locked_until"] = None
        self._save_users(users)
        locked = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(locked["success"])
        self.assertIsNotNone(self._load_users()[0]["locked_until"])

    # Branch coverage - covers default now=None, clean login and reset-on-success
    def test_branch_success_resets_or_skips_save_and_default_now(self):
        clean = self.auth.login("alice@example.com", "Pass1234")
        self.assertTrue(clean["success"])

        users = self._load_users()
        users[0]["failed_attempts"] = 2
        self._save_users(users)
        reset_ok = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(reset_ok["success"])
        self.assertEqual(self._load_users()[0]["failed_attempts"], 0)


if __name__ == "__main__":
    unittest.main()