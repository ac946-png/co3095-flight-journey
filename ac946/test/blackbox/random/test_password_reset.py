# Story #31 (password_reset) - random black-box tests (fixed seed so results repeat)

import json
import os
import random
import string
import tempfile
import unittest
from datetime import date, datetime, timedelta

from models.user import User
from services.auth_service import AuthService


class TestPasswordResetRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 22)
        self.now = datetime(2026, 12, 22, 12, 0, 0)
        self.rng = random.Random(42)

        user = User("", "Alice", "Smith", "alice@example.com", "")
        self.auth.register_user(user, "Pass1234", "15-06-2005", today=self.today)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Random testing - random email casing and spaces still generate valid 6-digit codes
    def test_random_reset_codes_are_valid_6_digit_strings(self):
        base = "alice@example.com"
        for i in range(15):
            mixed = "".join(ch.upper() if self.rng.random() < 0.5 else ch.lower() for ch in base)
            padded = (" " * self.rng.randint(0, 3)) + mixed + (" " * self.rng.randint(0, 3))
            with self.subTest(iteration=i, email=padded):
                result = self.auth.request_password_reset(padded, now=self.now)
                self.assertTrue(result["success"])
                code = result["reset_code"]
                self.assertEqual(len(code), 6)
                self.assertTrue(code.isascii() and code.isdigit())
                with open(self.store_path, "r", encoding="utf-8") as file:
                    saved = json.load(file)[0]
                self.assertNotEqual(saved["reset_code_hash"], code)

    # Random testing - 20 random wrong 6-digit codes all fail while real code stays valid
    def test_random_wrong_codes_rejected(self):
        real_code = self.auth.request_password_reset("alice@example.com", now=self.now)["reset_code"]
        for i in range(20):
            guess = f"{self.rng.randint(0, 999999):06d}"
            if guess == real_code:
                continue
            with self.subTest(iteration=i, guess=guess):
                result = self.auth.reset_password("alice@example.com", guess, "NewPass123", now=self.now)
                self.assertFalse(result["success"])
                self.assertIn("invalid reset code", result["error"].lower())

        ok = self.auth.reset_password("alice@example.com", real_code, "NewPass123", now=self.now)
        self.assertTrue(ok["success"])

    # Random testing - 8 sequential resets with random valid passwords and times all succeed
    def test_random_valid_resets_succeed(self):
        current_pw = "Pass1234"
        prev_pw = None
        for i in range(8):
            req_time = self.now + timedelta(minutes=i * 20)
            code = self.auth.request_password_reset("alice@example.com", now=req_time)["reset_code"]

            chars = [
                        self.rng.choice(string.ascii_uppercase),
                        self.rng.choice(string.digits),
                    ] + self.rng.choices(string.ascii_letters + string.digits, k=self.rng.randint(6, 12))
            self.rng.shuffle(chars)
            new_pw = "".join(chars)
            if new_pw in {current_pw, prev_pw}:
                new_pw += "A1"

            reset_time = req_time + timedelta(
                minutes=self.rng.randint(0, 14),
                seconds=self.rng.randint(0, 59),
            )
            with self.subTest(iteration=i):
                reset = self.auth.reset_password("alice@example.com", code, new_pw, now=reset_time)
                self.assertTrue(reset["success"])
                self.assertTrue(self.auth.login("alice@example.com", new_pw, now=reset_time)["success"])

            prev_pw = current_pw
            current_pw = new_pw

    # Random testing - messy or None inputs never crash either reset method
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " .@-"

        def rand_val():
            pick = self.rng.random()
            if pick < 0.2:
                return None
            if pick < 0.35:
                return self.rng.randint(0, 999999)
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 16)))

        for i in range(25):
            with self.subTest(iteration=i):
                req_res = self.auth.request_password_reset(rand_val(), now=self.now)
                res_res = self.auth.reset_password(rand_val(), rand_val(), rand_val(), now=self.now)
                for res in (req_res, res_res):
                    self.assertIsInstance(res, dict)
                    self.assertIsInstance(res.get("success"), bool)
                    if not res["success"]:
                        self.assertIsInstance(res.get("error"), str)
                        self.assertTrue(res["error"])


if __name__ == "__main__":
    unittest.main()