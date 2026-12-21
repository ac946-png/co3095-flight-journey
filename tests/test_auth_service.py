import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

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


class TestAuthServiceLogin(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)
        self.now = datetime(2026, 12, 21, 12, 0, 0)

        user = User(
            user_id="",
            first_name="Alice",
            last_name="Smith",
            email="alice@example.com",
            password_hash="",
        )
        self.auth.register_user(user, "Pass1234", "15-06-2005", today=self.today)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_saved_users(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def test_valid_login_succeeds_and_is_case_insensitive(self):
        result = self.auth.login("  ALICE@Example.com ", "Pass1234", now=self.now)

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertEqual(result["user"]["user_id"], "USR-0001")
        self.assertNotIn("password_hash", result["user"])
        self.assertNotIn("password_salt", result["user"])

    def test_unknown_account_returns_error(self):
        result = self.auth.login("nobody@example.com", "Pass1234", now=self.now)

        self.assertFalse(result["success"])
        self.assertIn("no account", result["error"].lower())

    def test_wrong_password_increments_attempts_and_resets_on_success(self):
        first_fail = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        second_fail = self.auth.login("alice@example.com", "Wrong123", now=self.now)

        self.assertFalse(first_fail["success"])
        self.assertFalse(second_fail["success"])
        self.assertEqual(self._load_saved_users()[0]["failed_attempts"], 2)
        self.assertIsNone(self._load_saved_users()[0]["locked_until"])

        success = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertTrue(success["success"])
        self.assertEqual(self._load_saved_users()[0]["failed_attempts"], 0)

        next_fail = self.auth.login("alice@example.com", "Wrong123", now=self.now)
        self.assertFalse(next_fail["success"])
        self.assertEqual(self._load_saved_users()[0]["failed_attempts"], 1)
        self.assertIsNone(self._load_saved_users()[0]["locked_until"])

    def test_three_failed_attempts_lock_account_for_15_minutes(self):
        for _ in range(3):
            fail = self.auth.login("alice@example.com", "Wrong123", now=self.now)
            self.assertFalse(fail["success"])

        saved = self._load_saved_users()[0]
        self.assertEqual(saved["failed_attempts"], 3)
        self.assertEqual(
            saved["locked_until"],
            (self.now + timedelta(minutes=15)).isoformat(),
        )

        # This will make sure that the account doesn't unlock early.
        almost_unlocked = self.now + timedelta(minutes=14, seconds=59)
        blocked = self.auth.login("alice@example.com", "Pass1234", now=almost_unlocked)
        self.assertFalse(blocked["success"])
        self.assertIn("locked", blocked["error"].lower())

    def test_locked_and_unknown_accounts_get_different_messages(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        locked = self.auth.login(
            "alice@example.com",
            "Pass1234",
            now=self.now + timedelta(minutes=5),
        )
        unknown = self.auth.login(
            "unknown@example.com",
            "Pass1234",
            now=self.now + timedelta(minutes=5),
        )

        self.assertFalse(locked["success"])
        self.assertFalse(unknown["success"])
        self.assertNotEqual(locked["error"], unknown["error"])

    def test_account_unlocks_after_15_minutes(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        after_lockout = self.now + timedelta(minutes=15)
        result = self.auth.login("alice@example.com", "Pass1234", now=after_lockout)

        self.assertTrue(result["success"])
        saved = self._load_saved_users()[0]
        self.assertEqual(saved["failed_attempts"], 0)
        self.assertIsNone(saved["locked_until"])

    def test_wrong_password_after_lock_expires_starts_fresh_count(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        after_lockout = self.now + timedelta(minutes=15)
        fail_again = self.auth.login("alice@example.com", "Wrong123", now=after_lockout)

        self.assertFalse(fail_again["success"])
        saved = self._load_saved_users()[0]
        self.assertEqual(saved["failed_attempts"], 1)
        self.assertIsNone(saved["locked_until"])

    def test_rejects_empty_email_or_password(self):
        self.assertFalse(self.auth.login("", "Pass1234", now=self.now)["success"])
        self.assertFalse(self.auth.login("alice@example.com", "", now=self.now)["success"])

    def test_login_rejects_corrupt_json_store(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")

        result = self.auth.login("alice@example.com", "Pass1234", now=self.now)
        self.assertFalse(result["success"])


if __name__ == "__main__":
    unittest.main()