# Story #31 (password_reset) - black-box specification tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestPasswordResetSpecification(unittest.TestCase):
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

    # Equivalence partitioning - valid request makes a 6-digit code and saves it hashed
    def test_ep_request_reset_generates_6_digit_hashed_code(self):
        result = self.auth.request_password_reset("  ALICE@Example.COM ", now=self.now)

        self.assertTrue(result["success"])
        self.assertEqual(len(result["reset_code"]), 6)
        self.assertTrue(result["reset_code"].isascii() and result["reset_code"].isdigit())
        self.assertEqual(
            result["expires_at"],
            (self.now + timedelta(minutes=15)).isoformat(),
        )

        saved = self._load_users()[0]
        self.assertNotEqual(saved["reset_code_hash"], result["reset_code"])
        self.assertTrue(saved["reset_code_salt"])
        self.assertEqual(saved["reset_code_expires_at"], result["expires_at"])

    # Equivalence partitioning - blank, missing or unknown emails fail on request
    def test_ep_request_reset_rejects_blank_or_unknown_email(self):
        for bad_email in ["", "   ", None]:
            with self.subTest(email=bad_email):
                result = self.auth.request_password_reset(bad_email, now=self.now)
                self.assertFalse(result["success"])
                self.assertIn("required", result["error"].lower())

        unknown = self.auth.request_password_reset("nobody@example.com", now=self.now)
        self.assertFalse(unknown["success"])
        self.assertIn("no account", unknown["error"].lower())

    # Equivalence partitioning - requesting a new code replaces the previous one
    def test_ep_new_request_replaces_old_code(self):
        first = self.auth.request_password_reset("alice@example.com", now=self.now)
        later = self.now + timedelta(minutes=1)
        second = self.auth.request_password_reset("alice@example.com", now=later)

        self.assertTrue(first["success"])
        self.assertTrue(second["success"])
        if second["reset_code"] != first["reset_code"]:
            old_try = self.auth.reset_password(
                "alice@example.com", first["reset_code"], "NewPass123", now=later
            )
            self.assertFalse(old_try["success"])

        new_try = self.auth.reset_password(
            "alice@example.com", second["reset_code"], "NewPass123", now=later
        )
        self.assertTrue(new_try["success"])

    # Equivalence partitioning - valid reset updates password, clears code and blocks reuse
    def test_ep_valid_reset_updates_password_and_clears_code(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        later = self.now + timedelta(minutes=10)

        result = self.auth.reset_password(
            "  ALICE@Example.COM ",
            f" {code} ",
            "NewPass123",
            now=later,
        )

        self.assertTrue(result["success"])
        self.assertIn("successfully", result["message"].lower())

        saved = self._load_users()[0]
        self.assertIsNone(saved["reset_code_hash"])
        self.assertIsNone(saved["reset_code_salt"])
        self.assertIsNone(saved["reset_code_expires_at"])

        self.assertFalse(self.auth.login("alice@example.com", "Pass1234", now=later)["success"])
        self.assertTrue(self.auth.login("alice@example.com", "NewPass123", now=later)["success"])

        reused = self.auth.reset_password("alice@example.com", code, "Another123", now=later)
        self.assertFalse(reused["success"])
        self.assertIn("no active reset code", reused["error"].lower())

    # Boundary value - code works at 14m59s and expires at exactly 15m00s
    def test_bva_code_expiry_boundary(self):
        code1 = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        just_before = self.now + timedelta(minutes=14, seconds=59)
        ok = self.auth.reset_password("alice@example.com", code1, "NewPass123", now=just_before)
        self.assertTrue(ok["success"])

        req2_time = self.now + timedelta(minutes=20)
        code2 = self.auth.request_password_reset("alice@example.com", now=req2_time)["reset_code"]
        at_expiry = req2_time + timedelta(minutes=15)
        expired = self.auth.reset_password("alice@example.com", code2, "ThirdPass9", now=at_expiry)

        self.assertFalse(expired["success"])
        self.assertIn("expired", expired["error"].lower())
        saved = self._load_users()[0]
        self.assertIsNone(saved["reset_code_hash"])
        self.assertIsNone(saved["reset_code_salt"])
        self.assertIsNone(saved["reset_code_expires_at"])

    # Equivalence partitioning - blank, missing or unknown inputs fail on reset
    def test_ep_reset_rejects_missing_or_unknown_inputs(self):
        cases = [
            ("", "123456", "NewPass123"),
            (None, "123456", "NewPass123"),
            ("alice@example.com", "", "NewPass123"),
            ("alice@example.com", None, "NewPass123"),
            ("alice@example.com", "123456", ""),
            ("alice@example.com", "123456", None),
        ]
        for email, code, new_pw in cases:
            with self.subTest(email=email, code=code, new_pw=new_pw):
                result = self.auth.reset_password(email, code, new_pw, now=self.now)
                self.assertFalse(result["success"])
                self.assertIn("required", result["error"].lower())

        unknown = self.auth.reset_password("nobody@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(unknown["success"])
        self.assertIn("no account", unknown["error"].lower())

    # Equivalence partitioning - resetting without requesting a code first fails
    def test_ep_reset_without_active_code_rejected(self):
        result = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(result["success"])
        self.assertIn("no active reset code", result["error"].lower())

    # Equivalence partitioning - wrong or malformed codes fail without cancelling the real code
    def test_ep_reset_rejects_wrong_or_malformed_code(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        wrong_code = "000000" if code != "000000" else "111111"

        for bad_code in [wrong_code, "12345", "1234567", "abcdef", "\u0661\u0662\u0663\u0664\u0665\u0666"]:
            with self.subTest(code=bad_code):
                result = self.auth.reset_password("alice@example.com", bad_code, "NewPass123", now=self.now)
                self.assertFalse(result["success"])
                self.assertIn("invalid reset code", result["error"].lower())

        valid = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(valid["success"])

    # Boundary value - new password length at 7 (fail) and 8 (pass)
    def test_bva_new_password_length(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]

        too_short = self.auth.reset_password("alice@example.com", code, "NewP123", now=self.now)
        self.assertFalse(too_short["success"])
        self.assertIn("8 characters", too_short["error"].lower())

        exact = self.auth.reset_password("alice@example.com", code, "NewPass1", now=self.now)
        self.assertTrue(exact["success"])

    # Equivalence partitioning - missing uppercase or digit fails and keeps the code usable
    def test_ep_weak_new_passwords_rejected_and_code_kept(self):
        code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]

        for bad_pw, keyword in [("Password", "digit"), ("password1", "uppercase")]:
            with self.subTest(password=bad_pw):
                result = self.auth.reset_password("alice@example.com", code, bad_pw, now=self.now)
                self.assertFalse(result["success"])
                self.assertIn(keyword, result["error"].lower())

        valid = self.auth.reset_password("alice@example.com", code, "NewPass123", now=self.now)
        self.assertTrue(valid["success"])

    # Equivalence partitioning - blocks reusing the current password or the last replaced password
    def test_ep_rejects_reusing_current_and_previous_password(self):
        code1 = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]

        same_as_current = self.auth.reset_password("alice@example.com", code1, "Pass1234", now=self.now)
        self.assertFalse(same_as_current["success"])
        self.assertIn("previous", same_as_current["error"].lower())

        self.assertTrue(
            self.auth.reset_password("alice@example.com", code1, "NewPass123", now=self.now)["success"]
        )

        later = self.now + timedelta(minutes=1)
        code2 = self.auth.request_password_reset("alice@example.com", now=later)["reset_code"]

        old_reuse = self.auth.reset_password("alice@example.com", code2, "Pass1234", now=later)
        cur_reuse = self.auth.reset_password("alice@example.com", code2, "NewPass123", now=later)
        self.assertFalse(old_reuse["success"])
        self.assertFalse(cur_reuse["success"])
        self.assertIn("previous", old_reuse["error"].lower())
        self.assertIn("previous", cur_reuse["error"].lower())

        self.assertTrue(
            self.auth.reset_password("alice@example.com", code2, "ThirdPass9", now=later)["success"]
        )

    # Equivalence partitioning - successful password reset also unlocks a locked account
    def test_ep_reset_unlocks_locked_account(self):
        for _ in range(3):
            self.auth.login("alice@example.com", "Wrong123", now=self.now)

        code = self.auth.request_password_reset(
            "alice@example.com", now=self.now + timedelta(minutes=1)
        )["reset_code"]
        reset_time = self.now + timedelta(minutes=2)
        reset = self.auth.reset_password("alice@example.com", code, "NewPass123", now=reset_time)
        self.assertTrue(reset["success"])

        login = self.auth.login("alice@example.com", "NewPass123", now=reset_time)
        self.assertTrue(login["success"])
        saved = self._load_users()[0]
        self.assertEqual(saved["failed_attempts"], 0)
        self.assertIsNone(saved["locked_until"])

    # Equivalence partitioning - broken JSON or non-list file fails safely
    def test_ep_invalid_json_store_rejected(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")
        req_corrupt = self.auth.request_password_reset("alice@example.com", now=self.now)
        res_corrupt = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(req_corrupt["success"])
        self.assertFalse(res_corrupt["success"])
        self.assertIn("invalid json", req_corrupt["error"].lower())
        self.assertIn("invalid json", res_corrupt["error"].lower())

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        req_shape = self.auth.request_password_reset("alice@example.com", now=self.now)
        res_shape = self.auth.reset_password("alice@example.com", "123456", "NewPass123", now=self.now)
        self.assertFalse(req_shape["success"])
        self.assertFalse(res_shape["success"])
        self.assertIn("format is invalid", req_shape["error"].lower())
        self.assertIn("format is invalid", res_shape["error"].lower())


if __name__ == "__main__":
    unittest.main()