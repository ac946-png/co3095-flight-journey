# Story #1 (register_user) - symbolic execution path tests

import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestRegisterUserSymbolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run(self, f, l, e, p, d, uid=""):
        user = User(user_id=uid, first_name=f, last_name=l, email=e, password_hash="")
        return self.auth.register_user(user, p, d, today=self.today)

    # Symbolic (Path 1) - blank first or last name
    def test_path_p1_missing_name(self):
        result = self._run("", "Smith", "a@b.co", "Pass1234", "01-01-2000")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "First and last name are required.")

    # Symbolic (Path 2) - valid names, bad email
    def test_path_p2_invalid_email(self):
        result = self._run("Alice", "Smith", "a..b@example.com", "Pass1234", "01-01-2000")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid email format.")

    # Symbolic (Path 3) - password under 8 chars
    def test_path_p3_short_password(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1", "01-01-2000")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Password must be at least 8 characters long.")

    # Symbolic (Path 4) - password missing an uppercase letter
    def test_path_p4_no_uppercase_password(self):
        result = self._run("Alice", "Smith", "alice@example.com", "password1", "01-01-2000")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Password must contain at least one uppercase letter.")

    # Symbolic (Path 5) - password missing a digit
    def test_path_p5_no_digit_password(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Password", "01-01-2000")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Password must contain at least one digit.")

    # Symbolic (Path 6) - DOB not in DD-MM-YYYY format
    def test_path_p6_malformed_dob(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "2000-01-01")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth must be in DD-MM-YYYY format.")

    # Symbolic (Path 7) - right DOB format, fake calendar date
    def test_path_p7_impossible_calendar_date(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "30-02-2000")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth is not a valid calendar date.")

    # Symbolic (Path 8) - DOB is in the future
    def test_path_p8_future_dob(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "22-12-2026")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth cannot be in the future.")

    # Symbolic (Path 9) - user is under 16
    def test_path_p9_under_minimum_age(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "22-12-2010")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User must be at least 16 years old to register.")

    # Symbolic (Path 10) - users.json has broken JSON
    def test_path_p10_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "21-12-2010")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store contains invalid JSON.")

    # Symbolic (Path 11) - users.json isn't a list
    def test_path_p11_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "21-12-2010")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store format is invalid.")

    # Symbolic (Path 12) - email already exists
    def test_path_p12_duplicate_email(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump([{"user_id": "USR-0001", "email": "alice@example.com"}], file)
        result = self._run("Alice", "Smith", "ALICE@example.com", "Pass1234", "21-12-2010")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "An account with this email already exists.")

    # Symbolic (Path 13) - all checks pass, auto-generates user_id
    def test_path_p13_success_auto_id(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "21-12-2010", uid="")
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0001")

    # Symbolic (Path 14) - all checks pass, keeps given user_id
    def test_path_p14_success_explicit_id(self):
        result = self._run("Alice", "Smith", "alice@example.com", "Pass1234", "21-12-2010", uid="USR-0042")
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0042")


if __name__ == "__main__":
    unittest.main()