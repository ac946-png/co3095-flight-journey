# Story #3 (update_profile) - concolic tests (start with C0, then flip one check at a time)

import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestUpdateProfileConcolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

        alice = User("", "Alice", "Smith", "alice@example.com", "")
        bob = User("", "Bob", "Brown", "bob@example.com", "")
        self.alice_id = self.auth.register_user(
            alice, "Pass1234", "15-06-2005", today=self.today
        )["user"]["user_id"]
        self.bob_id = self.auth.register_user(
            bob, "Pass1234", "20-08-2004", today=self.today
        )["user"]["user_id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run_seed(self, **overrides):
        params = {
            "user_id": self.alice_id,
            "first_name": "Alicia",
            "last_name": "Jones",
            "email": "alicia@example.com",
            "phone_number": "+44 7700 900123",
        }
        params.update(overrides)
        return self.auth.update_profile(**params)

    # Concolic C0 - starting valid input, updates all 4 fields
    def test_c0_concrete_seed_full_update(self):
        result = self._run_seed()
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["first_name"], "Alicia")
        self.assertEqual(result["user"]["email"], "alicia@example.com")

    # Concolic C1 - leaves last_name, email and phone as None to skip those branches
    def test_c1_flip_optional_fields_skipped(self):
        result = self._run_seed(last_name=None, email=None, phone_number=None)
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["first_name"], "Alicia")
        self.assertEqual(result["user"]["last_name"], "Smith")

    # Concolic C2 - shortens phone to 9 digits to flip digit count check
    def test_c2_flip_phone_digit_count_check(self):
        result = self._run_seed(phone_number="012345678")
        self.assertFalse(result["success"])
        self.assertIn("between 10 and 15 digits", result["error"].lower())

    # Concolic C3 - adds letters to phone to flip format check
    def test_c3_flip_phone_format_check(self):
        result = self._run_seed(phone_number="07700abc123")
        self.assertFalse(result["success"])
        self.assertIn("invalid phone", result["error"].lower())

    # Concolic C4 - uses Bob's email to flip the duplicate email check
    def test_c4_flip_unique_email_check(self):
        result = self._run_seed(email="bob@example.com")
        self.assertFalse(result["success"])
        self.assertIn("already exists", result["error"].lower())

    # Concolic C5 - adds '..' to email to flip format check
    def test_c5_flip_email_format_check(self):
        result = self._run_seed(email="alice..smith@example.com")
        self.assertFalse(result["success"])
        self.assertIn("invalid email", result["error"].lower())

    # Concolic C6 - blanks out last_name to flip last name check
    def test_c6_flip_last_name_check(self):
        result = self._run_seed(last_name="   ")
        self.assertFalse(result["success"])
        self.assertIn("last name", result["error"].lower())

    # Concolic C7 - blanks out first_name to flip first name check
    def test_c7_flip_first_name_check(self):
        result = self._run_seed(first_name="")
        self.assertFalse(result["success"])
        self.assertIn("first name", result["error"].lower())

    # Concolic C8 - uses an unknown user_id to flip user found check
    def test_c8_flip_user_found_check(self):
        result = self._run_seed(user_id="USR-9999")
        self.assertFalse(result["success"])
        self.assertIn("not found", result["error"].lower())

    # Concolic C9 - sets JSON to {} to flip the list check
    def test_c9_flip_store_list_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self._run_seed()
        self.assertFalse(result["success"])
        self.assertIn("format is invalid", result["error"].lower())

    # Concolic C10 - breaks the JSON text to trigger JSONDecodeError
    def test_c10_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self._run_seed()
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C11 - sets all 4 fields to None to flip at-least-one-field check
    def test_c11_flip_at_least_one_field_check(self):
        result = self._run_seed(
            first_name=None,
            last_name=None,
            email=None,
            phone_number=None,
        )
        self.assertFalse(result["success"])
        self.assertIn("at least one field", result["error"].lower())

    # Concolic C12 - blanks out user_id to flip the required user_id check
    def test_c12_flip_user_id_required_check(self):
        result = self._run_seed(user_id="")
        self.assertFalse(result["success"])
        self.assertIn("user id", result["error"].lower())


if __name__ == "__main__":
    unittest.main()