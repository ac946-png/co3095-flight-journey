# Story #3 (update_profile) - random black-box tests (fixed seed so results repeat)

import os
import random
import string
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestUpdateProfileRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)
        self.rng = random.Random(42)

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

    # Random testing - 20 random valid profile updates all save properly
    def test_random_valid_profile_updates_succeed(self):
        tlds = ["com", "org", "net", "uk", "io"]
        for i in range(20):
            first = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(1, 10)))
            last = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(1, 10)))
            local = "".join(self.rng.choices(string.ascii_lowercase + string.digits, k=self.rng.randint(2, 8)))
            domain = "".join(self.rng.choices(string.ascii_lowercase, k=self.rng.randint(2, 8)))
            email = f"{local}{i}@{domain}.{self.rng.choice(tlds)}"

            digits = "".join(self.rng.choices(string.digits, k=self.rng.randint(10, 15)))
            prefix = self.rng.choice(["", "+"])
            sep = self.rng.choice(["", " ", "-"])
            phone = f"{prefix}{digits[:4]}{sep}{digits[4:]}"

            with self.subTest(iteration=i, email=email, phone=phone):
                result = self.auth.update_profile(
                    self.alice_id,
                    first_name=first,
                    last_name=last,
                    email=email,
                    phone_number=phone,
                )
                self.assertTrue(result["success"])
                self.assertEqual(result["user"]["first_name"], first)
                self.assertEqual(result["user"]["last_name"], last)
                self.assertEqual(result["user"]["email"], email.lower())
                self.assertEqual(result["user"]["phone_number"], phone)

    # Random testing - 20 random bad phone numbers all fail
    def test_random_invalid_phones_rejected(self):
        for i in range(20):
            category = self.rng.choice(["too_short", "too_long", "bad_chars"])
            if category == "too_short":
                phone = "".join(self.rng.choices(string.digits, k=self.rng.randint(1, 9)))
            elif category == "too_long":
                phone = "".join(self.rng.choices(string.digits, k=self.rng.randint(16, 20)))
            else:
                phone = (
                        "".join(self.rng.choices(string.digits, k=5))
                        + self.rng.choice(string.ascii_letters)
                        + "".join(self.rng.choices(string.digits, k=6))
                )

            with self.subTest(iteration=i, category=category, phone=phone):
                result = self.auth.update_profile(self.alice_id, phone_number=phone)
                self.assertFalse(result["success"])

    # Random testing - 20 random bad email formats all fail
    def test_random_invalid_emails_rejected(self):
        for i in range(20):
            local = "".join(self.rng.choices(string.ascii_lowercase, k=self.rng.randint(2, 6)))
            domain = "".join(self.rng.choices(string.ascii_lowercase, k=self.rng.randint(2, 6)))
            category = self.rng.choice(["no_at", "double_dot", "short_tld", "dot_before_at"])
            if category == "no_at":
                email = f"{local}{domain}"
            elif category == "double_dot":
                email = f"{local}..x@{domain}.com"
            elif category == "short_tld":
                email = f"{local}@{domain}.{self.rng.choice(string.ascii_lowercase)}"
            else:
                email = f"{local}.@{domain}.com"

            with self.subTest(iteration=i, category=category, email=email):
                result = self.auth.update_profile(self.alice_id, email=email)
                self.assertFalse(result["success"])

    # Random testing - messy or None inputs never crash update_profile
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " .@-+_()"

        def rand_val():
            if self.rng.random() < 0.35:
                return None
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 20)))

        for i in range(30):
            user_id = self.rng.choice([self.alice_id, self.bob_id, rand_val()])
            with self.subTest(iteration=i):
                result = self.auth.update_profile(
                    user_id,
                    first_name=rand_val(),
                    last_name=rand_val(),
                    email=rand_val(),
                    phone_number=rand_val(),
                )
                self.assertIsInstance(result, dict)
                self.assertIsInstance(result.get("success"), bool)
                if not result["success"]:
                    self.assertIsInstance(result.get("error"), str)
                    self.assertTrue(result["error"])


if __name__ == "__main__":
    unittest.main()