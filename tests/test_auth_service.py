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


class TestAuthServiceUpdateProfile(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

        alice = User(
            user_id="",
            first_name="Alice",
            last_name="Smith",
            email="alice@example.com",
            password_hash="",
        )
        bob = User(
            user_id="",
            first_name="Bob",
            last_name="Brown",
            email="bob@example.com",
            password_hash="",
        )
        self.alice_id = self.auth.register_user(
            alice, "Pass1234", "15-06-2005", today=self.today
        )["user"]["user_id"]
        self.bob_id = self.auth.register_user(
            bob, "Pass1234", "20-08-2004", today=self.today
        )["user"]["user_id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_saved_users(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def test_valid_update_saves_changes_to_json(self):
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

        saved_alice = self._load_saved_users()[0]
        self.assertEqual(saved_alice["first_name"], "Alicia")
        self.assertEqual(saved_alice["last_name"], "Jones")
        self.assertEqual(saved_alice["email"], "alicia.jones@example.com")
        self.assertEqual(saved_alice["phone_number"], "+44 7700 900123")

        # This makes sure that login works with the updated email
        self.assertTrue(self.auth.login("alicia.jones@example.com", "Pass1234")["success"])

    def test_allows_keeping_own_email_when_updating_other_fields(self):
        result = self.auth.update_profile(
            self.alice_id,
            email="ALICE@Example.com",
            phone_number="07700900123",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["user"]["email"], "alice@example.com")
        self.assertEqual(self._load_saved_users()[0]["phone_number"], "07700900123")

    def test_partial_update_only_changes_given_fields(self):
        result = self.auth.update_profile(self.alice_id, phone_number="07700 900456")

        self.assertTrue(result["success"])
        saved_alice = self._load_saved_users()[0]
        self.assertEqual(saved_alice["first_name"], "Alice")
        self.assertEqual(saved_alice["last_name"], "Smith")
        self.assertEqual(saved_alice["email"], "alice@example.com")
        self.assertEqual(saved_alice["phone_number"], "07700 900456")

    def test_rejects_duplicate_email_used_by_another_account(self):
        result = self.auth.update_profile(
            self.alice_id,
            first_name="Alicia",
            email="BOB@Example.com",
        )

        self.assertFalse(result["success"])
        self.assertIn("already exists", result["error"].lower())

        # Nothing should change if the update fails
        saved_alice = self._load_saved_users()[0]
        self.assertEqual(saved_alice["first_name"], "Alice")
        self.assertEqual(saved_alice["email"], "alice@example.com")

    def test_rejects_invalid_names(self):
        for bad_name in ["", "   "]:
            with self.subTest(first_name=bad_name):
                result = self.auth.update_profile(self.alice_id, first_name=bad_name)
                self.assertFalse(result["success"])
            with self.subTest(last_name=bad_name):
                result = self.auth.update_profile(self.alice_id, last_name=bad_name)
                self.assertFalse(result["success"])

    def test_rejects_invalid_email_formats(self):
        bad_emails = [
            "",
            "bad-email",
            "a@b.c",
            "a..b@example.com",
            "a.@example.com",
        ]
        for bad_email in bad_emails:
            with self.subTest(email=bad_email):
                result = self.auth.update_profile(self.alice_id, email=bad_email)
                self.assertFalse(result["success"])

    def test_rejects_invalid_phone_numbers(self):
        bad_phones = [
            "",
            "   ",
            "12345",             # too short
            "1234567890123456",  # too long
            "07700abc123",       # contains letters
            "++447700900123",    # double plus sign
            "07700+900123",      # plus sign not at the start
            "() - ",             # no digits
        ]
        for bad_phone in bad_phones:
            with self.subTest(phone=bad_phone):
                result = self.auth.update_profile(self.alice_id, phone_number=bad_phone)
                self.assertFalse(result["success"])

    def test_accepts_common_phone_formats(self):
        valid_phones = [
            "07700900123",
            "07700 900123",
            "+44 7700 900123",
            "(020) 7946 0958",
            "+44-20-7946-0958",
        ]
        for phone in valid_phones:
            with self.subTest(phone=phone):
                result = self.auth.update_profile(self.alice_id, phone_number=phone)
                self.assertTrue(result["success"])

    def test_rejects_unknown_or_blank_user_id(self):
        self.assertFalse(self.auth.update_profile("USR-9999", first_name="New")["success"])
        self.assertFalse(self.auth.update_profile("", first_name="New")["success"])
        self.assertFalse(self.auth.update_profile("   ", first_name="New")["success"])

    def test_rejects_when_no_fields_provided(self):
        result = self.auth.update_profile(self.alice_id)
        self.assertFalse(result["success"])

    def test_update_profile_rejects_corrupt_json_store(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")

        result = self.auth.update_profile(self.alice_id, first_name="Alicia")
        self.assertFalse(result["success"])


class TestAuthServicePasswordReset(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 22)
        self.now = datetime(2026, 12, 22, 12, 0, 0)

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

    def test_request_reset_generates_6_digit_code_and_stores_it_hashed(self):
        result = self.auth.request_password_reset("  ALICE@Example.com ", now=self.now)

        self.assertTrue(result["success"])
        self.assertEqual(len(result["reset_code"]), 6)
        self.assertTrue(result["reset_code"].isascii() and result["reset_code"].isdigit())
        self.assertEqual(
            result["expires_at"],
            (self.now + timedelta(minutes=15)).isoformat(),
        )

        saved = self._load_saved_users()[0]
        self.assertNotEqual(saved["reset_code_hash"], result["reset_code"])
        self.assertTrue(saved["reset_code_salt"])
        self.assertEqual(saved["reset_code_expires_at"], result["expires_at"])

    def test_request_reset_rejects_blank_or_unknown_email(self):
        self.assertFalse(self.auth.request_password_reset("", now=self.now)["success"])
        self.assertFalse(self.auth.request_password_reset("   ", now=self.now)["success"])
        self.assertFalse(
            self.auth.request_password_reset("nobody@example.com", now=self.now)["success"]
        )

    def test_new_reset_request_replaces_previous_code(self):
        first = self.auth.request_password_reset("alice@example.com", now=self.now)
        second = self.auth.request_password_reset(
            "alice@example.com",
            now=self.now + timedelta(minutes=1),
        )

        self.assertTrue(first["success"])
        self.assertTrue(second["success"])
        if second["reset_code"] != first["reset_code"]:
            old_attempt = self.auth.reset_password(
                "alice@example.com",
                first["reset_code"],
                "NewPass123",
                now=self.now + timedelta(minutes=1),
            )
            self.assertFalse(old_attempt["success"])

        new_attempt = self.auth.reset_password(
            "alice@example.com",
            second["reset_code"],
            "NewPass123",
            now=self.now + timedelta(minutes=1),
        )
        self.assertTrue(new_attempt["success"])

    def test_valid_reset_updates_password_clears_code_and_allows_login(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        almost_expired = self.now + timedelta(minutes=14, seconds=59)

        result = self.auth.reset_password(
            "  ALICE@Example.com ",
            f" {code} ",
            "NewPass123",
            now=almost_expired,
        )

        self.assertTrue(result["success"])
        saved = self._load_saved_users()[0]
        self.assertIsNone(saved["reset_code_hash"])
        self.assertIsNone(saved["reset_code_salt"])
        self.assertIsNone(saved["reset_code_expires_at"])

        self.assertFalse(self.auth.login("alice@example.com", "Pass1234", now=almost_expired)["success"])
        self.assertTrue(self.auth.login("alice@example.com", "NewPass123", now=almost_expired)["success"])

        # Reusing the same code after a successful reset has to fail
        reused = self.auth.reset_password(
            "alice@example.com",
            code,
            "Another123",
            now=almost_expired,
        )
        self.assertFalse(reused["success"])

    def test_code_expires_at_15_minutes(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        expired_time = self.now + timedelta(minutes=15)

        result = self.auth.reset_password(
            "alice@example.com",
            code,
            "NewPass123",
            now=expired_time,
        )

        self.assertFalse(result["success"])
        self.assertIn("expired", result["error"].lower())
        saved = self._load_saved_users()[0]
        self.assertIsNone(saved["reset_code_hash"])
        self.assertIsNone(saved["reset_code_salt"])
        self.assertIsNone(saved["reset_code_expires_at"])

    def test_rejects_wrong_or_malformed_reset_code(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        wrong_code = "000000" if code != "000000" else "111111"

        for bad_code in [wrong_code, "12345", "1234567", "abcdef"]:
            with self.subTest(code=bad_code):
                result = self.auth.reset_password(
                    "alice@example.com",
                    bad_code,
                    "NewPass123",
                    now=self.now,
                )
                self.assertFalse(result["success"])

        # Valid code should still work after a mistyped attempt
        valid = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(valid["success"])

    def test_rejects_weak_new_passwords_and_keeps_code_usable(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]

        for weak_password in ["Pass1", "Password", "password1"]:
            with self.subTest(password=weak_password):
                result = self.auth.reset_password(
                    "alice@example.com",
                    code,
                    weak_password,
                    now=self.now,
                )
                self.assertFalse(result["success"])

        valid = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(valid["success"])

    def test_rejects_reusing_current_password(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]

        reused = self.auth.reset_password("alice@example.com", code, "Pass1234", now=self.now)
        self.assertFalse(reused["success"])
        self.assertIn("previous", reused["error"].lower())

        valid = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(valid["success"])

    def test_rejects_reusing_previously_replaced_password(self):
        first_code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        self.assertTrue(
            self.auth.reset_password("alice@example.com", first_code, "NewPass123", now=self.now)["success"]
        )

        second_code = self.auth.request_password_reset(
            "alice@example.com",
            now=self.now + timedelta(minutes=1),
        )["reset_code"]

        old_reuse = self.auth.reset_password(
            "alice@example.com",
            second_code,
            "Pass1234",
            now=self.now + timedelta(minutes=1),
        )
        current_reuse = self.auth.reset_password(
            "alice@example.com",
            second_code,
            "NewPass123",
            now=self.now + timedelta(minutes=1),
        )
        self.assertFalse(old_reuse["success"])
        self.assertFalse(current_reuse["success"])
        self.assertIn("previous", old_reuse["error"].lower())
        self.assertIn("previous", current_reuse["error"].lower())

        third_ok = self.auth.reset_password(
            "alice@example.com",
            second_code,
            "ThirdPass9",
            now=self.now + timedelta(minutes=1),
        )
        self.assertTrue(third_ok["success"])

    def test_reset_without_active_code_fails(self):
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])

    def test_reset_unlocks_locked_account(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        code = self.auth.request_password_reset(
            "alice@example.com",
            now=self.now + timedelta(minutes=1),
        )["reset_code"]
        reset = self.auth.reset_password(
            "alice@example.com",
            code,
            "NewPass123",
            now=self.now + timedelta(minutes=2),
        )
        self.assertTrue(reset["success"])

        login = self.auth.login(
            "alice@example.com",
            "NewPass123",
            now=self.now + timedelta(minutes=2),
        )
        self.assertTrue(login["success"])
        saved = self._load_saved_users()[0]
        self.assertEqual(saved["failed_attempts"], 0)
        self.assertIsNone(saved["locked_until"])

    def test_reset_rejects_blank_inputs_and_unknown_email(self):
        self.assertFalse(self.auth.reset_password("", "123456", "NewPass123", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("alice@example.com", "", "NewPass123", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("alice@example.com", "123456", "", now=self.now)["success"])
        self.assertFalse(self.auth.reset_password("nobody@example.com", "123456", "NewPass123", now=self.now)["success"])

    def test_reset_methods_reject_corrupt_json_store(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")

        self.assertFalse(self.auth.request_password_reset("alice@example.com", now=self.now)["success"])
        self.assertFalse(
            self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)["success"]
        )


if __name__ == "__main__":
    unittest.main()