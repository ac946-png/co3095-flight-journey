# Story #31 (password_reset) - concolic tests (start with C0/C5, then flip one check at a time)

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestPasswordResetConcolic(unittest.TestCase):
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

    def _update_alice(self, **changes):
        with open(self.store_path, "r", encoding="utf-8") as file:
            users = json.load(file)
        users[0].update(changes)
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)

    def _request_code(self, when=None):
        ts = self.now if when is None else when
        return self.auth.request_password_reset("alice@example.com", now=ts)["reset_code"]

    # Concolic C0 - starting valid input for request_password_reset
    def test_c0_request_concrete_seed_success(self):
        result = self.auth.request_password_reset("alice@example.com", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(len(result["reset_code"]), 6)

    # Concolic C1 - changes email to one that doesn't exist
    def test_c1_request_flip_user_found_check(self):
        result = self.auth.request_password_reset("nobody@example.com", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("no account", result["error"].lower())

    # Concolic C2 - sets JSON to {} to flip the list check
    def test_c2_request_flip_store_list_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.request_password_reset("alice@example.com", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("format is invalid", result["error"].lower())

    # Concolic C3 - breaks the JSON text to trigger JSONDecodeError
    def test_c3_request_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self.auth.request_password_reset("alice@example.com", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C4 - blanks out email to flip the required check
    def test_c4_request_flip_email_required_check(self):
        result = self.auth.request_password_reset("", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("required", result["error"].lower())

    # Concolic C5 - starting valid input for reset_password
    def test_c5_reset_concrete_seed_success(self):
        code = self._request_code()
        result = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(result["success"])

    # Concolic C6 - resets once then tries reusing the old replaced password
    def test_c6_reset_flip_previous_password_reuse(self):
        code1 = self._request_code()
        self.auth.reset_password("alice@example.com", code1, "NewPass123", now=self.now)
        later = self.now + timedelta(minutes=1)
        code2 = self._request_code(when=later)
        result = self.auth.reset_password("alice@example.com", code2, "Pass1234", now=later)
        self.assertFalse(result["success"])
        self.assertIn("previous", result["error"].lower())

    # Concolic C7 - passes current password to flip current-password reuse check
    def test_c7_reset_flip_current_password_reuse(self):
        code = self._request_code()
        result = self.auth.reset_password("alice@example.com", code, "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("previous", result["error"].lower())

    # Concolic C8 - clears password_salt to flip corrupted credentials check
    def test_c8_reset_flip_credentials_check(self):
        code = self._request_code()
        self._update_alice(password_salt="")
        result = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("corrupted", result["error"].lower())

    # Concolic C9 - removes digits from new password
    def test_c9_reset_flip_password_digit_check(self):
        code = self._request_code()
        result = self.auth.reset_password("alice@example.com", code, "Password", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("digit", result["error"].lower())

    # Concolic C10 - makes new password lowercase only
    def test_c10_reset_flip_password_uppercase_check(self):
        code = self._request_code()
        result = self.auth.reset_password("alice@example.com", code, "password1", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("uppercase", result["error"].lower())

    # Concolic C11 - shortens new password under 8 chars
    def test_c11_reset_flip_password_length_check(self):
        code = self._request_code()
        result = self.auth.reset_password("alice@example.com", code, "Pass1", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("8 characters", result["error"].lower())

    # Concolic C12 - passes a wrong 6-digit code to flip hash match check
    def test_c12_reset_flip_code_hash_match(self):
        code = self._request_code()
        wrong = "000000" if code != "000000" else "111111"
        result = self.auth.reset_password("alice@example.com", wrong, "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("invalid reset code", result["error"].lower())

    # Concolic C13 - shortens reset code to 5 digits to flip format check
    def test_c13_reset_flip_code_format_check(self):
        self._request_code()
        result = self.auth.reset_password("alice@example.com", "12345", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("invalid reset code", result["error"].lower())

    # Concolic C14 - moves now to +15m to flip expiry check
    def test_c14_reset_flip_code_expiry_check(self):
        code = self._request_code()
        result = self.auth.reset_password(
            "alice@example.com", code, "NewPass123", now=self.now + timedelta(minutes=15)
        )
        self.assertFalse(result["success"])
        self.assertIn("expired", result["error"].lower())

    # Concolic C15 - sets reset_code_expires_at to bad text to trigger ValueError
    def test_c15_reset_flip_expiry_parse_check(self):
        code = self._request_code()
        self._update_alice(reset_code_expires_at="bad-date")
        result = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("corrupted", result["error"].lower())

    # Concolic C16 - clears reset_code_hash to flip active code check
    def test_c16_reset_flip_active_code_check(self):
        self._update_alice(reset_code_hash=None)
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("no active reset code", result["error"].lower())

    # Concolic C17 - changes email to one that doesn't exist
    def test_c17_reset_flip_user_found_check(self):
        result = self.auth.reset_password("nobody@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("no account", result["error"].lower())

    # Concolic C18 - sets JSON to {} to flip the list check
    def test_c18_reset_flip_store_list_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("format is invalid", result["error"].lower())

    # Concolic C19 - breaks the JSON text to trigger JSONDecodeError
    def test_c19_reset_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C20 - blanks out reset_code to flip required fields check
    def test_c20_reset_flip_required_fields_check(self):
        result = self.auth.reset_password("alice@example.com", "", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("required", result["error"].lower())


if __name__ == "__main__":
    unittest.main()