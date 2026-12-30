# Story #2 (login) - concolic tests (start with C0, then flip one check at a time)

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestLoginConcolic(unittest.TestCase):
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

    def _update_alice(self, **changes):
        with open(self.store_path, "r", encoding="utf-8") as file:
            users = json.load(file)
        users[0].update(changes)
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)

    def _read_alice(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)[0]

    # Concolic C0 - starting valid input, clean login with no failed attempts
    def test_c0_concrete_seed_clean_login(self):
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(self._read_alice()["failed_attempts"], 0)

    # Concolic C1 - same as C0, sets failed_attempts to 1 to trigger reset on login
    def test_c1_flip_reset_check_on_success(self):
        self._update_alice(failed_attempts=1)
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(self._read_alice()["failed_attempts"], 0)

    # Concolic C2 - changes password to a wrong value (stays under lock limit)
    def test_c2_flip_password_match_under_limit(self):
        result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("2 attempt(s) remaining", result["error"])

    # Concolic C3 - sets failed_attempts to 2 with wrong password to trigger lockout
    def test_c3_flip_lockout_threshold_check(self):
        self._update_alice(failed_attempts=2)
        result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("locked for 15 minutes", result["error"].lower())

    # Concolic C4 - sets failed_attempts negative to flip the bad-count guard
    def test_c4_flip_negative_failed_attempts(self):
        self._update_alice(failed_attempts=-1)
        result = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(self._read_alice()["failed_attempts"], 1)

    # Concolic C5 - clears password_salt to flip the credentials check
    def test_c5_flip_salt_and_hash_check(self):
        self._update_alice(password_salt="")
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("corrupted", result["error"].lower())

    # Concolic C6 - sets locked_until 5 mins ahead to hit the active lock block
    def test_c6_flip_active_lock_check(self):
        self._update_alice(locked_until=(self.now + timedelta(minutes=5)).isoformat())
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("locked", result["error"].lower())

    # Concolic C7 - sets locked_until to now so the lock has just expired
    def test_c7_flip_lock_expiry_to_expired(self):
        self._update_alice(failed_attempts=3, locked_until=self.now.isoformat())
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertIsNone(self._read_alice()["locked_until"])

    # Concolic C8 - sets locked_until to invalid text to hit the ValueError path
    def test_c8_flip_lock_timestamp_parse(self):
        self._update_alice(locked_until="bad-date")
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(result["success"])
        self.assertIsNone(self._read_alice()["locked_until"])

    # Concolic C9 - changes email to one that doesn't exist
    def test_c9_flip_user_found_check(self):
        result = self.auth.login("nobody@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("no account", result["error"].lower())

    # Concolic C10 - sets JSON to {} to flip the list check
    def test_c10_flip_store_list_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("format is invalid", result["error"].lower())

    # Concolic C11 - breaks the JSON text to trigger JSONDecodeError
    def test_c11_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C12 - blanks out email to flip the required input check
    def test_c12_flip_required_input_check(self):
        result = self.auth.login("", "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("required", result["error"].lower())


if __name__ == "__main__":
    unittest.main()