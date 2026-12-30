# Story #1 (register_user) - random black-box tests (fixed seed so results repeat)

import json
import os
import random
import string
import tempfile
import unittest
from datetime import date, timedelta

from models.user import User
from services.auth_service import AuthService


class TestRegisterUserRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)
        self.rng = random.Random(42)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Random testing - 25 random valid users all register properly
    def test_random_valid_users_register_successfully(self):
        tlds = ["com", "org", "net", "uk", "io"]
        for i in range(25):
            first = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(1, 10)))
            last = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(1, 10)))
            local_start = self.rng.choice(string.ascii_lowercase + string.digits)
            local_rest = "".join(
                self.rng.choices(string.ascii_lowercase + string.digits, k=self.rng.randint(1, 8))
            )
            domain = "".join(
                self.rng.choices(string.ascii_lowercase + string.digits, k=self.rng.randint(2, 8))
            )
            email = f"{local_start}{local_rest}{i}@{domain}.{self.rng.choice(tlds)}"

            pw_chars = [
                           self.rng.choice(string.ascii_uppercase),
                           self.rng.choice(string.digits),
                       ] + self.rng.choices(string.ascii_letters + string.digits, k=self.rng.randint(6, 12))
            self.rng.shuffle(pw_chars)
            password = "".join(pw_chars)

            dob = date(
                self.rng.randint(1950, 2009),
                self.rng.randint(1, 12),
                self.rng.randint(1, 28),
            ).strftime("%d-%m-%Y")

            user = User("", first, last, email, "")
            with self.subTest(iteration=i, email=email):
                result = self.auth.register_user(user, password, dob, today=self.today)
                self.assertTrue(result["success"])
                self.assertEqual(result["user"]["email"], email.lower())

        with open(self.store_path, "r", encoding="utf-8") as file:
            self.assertEqual(len(json.load(file)), 25)

    # Random testing - 25 random weak passwords all fail
    def test_random_invalid_passwords_rejected(self):
        for i in range(25):
            category = self.rng.choice(["too_short", "no_digit", "no_upper"])
            if category == "too_short":
                password = "".join(
                    self.rng.choices(string.ascii_letters + string.digits, k=self.rng.randint(0, 7))
                )
            elif category == "no_digit":
                password = "".join(
                    self.rng.choices(string.ascii_letters, k=self.rng.randint(8, 15))
                )
            else:
                password = "".join(
                    self.rng.choices(string.ascii_lowercase + string.digits, k=self.rng.randint(8, 15))
                )

            user = User("", "Alice", "Smith", f"u{i}@example.com", "")
            with self.subTest(iteration=i, category=category, password=password):
                result = self.auth.register_user(user, password, "01-01-2000", today=self.today)
                self.assertFalse(result["success"])

    # Random testing - 20 random bad or underage DOBs all fail
    def test_random_invalid_dobs_rejected(self):
        for i in range(20):
            category = self.rng.choice(["under_16", "future", "wrong_format"])
            if category == "under_16":
                dob = date(
                    self.rng.randint(2011, 2025),
                    self.rng.randint(1, 12),
                    self.rng.randint(1, 28),
                ).strftime("%d-%m-%Y")
            elif category == "future":
                dob = (self.today + timedelta(days=self.rng.randint(1, 3650))).strftime("%d-%m-%Y")
            else:
                dob = (
                    f"{self.rng.randint(1, 28):02d}/"
                    f"{self.rng.randint(1, 12):02d}/"
                    f"{self.rng.randint(1980, 2005)}"
                )

            user = User("", "Alice", "Smith", f"d{i}@example.com", "")
            with self.subTest(iteration=i, category=category, dob=dob):
                result = self.auth.register_user(user, "Pass1234", dob, today=self.today)
                self.assertFalse(result["success"])

    # Random testing - messy or None inputs never crash the function
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " .@-+_/"

        def rand_val():
            if self.rng.random() < 0.2:
                return None
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 20)))

        for i in range(30):
            user = User(rand_val(), rand_val(), rand_val(), rand_val(), "")
            password = rand_val()
            dob = rand_val()
            with self.subTest(iteration=i):
                result = self.auth.register_user(user, password, dob, today=self.today)
                self.assertIsInstance(result, dict)
                self.assertIsInstance(result.get("success"), bool)
                if not result["success"]:
                    self.assertIsInstance(result.get("error"), str)
                    self.assertTrue(result["error"])


if __name__ == "__main__":
    unittest.main()