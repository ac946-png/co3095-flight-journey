# Story #3 (update_profile) - black-box specification tests

import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestUpdateProfileSpecification(unittest.TestCase):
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

    def _load_users(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    # Equivalence partitioning - valid update trims spaces, lowercases email and saves
    def test_ep_valid_full_update_saves_changes(self):
        result = self.auth.update_profile(
            self.alice_id,
            first_name="  Alicia ",
            last_name=" Jones  ",
            email="  Alicia.Jones@Example.COM ",
            phone_number=" +44 7700 900123 ",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["first_name"], "Alicia")
        self.assertEqual(result["user"]["last_name"], "Jones")
        self.assertEqual(result["user"]["email"], "alicia.jones@example.com")
        self.assertEqual(result["user"]["phone_number"], "+44 7700 900123")
        self.assertNotIn("password_hash", result["user"])
        self.assertNotIn("password_salt", result["user"])

        saved = self._load_users()[0]
        self.assertEqual(saved["first_name"], "Alicia")
        self.assertEqual(saved["last_name"], "Jones")
        self.assertEqual(saved["email"], "alicia.jones@example.com")
        self.assertEqual(saved["phone_number"], "+44 7700 900123")

    # Equivalence partitioning - partial update leaves other fields unchanged
    def test_ep_partial_update_keeps_other_fields(self):
        result = self.auth.update_profile(self.alice_id, phone_number="07700 900456")

        self.assertTrue(result["success"])
        saved = self._load_users()[0]
        self.assertEqual(saved["first_name"], "Alice")
        self.assertEqual(saved["last_name"], "Smith")
        self.assertEqual(saved["email"], "alice@example.com")
        self.assertEqual(saved["phone_number"], "07700 900456")

    # Equivalence partitioning - user can keep their own email (case-insensitive)
    def test_ep_keep_own_email_allowed(self):
        result = self.auth.update_profile(
            self.alice_id,
            email="ALICE@Example.com",
            phone_number="07700900123",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertEqual(self._load_users()[0]["phone_number"], "07700900123")

    # Equivalence partitioning - blank or missing user_id fails
    def test_ep_missing_or_blank_user_id_rejected(self):
        for bad_id in ["", "   ", None]:
            with self.subTest(user_id=bad_id):
                result = self.auth.update_profile(bad_id, first_name="Alicia")
                self.assertFalse(result["success"])
                self.assertIn("user id", result["error"].lower())

    # Equivalence partitioning - sending no fields to update fails
    def test_ep_no_fields_provided_rejected(self):
        result = self.auth.update_profile(self.alice_id)
        self.assertFalse(result["success"])
        self.assertIn("at least one field", result["error"].lower())

    # Equivalence partitioning - unknown user_id fails
    def test_ep_unknown_user_id_rejected(self):
        result = self.auth.update_profile("USR-9999", first_name="Alicia")
        self.assertFalse(result["success"])
        self.assertIn("not found", result["error"].lower())

    # Equivalence partitioning - blank or non-string first/last name fails
    def test_ep_invalid_names_rejected(self):
        for bad_name in ["", "   ", 123]:
            with self.subTest(first_name=bad_name):
                res_first = self.auth.update_profile(self.alice_id, first_name=bad_name)
                self.assertFalse(res_first["success"])
                self.assertIn("first name", res_first["error"].lower())
            with self.subTest(last_name=bad_name):
                res_last = self.auth.update_profile(self.alice_id, last_name=bad_name)
                self.assertFalse(res_last["success"])
                self.assertIn("last name", res_last["error"].lower())

    # Equivalence partitioning - invalid email formats fail
    def test_ep_invalid_emails_rejected(self):
        bad_emails = [
            "",
            "bad-email",
            "a@b",
            "a@b.c",
            "a..b@example.com",
            "a.@example.com",
            ".a@example.com",
            "a@-example.com",
            "a@example-.com",
            "a b@example.com",
            123,
        ]
        for email in bad_emails:
            with self.subTest(email=email):
                result = self.auth.update_profile(self.alice_id, email=email)
                self.assertFalse(result["success"])
                self.assertIn("email", result["error"].lower())

    # Equivalence partitioning - taking another user's email fails without partial save
    def test_ep_duplicate_email_from_other_user_rejected(self):
        result = self.auth.update_profile(
            self.alice_id,
            first_name="Alicia",
            email="BOB@Example.com",
        )

        self.assertFalse(result["success"])
        self.assertIn("already exists", result["error"].lower())
        saved = self._load_users()[0]
        self.assertEqual(saved["first_name"], "Alice")
        self.assertEqual(saved["email"], "alice@example.com")

    # Boundary value - phone digit count at 9 (fail), 10 (pass), 15 (pass) and 16 (fail)
    def test_bva_phone_digit_count(self):
        cases = [
            ("077009001", False),         # 9 digits
            ("0770090012", True),         # 10 digits
            ("077009001234567", True),    # 15 digits
            ("0770090012345678", False),  # 16 digits
        ]
        for phone, expected in cases:
            with self.subTest(digits=len(phone)):
                result = self.auth.update_profile(self.alice_id, phone_number=phone)
                self.assertEqual(result["success"], expected)

    # Equivalence partitioning - common phone formats pass, bad characters fail
    def test_ep_phone_formats_valid_and_invalid(self):
        valid_phones = [
            "07700900123",
            "07700 900123",
            "+44 7700 900123",
            "(020) 7946 0958",
            "+44-20-7946-0958",
        ]
        for phone in valid_phones:
            with self.subTest(valid_phone=phone):
                self.assertTrue(
                    self.auth.update_profile(self.alice_id, phone_number=phone)["success"]
                )

        bad_phones = [
            "",
            "   ",
            "07700abc123",
            "++447700900123",
            "07700+900123",
            "() - ",
            123,
        ]
        for phone in bad_phones:
            with self.subTest(bad_phone=phone):
                self.assertFalse(
                    self.auth.update_profile(self.alice_id, phone_number=phone)["success"]
                )

    # Equivalence partitioning - broken JSON or non-list file fails safely
    def test_ep_invalid_json_store_rejected(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")
        corrupt = self.auth.update_profile(self.alice_id, first_name="Alicia")
        self.assertFalse(corrupt["success"])
        self.assertIn("invalid json", corrupt["error"].lower())

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        wrong_shape = self.auth.update_profile(self.alice_id, first_name="Alicia")
        self.assertFalse(wrong_shape["success"])
        self.assertIn("format is invalid", wrong_shape["error"].lower())


if __name__ == "__main__":
    unittest.main()