# Story #32 (co_passenger_service) - random black-box tests (fixed seed so results repeat)

import os
import random
import string
import tempfile
import unittest
from datetime import date, timedelta

from services.co_passenger_service import CoPassengerService


class TestCoPassengerServiceRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "co_passengers.json")
        self.service = CoPassengerService(store_path=self.store_path)
        self.today = date(2026, 12, 21)
        self.rng = random.Random(42)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Random testing - 20 random valid co-passengers save and load cleanly across users
    def test_random_valid_co_passengers_add_and_fetch(self):
        for i in range(20):
            user_id = f"USR-{i:04d}"
            first = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(2, 10)))
            last = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(2, 10)))
            dob = (self.today - timedelta(days=self.rng.randint(0, 30000))).strftime("%d-%m-%Y")

            nat = self.rng.choice([None, "GB", "IT", "RO"])
            if nat == "GB":
                passport = "".join(self.rng.choices(string.digits, k=9))
            elif nat == "IT":
                passport = "".join(self.rng.choices(string.ascii_uppercase, k=2)) + "".join(
                    self.rng.choices(string.digits, k=7)
                )
            elif nat == "RO":
                passport = "".join(self.rng.choices(string.digits, k=self.rng.choice([8, 9])))
            else:
                passport = "".join(
                    self.rng.choices(string.ascii_letters + string.digits, k=self.rng.randint(6, 12))
                )

            with self.subTest(iteration=i, user_id=user_id, nationality=nat):
                added = self.service.add_co_passenger(
                    user_id, first, last, dob, passport, nationality=nat, today=self.today
                )
                self.assertTrue(added["success"])
                self.assertEqual(added["co_passenger"]["passport_number"], passport.upper())

                fetched = self.service.get_co_passengers(user_id)
                self.assertTrue(fetched["success"])
                self.assertEqual(len(fetched["co_passengers"]), 1)

    # Random testing - 20 random invalid names all fail
    def test_random_invalid_names_rejected(self):
        for i in range(20):
            base = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(2, 6)))
            category = self.rng.choice(["has_digit", "has_symbol", "leading_hyphen"])
            if category == "has_digit":
                bad_name = base + self.rng.choice(string.digits) + base
            elif category == "has_symbol":
                bad_name = base + self.rng.choice(["!", "@", "_", "#"]) + base
            else:
                bad_name = "-" + base

            with self.subTest(iteration=i, category=category, name=bad_name):
                res = self.service.add_co_passenger(
                    f"USR-{i:04d}", bad_name, "Smith", "10-05-1995", "AB123456", today=self.today
                )
                self.assertFalse(res["success"])

    # Random testing - 20 random invalid general passport numbers all fail
    def test_random_invalid_general_passports_rejected(self):
        for i in range(20):
            category = self.rng.choice(["too_short", "too_long", "bad_chars"])
            if category == "too_short":
                passport = "".join(
                    self.rng.choices(string.ascii_uppercase + string.digits, k=self.rng.randint(1, 5))
                )
            elif category == "too_long":
                passport = "".join(
                    self.rng.choices(string.ascii_uppercase + string.digits, k=self.rng.randint(13, 18))
                )
            else:
                passport = (
                        "".join(self.rng.choices(string.digits, k=3))
                        + self.rng.choice(["-", "_", "!"])
                        + "".join(self.rng.choices(string.digits, k=4))
                )

            with self.subTest(iteration=i, category=category, passport=passport):
                res = self.service.add_co_passenger(
                    f"USR-{i:04d}", "Emma", "Smith", "10-05-1995", passport, today=self.today
                )
                self.assertFalse(res["success"])

    # Random testing - 20 random future or over-120 DOBs all fail
    def test_random_invalid_future_and_overage_dobs_rejected(self):
        for i in range(20):
            category = self.rng.choice(["future", "too_old"])
            if category == "future":
                dob = (self.today + timedelta(days=self.rng.randint(1, 3650))).strftime("%d-%m-%Y")
            else:
                dob = date(
                    self.rng.randint(1850, 1904),
                    self.rng.randint(1, 12),
                    self.rng.randint(1, 28),
                ).strftime("%d-%m-%Y")

            with self.subTest(iteration=i, category=category, dob=dob):
                res = self.service.add_co_passenger(
                    f"USR-{i:04d}", "Emma", "Smith", dob, "AB123456", today=self.today
                )
                self.assertFalse(res["success"])

    # Random testing - adds 5 co-passengers, edits in random order and removes them all
    def test_random_edit_and_remove_lifecycle(self):
        seed_names = ["Alex", "Ben", "Cara", "Dan", "Eva"]
        ids = []
        for i, name in enumerate(seed_names, start=1):
            res = self.service.add_co_passenger(
                "USR-0001", name, "Smith", f"{i:02d}-05-1995", f"10000000{i}", today=self.today
            )
            self.assertTrue(res["success"])
            ids.append(res["co_passenger"]["passenger_id"])

        self.rng.shuffle(ids)
        for idx, cp_id in enumerate(ids):
            new_last = "".join(self.rng.choices(string.ascii_letters, k=self.rng.randint(3, 8)))
            edited = self.service.edit_co_passenger("USR-0001", cp_id, last_name=new_last)
            self.assertTrue(edited["success"])
            self.assertEqual(edited["co_passenger"]["last_name"], new_last)

            removed = self.service.remove_co_passenger("USR-0001", cp_id)
            self.assertTrue(removed["success"])
            remaining = self.service.get_co_passengers("USR-0001")["co_passengers"]
            self.assertEqual(len(remaining), len(ids) - idx - 1)

    # Random testing - messy or None inputs never crash any co-passenger method
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " -'/_!@"

        def rand_val():
            pick = self.rng.random()
            if pick < 0.25:
                return None
            if pick < 0.35:
                return self.rng.randint(-100, 100)
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 18)))

        for i in range(25):
            with self.subTest(iteration=i):
                results = [
                    self.service.get_co_passengers(rand_val()),
                    self.service.add_co_passenger(
                        rand_val(), rand_val(), rand_val(), rand_val(), rand_val(),
                        nationality=rand_val(), today=self.today,
                    ),
                    self.service.edit_co_passenger(
                        rand_val(), rand_val(),
                        first_name=rand_val(), last_name=rand_val(),
                        date_of_birth=rand_val(), passport_number=rand_val(),
                        nationality=rand_val(), today=self.today,
                    ),
                    self.service.remove_co_passenger(rand_val(), rand_val()),
                ]
                for res in results:
                    self.assertIsInstance(res, dict)
                    self.assertIsInstance(res.get("success"), bool)
                    if not res["success"]:
                        self.assertIsInstance(res.get("error"), str)
                        self.assertTrue(res["error"])


if __name__ == "__main__":
    unittest.main()