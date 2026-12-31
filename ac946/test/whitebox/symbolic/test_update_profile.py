# Story #3 (update_profile) - symbolic execution path tests

import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestUpdateProfileSymbolic(unittest.TestCase):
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

    # Symbolic (Path 1) - blank user_id
    def test_path_p1_missing_user_id(self):
        result = self.auth.update_profile("", first_name="Alicia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User ID is required.")

    # Symbolic (Path 2) - valid user_id, all update fields are None
    def test_path_p2_no_fields_given(self):
        result = self.auth.update_profile(self.alice_id)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Provide at least one field to update.")

    # Symbolic (Path 3) - users.json has broken JSON
    def test_path_p3_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self.auth.update_profile(self.alice_id, first_name="Alicia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store contains invalid JSON.")

    # Symbolic (Path 4) - users.json isn't a list
    def test_path_p4_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        result = self.auth.update_profile(self.alice_id, first_name="Alicia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User store format is invalid.")

    # Symbolic (Path 5) - user_id isn't in users.json
    def test_path_p5_user_not_found(self):
        result = self.auth.update_profile("USR-9999", first_name="Alicia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User not found.")

    # Symbolic (Path 6) - first_name provided but empty
    def test_path_p6_empty_first_name(self):
        result = self.auth.update_profile(self.alice_id, first_name="   ")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "First name cannot be empty.")

    # Symbolic (Path 7) - last_name provided but empty
    def test_path_p7_empty_last_name(self):
        result = self.auth.update_profile(self.alice_id, first_name="Alicia", last_name="")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Last name cannot be empty.")

    # Symbolic (Path 8) - email provided with bad format
    def test_path_p8_invalid_email(self):
        result = self.auth.update_profile(self.alice_id, email="a..b@example.com")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid email format.")

    # Symbolic (Path 9) - email belongs to a different account
    def test_path_p9_duplicate_email(self):
        result = self.auth.update_profile(self.alice_id, email="bob@example.com")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "An account with this email already exists.")

    # Symbolic (Path 10) - phone_number has invalid characters
    def test_path_p10_invalid_phone_format(self):
        result = self.auth.update_profile(self.alice_id, phone_number="07700abc123")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid phone number format.")

    # Symbolic (Path 11) - phone_number has fewer than 10 digits
    def test_path_p11_phone_digit_count_out_of_range(self):
        result = self.auth.update_profile(self.alice_id, phone_number="012345678")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Phone number must contain between 10 and 15 digits.",
        )

    # Symbolic (Path 12) - only first_name provided, saves just that field
    def test_path_p12_partial_update_success(self):
        result = self.auth.update_profile(self.alice_id, first_name="Alicia")
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["first_name"], "Alicia")
        self.assertEqual(result["user"]["last_name"], "Smith")
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertIsNone(result["user"]["phone_number"])

    # Symbolic (Path 13) - all 4 valid fields provided with a new unique email
    def test_path_p13_full_update_success(self):
        result = self.auth.update_profile(
            self.alice_id,
            first_name="Alicia",
            last_name="Jones",
            email="alicia.jones@example.com",
            phone_number="+44 7700 900123",
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["first_name"], "Alicia")
        self.assertEqual(result["user"]["last_name"], "Jones")
        self.assertEqual(result["user"]["email"], "alicia.jones@example.com")
        self.assertEqual(result["user"]["phone_number"], "+44 7700 900123")

    # Symbolic (Path 14) - keeps own email while updating phone_number
    def test_path_p14_keep_own_email_success(self):
        result = self.auth.update_profile(
            self.alice_id,
            email="alice@example.com",
            phone_number="+44 7700 900123",
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertEqual(result["user"]["phone_number"], "+44 7700 900123")


if __name__ == "__main__":
    unittest.main()