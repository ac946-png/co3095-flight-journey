# Story #46 (loyalty_redeem) - black-box specification tests

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from models.loyalty import LoyaltyAccount
from services.loyalty_service import LoyaltyService


class TestLoyaltyRedeemSpecification(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_with_points(self, user_id, points):
        self.service.create_account(user_id)
        if points > 0:
            self.service.add_points(user_id, points)

    def _load_accounts(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    # Boundary value - blocks redeeming at 499 points and allows redeeming at exactly 500
    def test_bva_min_redeem_balance_boundary(self):
        self._create_with_points("USR-0001", 499)
        blocked = self.service.redeem_points("USR-0001", 100)
        self.assertFalse(blocked["success"])
        self.assertIn("minimum balance of 500", blocked["error"].lower())

        self.service.add_points("USR-0001", 1)  # now 500
        full = self.service.redeem_points("USR-0001", 500)
        self.assertTrue(full["success"])
        self.assertEqual(full["discount_amount"], 5.0)
        self.assertEqual(full["account"]["points"], 0)

        self._create_with_points("USR-0002", 500)
        partial = self.service.redeem_points("USR-0002", 1)
        self.assertTrue(partial["success"])
        self.assertEqual(partial["discount_amount"], 0.01)
        self.assertEqual(partial["account"]["points"], 499)
        self.assertFalse(self.service.redeem_points("USR-0002", 1)["success"])

    # Equivalence partitioning - redeems with and without fare_amount and booking_reference
    def test_ep_redeem_points_with_and_without_fare_and_ref(self):
        self._create_with_points("USR-0001", 2000)

        plain = self.service.redeem_points("USR-0001", 250)
        self.assertTrue(plain["success"])
        self.assertEqual(plain["discount_amount"], 2.5)
        self.assertIsNone(plain["final_fare"])
        self.assertEqual(plain["account"]["points"], 1750)

        with_fare = self.service.redeem_points(
            "  USR-0001  ", 500, fare_amount=19.99, booking_reference="  BK-100  "
        )
        self.assertTrue(with_fare["success"])
        self.assertEqual(with_fare["discount_amount"], 5.0)
        self.assertEqual(with_fare["final_fare"], 14.99)
        self.assertEqual(with_fare["account"]["points"], 1250)

        saved_ref = self._load_accounts()[0]["redeemed_bookings"]["BK-100"]
        self.assertEqual(saved_ref["points"], 500)
        self.assertEqual(saved_ref["discount_amount"], 5.0)
        self.assertFalse(saved_ref["refunded"])

        exact_fare = self.service.redeem_points("USR-0001", 125, fare_amount=1.25)
        self.assertTrue(exact_fare["success"])
        self.assertEqual(exact_fare["final_fare"], 0.0)
        self.assertEqual(exact_fare["account"]["points"], 1125)

    # Boundary value - blocks over-balance redemption and downgrades tiers at 4999 and 999
    def test_bva_redeem_tier_downgrade_and_insufficient_balance(self):
        self._create_with_points("USR-0001", 5000)

        too_much = self.service.redeem_points("USR-0001", 5001)
        self.assertFalse(too_much["success"])
        self.assertIn("insufficient", too_much["error"].lower())

        drop_silver = self.service.redeem_points("USR-0001", 1)
        self.assertTrue(drop_silver["success"])
        self.assertEqual(drop_silver["previous_tier"], "Gold")
        self.assertEqual(drop_silver["account"]["points"], 4999)
        self.assertEqual(drop_silver["account"]["tier"], "Silver")

        drop_bronze = self.service.redeem_points("USR-0001", 4000)
        self.assertTrue(drop_bronze["success"])
        self.assertEqual(drop_bronze["previous_tier"], "Silver")
        self.assertEqual(drop_bronze["account"]["points"], 999)
        self.assertEqual(drop_bronze["account"]["tier"], "Bronze")

    # Boundary value - blocks discount above fare and allows discount equal to fare
    def test_bva_redeem_discount_cannot_exceed_fare(self):
        self._create_with_points("USR-0001", 1000)

        over_fare = self.service.redeem_points("USR-0001", 500, fare_amount=4.99)
        self.assertFalse(over_fare["success"])
        self.assertIn("cannot exceed", over_fare["error"].lower())
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 1000)

        zero_fare = self.service.redeem_points("USR-0001", 500, fare_amount=0)
        self.assertFalse(zero_fare["success"])
        self.assertIn("cannot exceed", zero_fare["error"].lower())

        equal_fare = self.service.redeem_points("USR-0001", 500, fare_amount=5.00)
        self.assertTrue(equal_fare["success"])
        self.assertEqual(equal_fare["final_fare"], 0.0)

    # Equivalence partitioning - rejects invalid inputs and duplicate active refs, allows reuse after refund
    def test_ep_redeem_rejects_invalid_inputs_and_duplicate_ref(self):
        self._create_with_points("USR-0001", 2000)

        for bad_id in ["", "   ", None]:
            self.assertFalse(self.service.redeem_points(bad_id, 100)["success"])
        self.assertFalse(self.service.redeem_points("USR-9999", 100)["success"])

        for bad_pts in [0, -50, True, 10.5, "100"]:
            with self.subTest(bad_pts=bad_pts):
                self.assertFalse(self.service.redeem_points("USR-0001", bad_pts)["success"])

        for bad_fare in [-1, True, float("inf"), float("nan"), "10"]:
            with self.subTest(bad_fare=bad_fare):
                self.assertFalse(
                    self.service.redeem_points("USR-0001", 100, fare_amount=bad_fare)["success"]
                )

        for bad_ref in ["", "   ", 123]:
            with self.subTest(bad_ref=bad_ref):
                self.assertFalse(
                    self.service.redeem_points("USR-0001", 100, booking_reference=bad_ref)["success"]
                )

        self.assertTrue(
            self.service.redeem_points("USR-0001", 100, booking_reference="BK-200")["success"]
        )
        dup = self.service.redeem_points("USR-0001", 100, booking_reference="BK-200")
        self.assertFalse(dup["success"])
        self.assertIn("already been redeemed", dup["error"].lower())

        self.assertTrue(self.service.refund_points("USR-0001", "BK-200")["success"])
        re_redeem = self.service.redeem_points("USR-0001", 200, booking_reference="BK-200")
        self.assertTrue(re_redeem["success"])
        self.assertEqual(re_redeem["account"]["points"], 1800)

    # Equivalence partitioning - redeem_booking_points allows active bookings and blocks cancelled ones
    def test_ep_redeem_booking_points_active_and_cancelled(self):
        self._create_with_points("USR-0001", 1000)
        booking = SimpleNamespace(
            user_id="USR-0001",
            status="Confirmed",
            total_price=25.0,
            booking_reference="BK-300",
        )

        ok = self.service.redeem_booking_points(booking, 500)
        self.assertTrue(ok["success"])
        self.assertEqual(ok["discount_amount"], 5.0)
        self.assertEqual(ok["final_fare"], 20.0)
        self.assertEqual(ok["account"]["points"], 500)

        dup = self.service.redeem_booking_points(booking, 100)
        self.assertFalse(dup["success"])
        self.assertIn("already been redeemed", dup["error"].lower())

        for status in ["Cancelled", "canceled"]:
            cancelled = SimpleNamespace(
                user_id="USR-0001",
                status=status,
                total_price=25.0,
                booking_reference="BK-301",
            )
            with self.subTest(status=status):
                res = self.service.redeem_booking_points(cancelled, 100)
                self.assertFalse(res["success"])
                self.assertIn("cancelled booking", res["error"].lower())

    # Equivalence partitioning - refund restores points, upgrades tier and prevents double refund
    def test_ep_refund_points_restores_balance_and_upgrades_tier(self):
        self._create_with_points("USR-0001", 1000)
        self.assertTrue(
            self.service.redeem_points("USR-0001", 500, booking_reference="BK-400")["success"]
        )
        self.assertEqual(self.service.get_account("USR-0001")["account"]["tier"], "Bronze")

        refunded = self.service.refund_points("USR-0001", "  BK-400  ")
        self.assertTrue(refunded["success"])
        self.assertEqual(refunded["booking_reference"], "BK-400")
        self.assertEqual(refunded["points_refunded"], 500)
        self.assertEqual(refunded["previous_tier"], "Bronze")
        self.assertTrue(refunded["tier_upgraded"])
        self.assertEqual(refunded["account"]["points"], 1000)
        self.assertEqual(refunded["account"]["tier"], "Silver")
        self.assertTrue(self._load_accounts()[0]["redeemed_bookings"]["BK-400"]["refunded"])

        double_refund = self.service.refund_points("USR-0001", "BK-400")
        self.assertFalse(double_refund["success"])
        self.assertIn("already been refunded", double_refund["error"].lower())

    # Equivalence partitioning - refund rejects blank inputs, unknown user and unredeemed reference
    def test_ep_refund_points_rejects_invalid_or_missing(self):
        self._create_with_points("USR-0001", 1000)

        for bad_id in ["", "   ", None]:
            self.assertFalse(self.service.refund_points(bad_id, "BK-400")["success"])
        for bad_ref in ["", "   ", None]:
            self.assertFalse(self.service.refund_points("USR-0001", bad_ref)["success"])

        self.assertFalse(self.service.refund_points("USR-9999", "BK-400")["success"])
        no_entry = self.service.refund_points("USR-0001", "BK-NONE")
        self.assertFalse(no_entry["success"])
        self.assertIn("no redeemed points", no_entry["error"].lower())

    # Equivalence partitioning - refund_booking_points only allows cancelled/canceled bookings
    def test_ep_refund_booking_points_cancelled_only(self):
        self._create_with_points("USR-0001", 1000)
        self.service.redeem_points("USR-0001", 500, booking_reference="BK-500")

        for status in ["Confirmed", "Completed"]:
            active = SimpleNamespace(user_id="USR-0001", status=status, booking_reference="BK-500")
            with self.subTest(status=status):
                res = self.service.refund_booking_points(active)
                self.assertFalse(res["success"])
                self.assertIn("only be refunded for cancelled", res["error"].lower())

        cancelled = SimpleNamespace(user_id="USR-0001", status="Canceled", booking_reference="BK-500")
        ok = self.service.refund_booking_points(cancelled)
        self.assertTrue(ok["success"])
        self.assertEqual(ok["points_refunded"], 500)
        self.assertEqual(ok["account"]["points"], 1000)

    # Equivalence partitioning - broken JSON fails safely and LoyaltyAccount.redeem_points enforces rules
    def test_ep_invalid_json_store_rejected_and_model_redeem(self):
        for contents, keyword in [("{not valid json", "invalid json"), ("{}", "format is invalid")]:
            with open(self.store_path, "w", encoding="utf-8") as file:
                file.write(contents)

            for res in [
                self.service.redeem_points("USR-0001", 100),
                self.service.refund_points("USR-0001", "BK-100"),
            ]:
                with self.subTest(contents=contents):
                    self.assertFalse(res["success"])
                    self.assertIn(keyword, res["error"].lower())

        acc = LoyaltyAccount("LOY-0001", "USR-0001", points=1000, tier="Silver")
        for bad in [0, -5, True, 10.5, 1001]:
            self.assertFalse(acc.redeem_points(bad))
        self.assertTrue(acc.redeem_points(501))
        self.assertEqual(acc.points, 499)
        self.assertEqual(acc.tier, "Bronze")
        self.assertFalse(acc.redeem_points(1))


if __name__ == "__main__":
    unittest.main()