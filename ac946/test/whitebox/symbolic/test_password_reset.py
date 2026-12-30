# Story #31 (password_reset) - symbolic execution path tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestPasswordResetSymbolic(unittest.TestCase):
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

    # Symbolic (Path 1) - request_password_reset with blank email
    def test_path_p1_request_blank_email(self):
        result = self.auth.request_password_reset("", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Email is required.")

    # Symbolic (Path 2) - request_password_reset with broken JSON
    def test_path_p2_request_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self.auth.request_password_reset("alice@example.com", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store contains invalid JSON.")

    # Symbolic (Path 3) - request_password_reset when users.json isn't a list
    def test_path_p3_request_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.request_password_reset("alice@example.com", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store format is invalid.")

    # Symbolic (Path 4) - request_password_reset with unknown email
    def test_path_p4_request_unknown_email(self):
        result = self.auth.request_password_reset("nobody@example.com", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "No account found with that email.")

    # Symbolic (Path 5) - request_password_reset succeeds and saves hashed code
    def test_path_p5_request_success(self):
        result = self.auth.request_password_reset("alice@example.com", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(len(result["reset_code"]), 6)

    # Symbolic (Path 6) - reset_password with blank required input
    def test_path_p6_reset_missing_fields(self):
        result = self.auth.reset_password("alice@example.com", "", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Email, reset code, and new password are required.")

    # Symbolic (Path 7) - reset_password with broken JSON
    def test_path_p7_reset_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store contains invalid JSON.")

    # Symbolic (Path 8) - reset_password when users.json isn't a list
    def test_path_p8_reset_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store format is invalid.")

    # Symbolic (Path 9) - reset_password with unknown email
    def test_path_p9_reset_unknown_email(self):
        result = self.auth.reset_password("nobody@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "No account found with that email.")

    # Symbolic (Path 10) - reset_password with no active reset code saved
    def test_path_p10_reset_no_active_code(self):
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "No active reset code found for this account.")

    # Symbolic (Path 11) - reset_password with invalid expiry timestamp text
    def test_path_p11_reset_corrupt_expiry(self):
        users = self._load_users()
        users[0]["reset_code_hash"] = "abc"
        users[0]["reset_code_salt"] = "def"
        users[0]["reset_code_expires_at"] = "bad-date"
        self._save_users(users)
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Reset code data is invalid or corrupted.")

    # Symbolic (Path 12) - reset_password after the 15-minute expiry time
    def test_path_p12_reset_expired_code(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        result = self.auth.reset_password(
            "alice@example.com", code, "NewPass123", now=self.now + timedelta(minutes=15)
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Reset code has expired. Please request a new one.")

    # Symbolic (Path 13) - reset_password with wrong code format (not 6 ASCII digits)
    def test_path_p13_reset_malformed_code(self):
        self.auth.request_password_reset("alice@example.com", now=self.now)
        result = self.auth.reset_password("alice@example.com", "12345", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid reset code.")

    # Symbolic (Path 14) - reset_password with 6 digits that don't match saved hash
    def test_path_p14_reset_wrong_code_hash(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        wrong = "000000" if code != "000000" else "111111"
        result = self.auth.reset_password("alice@example.com", wrong, "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid reset code.")

    # Symbolic (Path 15) - new password under 8 chars
    def test_path_p15_reset_short_password(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        result = self.auth.reset_password("alice@example.com", code, "Pass1", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Password must be at least 8 characters long.")

    # Symbolic (Path 16) - new password missing uppercase letter
    def test_path_p16_reset_no_uppercase_password(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        result = self.auth.reset_password("alice@example.com", code, "password1", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Password must contain at least one uppercase letter.")

    # Symbolic (Path 17) - new password missing digit
    def test_path_p17_reset_no_digit_password(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        result = self.auth.reset_password("alice@example.com", code, "Password", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Password must contain at least one digit.")

    # Symbolic (Path 18) - stored account password salt or hash is missing
    def test_path_p18_reset_corrupted_credentials(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        users = self._load_users()
        users[0]["password_salt"] = ""
        self._save_users(users)
        result = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Account credentials are invalid or corrupted.")

    # Symbolic (Path 19) - new password matches current password
    def test_path_p19_reset_reuses_current_password(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        result = self.auth.reset_password("alice@example.com", code, "Pass1234", now=self.now)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "New password cannot be the same as your previous password.",
        )

    # Symbolic (Path 20) - new password matches last replaced password
    def test_path_p20_reset_reuses_previous_password(self):
        code1 = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        self.auth.reset_password("alice@example.com", code1, "NewPass123", now=self.now)

        later = self.now + timedelta(minutes=1)
        code2 = self.auth.request_password_reset("alice@example.com", now=later)["reset_code"]
        result = self.auth.reset_password("alice@example.com", code2, "Pass1234", now=later)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "New password cannot be the same as your previous password.",
        )

    # Symbolic (Path 21) - all checks pass and password resets cleanly
    def test_path_p21_reset_success(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        result = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(result["success"])
        self.assertEqual(result["message"], "Password has been reset successfully.")


if __name__ == "__main__":
    unittest.main()