# Story #30 (passport_service) - random black-box tests (fixed seed so results repeat)

import random
import string
import unittest
from datetime import date, timedelta

from services.passport_service import PassportService


class TestPassportServiceRandom(unittest.TestCase):
    def setUp(self):
        self.service = PassportService()
        self.rng = random.Random(42)

    def _random_passport_number(self, code):
        if code == "GB":
            return "".join(self.rng.choices(string.digits, k=9))
        if code == "IT":
            return "".join(self.rng.choices(string.ascii_uppercase, k=2)) + "".join(
                self.rng.choices(string.digits, k=7)
            )
        if code == "FR":
            return (
                    "".join(self.rng.choices(string.digits, k=2))
                    + "".join(self.rng.choices(string.ascii_uppercase, k=2))
                    + "".join(self.rng.choices(string.digits, k=5))
            )
        if code == "ES":
            return "".join(self.rng.choices(string.ascii_uppercase, k=3)) + "".join(
                self.rng.choices(string.digits, k=6)
            )
        if code == "CA":
            return "".join(self.rng.choices(string.ascii_uppercase, k=2)) + "".join(
                self.rng.choices(string.digits, k=6)
            )
        if code == "RO":
            return "".join(self.rng.choices(string.digits, k=self.rng.choice([8, 9])))
        de_first = "CFGHJKLMNPRTVWXYZ"
        return self.rng.choice(de_first) + "".join(
            self.rng.choices(de_first + string.digits, k=8)
        )

    # Random testing - 25 random valid passports pass all checks
    def test_random_valid_passports_pass_all_checks(self):
        codes = ["GB", "IT", "FR", "ES", "CA", "RO", "DE"]
        for i in range(25):
            code = self.rng.choice(codes)
            number = self._random_passport_number(code)
            travel = date(
                self.rng.choice([2026, 2027]),
                self.rng.randint(1, 12),
                self.rng.randint(1, 28),
            )
            expiry = travel + timedelta(days=self.rng.randint(200, 700))
            first = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(2, 8)))
            last = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(2, 8)))
            padded_name = f"  {first}   {last} "
            booking_name = f"{first.upper()} {last.lower()}"

            with self.subTest(iteration=i, code=code, number=number):
                result = self.service.validate_passport(
                    number,
                    f" {code.lower()} ",
                    expiry.strftime("%d-%m-%Y"),
                    padded_name,
                    booking_name,
                    travel.strftime("%d-%m-%Y"),
                    is_international=True,
                )
                self.assertTrue(result["success"])
                self.assertEqual(result["passport"]["nationality"], code)

    # Random testing - 20 random invalid GB passport numbers fail
    def test_random_invalid_gb_passport_numbers_rejected(self):
        for i in range(20):
            category = self.rng.choice(["too_short", "too_long", "has_letter"])
            if category == "too_short":
                number = "".join(self.rng.choices(string.digits, k=self.rng.randint(1, 8)))
            elif category == "too_long":
                number = "".join(self.rng.choices(string.digits, k=self.rng.randint(10, 14)))
            else:
                number = self.rng.choice(string.ascii_uppercase) + "".join(
                    self.rng.choices(string.digits, k=8)
                )

            with self.subTest(iteration=i, category=category, number=number):
                result = self.service.validate_passport_number(number, "GB")
                self.assertFalse(result["success"])

    # Random testing - 20 random short expiries fail international but pass domestic
    def test_random_short_international_expiry_rejected(self):
        for i in range(20):
            travel = date(
                self.rng.choice([2026, 2027]),
                self.rng.randint(1, 12),
                self.rng.randint(1, 28),
            )
            expiry = travel + timedelta(days=self.rng.randint(0, 175))

            with self.subTest(iteration=i, travel=travel, expiry=expiry):
                intl = self.service.validate_expiry(expiry, travel, is_international=True)
                dom = self.service.validate_expiry(expiry, travel, is_international=False)
                self.assertFalse(intl["success"])
                self.assertTrue(dom["success"])

    # Random testing - 20 random mismatched names all fail
    def test_random_mismatched_names_rejected(self):
        for i in range(20):
            first = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(3, 8)))
            last_a = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(3, 8)))
            last_b = last_a + "z"

            with self.subTest(iteration=i):
                result = self.service.validate_name_match(f"{first} {last_a}", f"{first} {last_b}")
                self.assertFalse(result["success"])

    # Random testing - messy or None inputs never crash validate_passport
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " -/"

        def rand_val():
            if self.rng.random() < 0.25:
                return None
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 16)))

        for i in range(30):
            flag = self.rng.choice([True, False, "yes", None])
            with self.subTest(iteration=i):
                result = self.service.validate_passport(
                    rand_val(),
                    rand_val(),
                    rand_val(),
                    rand_val(),
                    rand_val(),
                    rand_val(),
                    is_international=flag,
                )
                self.assertIsInstance(result, dict)
                self.assertIsInstance(result.get("success"), bool)
                if not result["success"]:
                    self.assertIsInstance(result.get("error"), str)
                    self.assertTrue(result["error"])


if __name__ == "__main__":
    unittest.main()