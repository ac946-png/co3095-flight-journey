# Story #2 (login) - random black-box tests (fixed seed so results repeat)

import json
import os
import random
import string
import tempfile
import unittest
from datetime import date, datetime

from models.user import User
from services.auth_service import AuthService


class TestLoginRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)
        self.now = datetime(2026, 12, 21, 12, 0, 0)
        self.rng = random.Random(42)

        user = User("", "Alice", "Smith", "alice@example.com", "")
        self.auth.register_user(user, "Pass1234", "15-06-2005", today=self.today)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _reset_lockout(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            users = json.load(file)
        users[0]["failed_attempts"] = 0
        users[0]["locked_until"] = None
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)

    # Random testing - random casing and spaces on valid email still log in
    def test_random_valid_login_formatting(self):
        base = "alice@example.com"
        for i in range(10):
            mixed = "".join(
                ch.upper() if self.rng.random() < 0.5 else ch.lower()
                for ch in base
            )
            padded = (" " * self.rng.randint(0, 3)) + mixed + (" " * self.rng.randint(0, 3))
            with self.subTest(iteration=i, email=padded):
                result = self.auth.login(padded, "Pass1234", now=self.now)
                self.assertTrue(result["success"])
                self.assertEqual(result["user"]["email"], base)

    # Random testing - 12 random wrong passwords fail and lock on every 3rd try
    def test_random_wrong_passwords_never_log_in(self):
        for i in range(12):
            if i % 3 == 0:
                self._reset_lockout()

            wrong_pw = "".join(
                self.rng.choices(string.ascii_letters + string.digits, k=self.rng.randint(1, 14))
            )
            if wrong_pw == "Pass1234":
                wrong_pw += "x"

            with self.subTest(iteration=i, password=wrong_pw):
                result = self.auth.login("alice@example.com", wrong_pw, now=self.now)
                self.assertFalse(result["success"])
                if i % 3 == 2:
                    self.assertIn("locked", result["error"].lower())
                else:
                    self.assertIn("incorrect", result["error"].lower())

    # Random testing - 15 random unknown emails all fail
    def test_random_unknown_emails_rejected(self):
        for i in range(15):
            name = "".join(self.rng.choices(string.ascii_lowercase, k=self.rng.randint(4, 10)))
            email = f"{name}{i}@unknown.example"
            with self.subTest(iteration=i, email=email):
                result = self.auth.login(email, "Pass1234", now=self.now)
                self.assertFalse(result["success"])
                self.assertIn("no account", result["error"].lower())

    # Random testing - messy or None inputs never crash login
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " .@-+_/"

        def rand_val():
            if self.rng.random() < 0.25:
                return None
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 18)))

        for i in range(25):
            email = rand_val()
            password = rand_val()
            with self.subTest(iteration=i):
                result = self.auth.login(email, password, now=self.now)
                self.assertIsInstance(result, dict)
                self.assertIsInstance(result.get("success"), bool)
                if not result["success"]:
                    self.assertIsInstance(result.get("error"), str)
                    self.assertTrue(result["error"])


if __name__ == "__main__":
    unittest.main()