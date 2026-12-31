# Story #45 (loyalty_earn) - random black-box tests (fixed seed so results repeat)

import os
import random
import string
import tempfile
import unittest

from services.loyalty_service import (
    FARE_CLASS_BASE_POINTS,
    TIER_MULTIPLIERS,
    LoyaltyService,
)


class TestLoyaltyEarnRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)
        self.rng = random.Random(42)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Random testing - 25 random fare/tier combinations match base * multiplier formula
    def test_random_calculate_points_matches_formula(self):
        fares = list(FARE_CLASS_BASE_POINTS.keys())
        tiers = list(TIER_MULTIPLIERS.keys())

        for i in range(25):
            fare = self.rng.choice(fares)
            tier = self.rng.choice(tiers)
            noisy_fare = f"  {fare.upper()} " if self.rng.random() < 0.5 else fare
            noisy_tier = f" {tier.lower()} " if self.rng.random() < 0.5 else tier
            expected = round(FARE_CLASS_BASE_POINTS[fare] * TIER_MULTIPLIERS[tier])

            with self.subTest(iteration=i, fare=fare, tier=tier):
                res = self.service.calculate_points(noisy_fare, noisy_tier)
                self.assertTrue(res["success"])
                self.assertEqual(res["points"], expected)

    # Random testing - 20 random add/award actions keep balance and tier in sync
    def test_random_add_and_award_points_accumulate_and_sync_tier(self):
        self.service.create_account("USR-0001")
        fares = list(FARE_CLASS_BASE_POINTS.keys())
        expected_total = 0

        def tier_for(points):
            if points >= 5000:
                return "Gold"
            if points >= 1000:
                return "Silver"
            return "Bronze"

        for i in range(20):
            current_tier = tier_for(expected_total)
            if self.rng.random() < 0.5:
                pts = self.rng.randint(50, 600)
                res = self.service.add_points("USR-0001", pts)
                expected_total += pts
            else:
                fare = self.rng.choice(fares)
                status = self.rng.choice(["Confirmed", "Completed"])
                res = self.service.award_flight_points(
                    "USR-0001", fare, status=status, booking_reference=f"BK-{i:03d}"
                )
                expected_total += round(FARE_CLASS_BASE_POINTS[fare] * TIER_MULTIPLIERS[current_tier])

            with self.subTest(iteration=i):
                self.assertTrue(res["success"])
                self.assertEqual(res["account"]["points"], expected_total)
                self.assertEqual(res["account"]["tier"], tier_for(expected_total))

    # Random testing - 15 random cancelled flights never alter balance or tier
    def test_random_cancelled_flights_never_change_balance(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 750)
        fares = list(FARE_CLASS_BASE_POINTS.keys())
        statuses = ["Cancelled", "canceled", " CANCELLED "]

        for i in range(15):
            fare = self.rng.choice(fares)
            status = self.rng.choice(statuses)
            with self.subTest(iteration=i, fare=fare, status=status):
                res = self.service.award_flight_points(
                    "USR-0001", fare, status=status, booking_reference=f"CX-{i:03d}"
                )
                self.assertTrue(res["success"])
                self.assertEqual(res["points_earned"], 0)
                self.assertEqual(res["account"]["points"], 750)
                self.assertEqual(res["account"]["tier"], "Bronze")

    # Random testing - 20 random invalid point values are all rejected
    def test_random_invalid_points_rejected(self):
        self.service.create_account("USR-0001")
        for i in range(20):
            bad_pts = self.rng.choice([
                self.rng.randint(-1000, 0),
                self.rng.uniform(0.1, 99.9),
                True,
                False,
                None,
                str(self.rng.randint(1, 500)),
            ])
            with self.subTest(iteration=i, points=bad_pts):
                res = self.service.add_points("USR-0001", bad_pts)
                self.assertFalse(res["success"])

    # Random testing - messy or None inputs never crash any earning method
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " -_"

        def rand_val():
            pick = self.rng.random()
            if pick < 0.25:
                return None
            if pick < 0.4:
                return self.rng.randint(-50, 50)
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 14)))

        for i in range(25):
            with self.subTest(iteration=i):
                results = [
                    self.service.create_account(rand_val()),
                    self.service.get_account(rand_val()),
                    self.service.calculate_points(rand_val(), rand_val()),
                    self.service.add_points(rand_val(), rand_val()),
                    self.service.award_flight_points(rand_val(), rand_val(), rand_val(), rand_val()),
                ]
                for res in results:
                    self.assertIsInstance(res, dict)
                    self.assertIsInstance(res.get("success"), bool)
                    if not res["success"]:
                        self.assertIsInstance(res.get("error"), str)
                        self.assertTrue(res["error"])


if __name__ == "__main__":
    unittest.main()