# Story #1 (register_user) - black-box specification tests

import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestRegisterUserSpecification(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_user(
            self,
            email="alice@example.com",
            first_name="Alice",
            last_name="Smith",
            user_id="",
    ):
        return User(
            user_id=user_id,
            first_name=first_name,
            last_name=last_name,
            email=email,
            password_hash="",
        )

    # Equivalence partitioning - valid details register and hash the password
    def test_ep_valid_registration_saves_hashed_user(self):
        user = self.make_user(email="  Alice@Example.COM ")
        result = self.auth.register_user(user, "Pass1234", "15-06-2005", today=self.today)

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0001")
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertEqual(result["user"]["date_of_birth"], "15-06-2005")
        self.assertNotIn("password_hash", result["user"])

        with open(self.store_path, "r", encoding="utf-8") as file:
            saved_users = json.load(file)

        self.assertEqual(len(saved_users), 1)
        self.assertNotEqual(saved_users[0]["password_hash"], "Pass1234")
        self.assertTrue(saved_users[0]["password_salt"])
        self.assertEqual(saved_users[0]["failed_attempts"], 0)
        self.assertIsNone(saved_users[0]["locked_until"])

    # Equivalence partitioning - blank or missing names fail
    def test_ep_invalid_names_rejected(self):
        for first, last in [
            ("", "Smith"),
            ("   ", "Smith"),
            ("Alice", ""),
            ("Alice", "   "),
            (None, "Smith"),
            ("Alice", None),
        ]:
            with self.subTest(first_name=first, last_name=last):
                result = self.auth.register_user(
                    self.make_user(first_name=first, last_name=last),
                    "Pass1234",
                    "01-01-2005",
                    today=self.today,
                )
                self.assertFalse(result["success"])
                self.assertIn("name", result["error"].lower())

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
            None,
        ]
        for email in bad_emails:
            with self.subTest(email=email):
                result = self.auth.register_user(
                    self.make_user(email=email),
                    "Pass1234",
                    "01-01-2005",
                    today=self.today,
                )
                self.assertFalse(result["success"])
                self.assertIn("email", result["error"].lower())

    # Boundary value - password length at 7 (fail), 8 (pass) and 32 (pass)
    def test_bva_password_length(self):
        cases = [
            ("Pass123", False, "pw7@example.com"),       # 7 chars
            ("Pass1234", True, "pw8@example.com"),       # 8 chars
            ("A1" + "a" * 30, True, "pw32@example.com"), # 32 chars
        ]
        for password, expected, email in cases:
            with self.subTest(length=len(password)):
                result = self.auth.register_user(
                    self.make_user(email=email),
                    password,
                    "01-01-2005",
                    today=self.today,
                )
                self.assertEqual(result["success"], expected)

    # Equivalence partitioning - missing uppercase, digit or empty password fails
    def test_ep_invalid_password_rules_rejected(self):
        for password, keyword in [
            ("abcdefgh", "uppercase"),
            ("Password", "digit"),
            ("password1", "uppercase"),
            ("", "8 characters"),
            (None, "8 characters"),
        ]:
            with self.subTest(password=password):
                result = self.auth.register_user(
                    self.make_user(),
                    password,
                    "01-01-2005",
                    today=self.today,
                )
                self.assertFalse(result["success"])
                self.assertIn(keyword, result["error"].lower())

    # Boundary value - age just under 16 (fail), exactly 16 (pass) and over 16 (pass)
    def test_bva_age_16_boundary(self):
        cases = [
            ("22-12-2010", False, "age15@example.com"),     # still 15
            ("21-12-2010", True, "age16@example.com"),      # turns 16 today
            ("20-12-2010", True, "age16plus@example.com"),  # just over 16
        ]
        for dob, expected, email in cases:
            with self.subTest(dob=dob):
                result = self.auth.register_user(
                    self.make_user(email=email),
                    "Pass1234",
                    dob,
                    today=self.today,
                )
                self.assertEqual(result["success"], expected)

    # Boundary value - tomorrow fails as future, today fails as under 16
    def test_bva_dob_future_boundary(self):
        tomorrow = self.auth.register_user(
            self.make_user(email="future@example.com"),
            "Pass1234",
            "22-12-2026",
            today=self.today,
        )
        same_day = self.auth.register_user(
            self.make_user(email="today@example.com"),
            "Pass1234",
            "21-12-2026",
            today=self.today,
        )
        self.assertFalse(tomorrow["success"])
        self.assertIn("future", tomorrow["error"].lower())
        self.assertFalse(same_day["success"])
        self.assertIn("16 years old", same_day["error"].lower())

    # Equivalence partitioning - wrong DOB formats and fake dates fail
    def test_ep_invalid_dob_formats_and_dates_rejected(self):
        for dob in [
            "01/01/2005",
            "2005-01-01",
            "01012005",
            "30-02-2005",
            "32-01-2005",
            "00-01-2005",
            "",
            None,
        ]:
            with self.subTest(dob=dob):
                result = self.auth.register_user(
                    self.make_user(),
                    "Pass1234",
                    dob,
                    today=self.today,
                )
                self.assertFalse(result["success"])

    # Equivalence partitioning - duplicate email is blocked
    def test_ep_duplicate_email_rejected(self):
        first = self.auth.register_user(
            self.make_user(email="Alice@Example.com"),
            "Pass1234",
            "01-01-2005",
            today=self.today,
        )
        second = self.auth.register_user(
            self.make_user(email="alice@example.com"),
            "Pass1234",
            "05-05-2000",
            today=self.today,
        )
        self.assertTrue(first["success"])
        self.assertFalse(second["success"])
        self.assertIn("already exists", second["error"].lower())

    # Equivalence partitioning - keeps a given user_id instead of generating one
    def test_ep_explicit_user_id_preserved(self):
        result = self.auth.register_user(
            self.make_user(user_id="USR-0100"),
            "Pass1234",
            "01-01-2005",
            today=self.today,
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["user_id"], "USR-0100")

    # Equivalence partitioning - broken JSON or non-list file fails safely
    def test_ep_invalid_json_store_rejected(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")
        corrupt = self.auth.register_user(
            self.make_user(), "Pass1234", "01-01-2005", today=self.today
        )
        self.assertFalse(corrupt["success"])
        self.assertIn("invalid json", corrupt["error"].lower())

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        wrong_shape = self.auth.register_user(
            self.make_user(), "Pass1234", "01-01-2005", today=self.today
        )
        self.assertFalse(wrong_shape["success"])
        self.assertIn("format is invalid", wrong_shape["error"].lower())


if __name__ == "__main__":
    unittest.main()