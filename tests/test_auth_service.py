import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestAuthServiceRegistration(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_user(self, email="alice@example.com", first_name="Alice", last_name="Smith"):
        return User(
            user_id="",
            first_name=first_name,
            last_name=last_name,
            email=email,
            password_hash="",
        )

    def test_valid_registration_saves_user_to_json(self):
        user = self.make_user(email="  Alice@Example.COM ")
        result = self.auth.register_user(user, "Pass1234", "15-06-2005", today=self.today)

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertEqual(result["user"]["user_id"], "USR-0001")
        self.assertTrue(os.path.isfile(self.store_path))

        with open(self.store_path, "r", encoding="utf-8") as file:
            saved_users = json.load(file)

        self.assertEqual(len(saved_users), 1)
        self.assertEqual(saved_users[0]["email"], "alice@example.com")
        self.assertNotEqual(saved_users[0]["password_hash"], "Pass1234")
        self.assertTrue(saved_users[0]["password_salt"])
        self.assertEqual(saved_users[0]["date_of_birth"], "15-06-2005")

    def test_rejects_invalid_email_formats(self):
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
        ]
        for bad_email in bad_emails:
            with self.subTest(email=bad_email):
                result = self.auth.register_user(
                    self.make_user(email=bad_email),
                    "Pass1234",
                    "01-01-2005",
                    today=self.today,
                )
                self.assertFalse(result["success"])

    def test_rejects_weak_passwords(self):
        weak_passwords = [
            "Pass1",       # under 8 characters
            "Password",    # no digit
            "password1",   # no uppercase
        ]
        for password in weak_passwords:
            with self.subTest(password=password):
                result = self.auth.register_user(
                    self.make_user(),
                    password,
                    "01-01-2005",
                    today=self.today,
                )
                self.assertFalse(result["success"])

    def test_rejects_under_16_future_and_invalid_dob(self):
        bad_dobs = [
            "22-12-2010",  # turns 16 tomorrow (still 15)
            "01-01-2027",  # future date
            "01/01/2005",  # wrong format
            "2005-01-01",  # wrong order (YYYY-MM-DD)
            "30-02-2005",  # invalid calendar date
            "01012010",    # missing hyphens
        ]
        for dob in bad_dobs:
            with self.subTest(dob=dob):
                result = self.auth.register_user(
                    self.make_user(),
                    "Pass1234",
                    dob,
                    today=self.today,
                )
                self.assertFalse(result["success"])

    def test_accepts_user_turning_16_today(self):
        result = self.auth.register_user(
            self.make_user(),
            "Pass1234",
            "21-12-2010",
            today=self.today,
        )
        self.assertTrue(result["success"])

    def test_rejects_duplicate_email_case_insensitive(self):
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

        with open(self.store_path, "r", encoding="utf-8") as file:
            saved_users = json.load(file)
        self.assertEqual(len(saved_users), 1)

    def test_rejects_blank_name(self):
        result = self.auth.register_user(
            self.make_user(first_name="   "),
            "Pass1234",
            "01-01-2005",
            today=self.today,
        )
        self.assertFalse(result["success"])

    def test_rejects_corrupt_json_store(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")

        result = self.auth.register_user(
            self.make_user(),
            "Pass1234",
            "01-01-2005",
            today=self.today,
        )
        self.assertFalse(result["success"])


if __name__ == "__main__":
    unittest.main()