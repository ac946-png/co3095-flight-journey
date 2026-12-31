# Story #1 (register_user) - concolic tests (start with C0, then flip one check at a time)

import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestRegisterUserConcolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run_seed(self, **overrides):
        params = {
            "first_name": "Alice",
            "last_name": "Smith",
            "email": "alice@example.com",
            "password": "Pass1234",
            "dob": "21-12-2010",
            "user_id": "",
        }
        params.update(overrides)
        user = User(
            user_id=params["user_id"],
            first_name=params["first_name"],
            last_name=params["last_name"],
            email=params["email"],
            password_hash="",
        )
        return self.auth.register_user(user, params["password"], params["dob"], today=self.today)

    # Concolic C0 - starting valid input, hits auto-ID path
    def test_c0_concrete_seed_auto_id(self):
        result = self._run_seed()
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0001")

    # Concolic C1 - same as C0, passes a user_id to flip the ID check
    def test_c1_flip_auto_id_to_explicit(self):
        result = self._run_seed(user_id="USR-0050")
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0050")

    # Concolic C2 - seeds same email in JSON to hit duplicate check
    def test_c2_flip_unique_email_to_duplicate(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump([{"user_id": "USR-0001", "email": "alice@example.com"}], file)
        result = self._run_seed()
        self.assertFalse(result["success"])
        self.assertIn("already exists", result["error"].lower())

    # Concolic C3 - sets JSON to {} to flip the list check
    def test_c3_flip_store_list_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self._run_seed()
        self.assertFalse(result["success"])
        self.assertIn("format is invalid", result["error"].lower())

    # Concolic C4 - breaks the JSON text to trigger JSONDecodeError
    def test_c4_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self._run_seed()
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C5 - moves DOB 1 day forward so age drops to 15
    def test_c5_flip_min_age_check(self):
        result = self._run_seed(dob="22-12-2010")
        self.assertFalse(result["success"])
        self.assertIn("16 years old", result["error"].lower())

    # Concolic C6 - sets DOB to tomorrow to hit the future date check
    def test_c6_flip_future_dob_check(self):
        result = self._run_seed(dob="22-12-2026")
        self.assertFalse(result["success"])
        self.assertIn("future", result["error"].lower())

    # Concolic C7 - changes DOB to 30 Feb to trigger invalid date
    def test_c7_flip_calendar_date_check(self):
        result = self._run_seed(dob="30-02-2005")
        self.assertFalse(result["success"])
        self.assertIn("calendar date", result["error"].lower())

    # Concolic C8 - switches DOB to YYYY-MM-DD to flip the format check
    def test_c8_flip_dob_pattern_check(self):
        result = self._run_seed(dob="2010-12-21")
        self.assertFalse(result["success"])
        self.assertIn("dd-mm-yyyy", result["error"].lower())

    # Concolic C9 - removes digits from password
    def test_c9_flip_password_digit_check(self):
        result = self._run_seed(password="Password")
        self.assertFalse(result["success"])
        self.assertIn("digit", result["error"].lower())

    # Concolic C10 - makes password lowercase only
    def test_c10_flip_password_uppercase_check(self):
        result = self._run_seed(password="password1")
        self.assertFalse(result["success"])
        self.assertIn("uppercase", result["error"].lower())

    # Concolic C11 - shortens password under 8 chars
    def test_c11_flip_password_length_check(self):
        result = self._run_seed(password="Pass1")
        self.assertFalse(result["success"])
        self.assertIn("8 characters", result["error"].lower())

    # Concolic C12 - adds '..' to email to flip the format check
    def test_c12_flip_email_format_check(self):
        result = self._run_seed(email="alice..smith@example.com")
        self.assertFalse(result["success"])
        self.assertIn("email", result["error"].lower())

    # Concolic C13 - blanks out first name to flip the name check
    def test_c13_flip_name_required_check(self):
        result = self._run_seed(first_name="")
        self.assertFalse(result["success"])
        self.assertIn("name", result["error"].lower())


if __name__ == "__main__":
    unittest.main()