# Story #46 (loyalty_redeem) - random black-box tests (fixed seed so results repeat)

import os
import random
import string
import tempfile
import unittest
from decimal import Decimal, ROUND_HALF_UP

from services.loyalty_service import LoyaltyService


class TestLoyaltyRedeemRandom(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)
        self.rng = random.Random(42)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Random testing - 20 random valid redemptions compute exact discount and final fare
    def test_random_redeem_discount_and_final_fare_exact(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 10000)

        for i in range(20):
            pts = self.rng.randint(1, 300)
            fare_pence = self.rng.randint(pts, pts + 10000)
            fare = fare_pence / 100
            expected_discount = Decimal(pts) / Decimal(100)
            expected_final = float(
                (Decimal(str(fare)) - expected_discount).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )
            with self.subTest(iteration=i, points=pts, fare=fare):
                res = self.service.redeem_points(
                    "USR-0001", pts, fare_amount=fare, booking_reference=f"BK-{i:03d}"
                )
                self.assertTrue(res["success"])
                self.assertEqual(res["discount_amount"], float(expected_discount))
                self.assertEqual(res["final_fare"], expected_final)

    # Random testing - redeeming 10 random amounts then refunding in random order restores balance
    def test_random_redeem_and_refund_preserves_total_balance(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 5000)
        refs = []

        for i in range(10):
            pts = self.rng.randint(100, 400)
            ref = f"RB-{i:03d}"
            res = self.service.redeem_points("USR-0001", pts, booking_reference=ref)
            self.assertTrue(res["success"])
            refs.append((ref, pts))

        self.rng.shuffle(refs)
        for ref, pts in refs:
            with self.subTest(booking_reference=ref):
                refunded = self.service.refund_points("USR-0001", ref)
                self.assertTrue(refunded["success"])
                self.assertEqual(refunded["points_refunded"], pts)

        account = self.service.get_account("USR-0001")["account"]
        self.assertEqual(account["points"], 5000)
        self.assertEqual(account["tier"], "Gold")

    # Random testing - 20 random redemptions exceeding balance or fare all fail safely
    def test_random_redeem_exceeding_balance_or_fare_rejected(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 1000)

        for i in range(20):
            if i < 10:
                pts = self.rng.randint(1001, 5000)
                fare = None
            else:
                pts = self.rng.randint(100, 1000)
                fare = round(max(0.0, (pts / 100) - self.rng.uniform(0.01, 1.0)), 2)

            with self.subTest(iteration=i, points=pts, fare=fare):
                res = self.service.redeem_points("USR-0001", pts, fare_amount=fare)
                self.assertFalse(res["success"])

        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 1000)

    # Random testing - messy or None inputs never crash redeem_points or refund_points
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " -_"

        def rand_val():
            pick = self.rng.random()
            if pick < 0.25:
                return None
            if pick < 0.45:
                return self.rng.choice([-5, 0, True, 3.5, float("nan"), 100])
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 14)))

        for i in range(25):
            with self.subTest(iteration=i):
                results = [
                    self.service.redeem_points(rand_val(), rand_val(), rand_val(), rand_val()),
                    self.service.refund_points(rand_val(), rand_val()),
                ]
                for res in results:
                    self.assertIsInstance(res, dict)
                    self.assertIsInstance(res.get("success"), bool)
                    if not res["success"]:
                        self.assertIsInstance(res.get("error"), str)
                        self.assertTrue(res["error"])


if __name__ == "__main__":
    unittest.main()