# Story #45 (loyalty_earn) - black-box specification tests

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from models.loyalty import LoyaltyAccount
from services.loyalty_service import LoyaltyService


class TestLoyaltyEarnSpecification(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_accounts(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    # Equivalence partitioning - creates accounts with Bronze/0 and retrieves them trimmed
    def test_ep_create_and_get_account(self):
        first = self.service.create_account("  USR-0001  ")
        second = self.service.create_account("USR-0002")

        self.assertTrue(first["success"])
        self.assertEqual(first["account"]["account_id"], "LOY-0001")
        self.assertEqual(first["account"]["user_id"], "USR-0001")
        self.assertEqual(first["account"]["points"], 0)
        self.assertEqual(first["account"]["tier"], "Bronze")
        self.assertEqual(second["account"]["account_id"], "LOY-0002")

        saved = self._load_accounts()[0]
        self.assertEqual(saved["awarded_bookings"], [])
        self.assertEqual(saved["redeemed_bookings"], {})

        fetched = self.service.get_account("  USR-0001 ")
        self.assertTrue(fetched["success"])
        self.assertEqual(fetched["account"], first["account"])

    # Equivalence partitioning - rejects blank, missing, duplicate or unknown accounts
    def test_ep_create_and_get_reject_invalid_or_duplicate(self):
        for bad_id in ["", "   ", None]:
            with self.subTest(user_id=bad_id):
                create_res = self.service.create_account(bad_id)
                get_res = self.service.get_account(bad_id)
                self.assertFalse(create_res["success"])
                self.assertFalse(get_res["success"])
                self.assertIn("user id", create_res["error"].lower())
                self.assertIn("user id", get_res["error"].lower())

        self.assertTrue(self.service.create_account("USR-0001")["success"])
        dup = self.service.create_account("  USR-0001 ")
        self.assertFalse(dup["success"])
        self.assertIn("already exists", dup["error"].lower())

        missing = self.service.get_account("USR-9999")
        self.assertFalse(missing["success"])
        self.assertIn("not found", missing["error"].lower())

    # Equivalence partitioning - verifies all 12 fare/tier combinations and rejects invalid names
    def test_ep_calculate_points_all_fares_and_tiers(self):
        cases = [
            ("economy", "bronze", 100, "Economy", "Bronze"),
            ("  ECONOMY ", "SILVER", 120, "Economy", "Silver"),
            ("economy", "gold", 150, "Economy", "Gold"),
            ("  premium   economy ", "Bronze", 150, "Premium Economy", "Bronze"),
            ("Premium Economy", "silver", 180, "Premium Economy", "Silver"),
            ("PREMIUM ECONOMY", "GOLD", 225, "Premium Economy", "Gold"),
            ("business", "Bronze", 250, "Business", "Bronze"),
            ("Business", "Silver", 300, "Business", "Silver"),
            ("Business", "Gold", 375, "Business", "Gold"),
            ("first", "Bronze", 400, "First", "Bronze"),
            ("First", "Silver", 480, "First", "Silver"),
            ("FIRST", "Gold", 600, "First", "Gold"),
        ]
        for fare, tier, expected_pts, expected_fare, expected_tier in cases:
            with self.subTest(fare=fare, tier=tier):
                res = self.service.calculate_points(fare, tier)
                self.assertTrue(res["success"])
                self.assertEqual(res["points"], expected_pts)
                self.assertEqual(res["fare_class"], expected_fare)
                self.assertEqual(res["tier"], expected_tier)

        for bad_fare in ["vip", "", None]:
            with self.subTest(bad_fare=bad_fare):
                res = self.service.calculate_points(bad_fare, "Bronze")
                self.assertFalse(res["success"])
                self.assertIn("invalid fare class", res["error"].lower())

        for bad_tier in ["Platinum", "", None]:
            with self.subTest(bad_tier=bad_tier):
                res = self.service.calculate_points("Economy", bad_tier)
                self.assertFalse(res["success"])
                self.assertIn("invalid loyalty tier", res["error"].lower())

    # Boundary value - rejects invalid point values and checks 999/1000/4999/5000 tier boundaries
    def test_bva_add_points_validation_and_tier_thresholds(self):
        self.service.create_account("USR-0001")
        self.service.create_account("USR-0002")

        self.assertFalse(self.service.add_points("", 100)["success"])
        self.assertFalse(self.service.add_points("USR-9999", 100)["success"])

        for bad_points in [0, -1, True, 10.5, "100", None]:
            with self.subTest(points=bad_points):
                res = self.service.add_points("USR-0001", bad_points)
                self.assertFalse(res["success"])
                self.assertIn("positive whole number", res["error"].lower())

        r1 = self.service.add_points("USR-0001", 999)
        self.assertTrue(r1["success"])
        self.assertEqual(r1["account"]["tier"], "Bronze")
        self.assertFalse(r1["tier_upgraded"])

        r2 = self.service.add_points("USR-0001", 1)
        self.assertEqual(r2["account"]["points"], 1000)
        self.assertEqual(r2["previous_tier"], "Bronze")
        self.assertEqual(r2["account"]["tier"], "Silver")
        self.assertTrue(r2["tier_upgraded"])

        r3 = self.service.add_points("USR-0001", 3999)
        self.assertEqual(r3["account"]["points"], 4999)
        self.assertEqual(r3["account"]["tier"], "Silver")
        self.assertFalse(r3["tier_upgraded"])

        r4 = self.service.add_points("USR-0001", 1)
        self.assertEqual(r4["account"]["points"], 5000)
        self.assertEqual(r4["previous_tier"], "Silver")
        self.assertEqual(r4["account"]["tier"], "Gold")
        self.assertTrue(r4["tier_upgraded"])

        jump = self.service.add_points("USR-0002", 5000)
        self.assertEqual(jump["previous_tier"], "Bronze")
        self.assertEqual(jump["account"]["tier"], "Gold")
        self.assertTrue(jump["tier_upgraded"])

    # Equivalence partitioning - awards Confirmed/Completed points, gives 0 for Cancelled/Canceled
    def test_ep_award_flight_points_statuses_and_multipliers(self):
        self.service.create_account("USR-0001")

        econ = self.service.award_flight_points("USR-0001", "Economy", status="Confirmed")
        self.assertTrue(econ["success"])
        self.assertEqual(econ["points_earned"], 100)

        first = self.service.award_flight_points("USR-0001", "First", status="Completed")
        self.assertEqual(first["points_earned"], 400)

        self.service.add_points("USR-0001", 500)  # now 1000 -> Silver
        biz = self.service.award_flight_points("USR-0001", "Business", status="Completed")
        self.assertEqual(biz["points_earned"], 300)
        self.assertEqual(biz["account"]["points"], 1300)

        for status in ["Cancelled", "canceled"]:
            with self.subTest(status=status):
                res = self.service.award_flight_points("USR-0001", "Economy", status=status)
                self.assertTrue(res["success"])
                self.assertEqual(res["points_earned"], 0)
                self.assertFalse(res["tier_upgraded"])
                self.assertEqual(res["account"]["points"], 1300)
                self.assertIn("cancelled", res["message"].lower())

        self.assertFalse(self.service.award_flight_points("", "Economy")["success"])
        self.assertFalse(self.service.award_flight_points("USR-9999", "Economy")["success"])
        self.assertFalse(self.service.award_flight_points("USR-0001", "Economy", status="Pending")["success"])
        self.assertFalse(self.service.award_flight_points("USR-0001", "Charter")["success"])
        for bad_ref in ["", "   ", 123]:
            with self.subTest(booking_reference=bad_ref):
                self.assertFalse(
                    self.service.award_flight_points("USR-0001", "Economy", booking_reference=bad_ref)["success"]
                )

    # Equivalence partitioning - cancelled booking ref stays usable, awarded ref blocks duplicates
    def test_ep_award_flight_points_duplicate_reference_and_cancelled_ref_reusable(self):
        self.service.create_account("USR-0001")

        cancelled = self.service.award_flight_points(
            "USR-0001", "Economy", status="Cancelled", booking_reference="BK-100"
        )
        self.assertTrue(cancelled["success"])
        self.assertEqual(cancelled["points_earned"], 0)

        awarded = self.service.award_flight_points(
            "USR-0001", "Economy", status="Confirmed", booking_reference="  BK-100  "
        )
        self.assertTrue(awarded["success"])
        self.assertEqual(awarded["points_earned"], 100)

        dup = self.service.award_flight_points(
            "USR-0001", "Economy", status="Confirmed", booking_reference="BK-100"
        )
        self.assertFalse(dup["success"])
        self.assertIn("already been awarded", dup["error"].lower())

        # Omitting booking_reference lets separate awards pass
        self.assertTrue(self.service.award_flight_points("USR-0001", "Economy")["success"])
        self.assertTrue(self.service.award_flight_points("USR-0001", "Economy")["success"])

    # Boundary value - crossing 1000 during award upgrades tier for subsequent flights
    def test_ep_award_flight_points_tier_upgrade_boundary(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 900)

        upgrade = self.service.award_flight_points("USR-0001", "Economy", status="Confirmed")
        self.assertEqual(upgrade["points_earned"], 100)
        self.assertEqual(upgrade["previous_tier"], "Bronze")
        self.assertEqual(upgrade["account"]["tier"], "Silver")
        self.assertTrue(upgrade["tier_upgraded"])

        next_flight = self.service.award_flight_points("USR-0001", "Economy", status="Confirmed")
        self.assertEqual(next_flight["points_earned"], 120)
        self.assertEqual(next_flight["account"]["points"], 1120)

    # Equivalence partitioning - award_booking_points verifies flight match and delegates award
    def test_ep_award_booking_points_matching_and_mismatch(self):
        self.service.create_account("USR-0001")
        flight = SimpleNamespace(flight_id="FL-100", travel_class="Business")
        booking = SimpleNamespace(
            user_id="USR-0001",
            flight_id="FL-100",
            status="Confirmed",
            booking_reference="BK-200",
        )
        wrong_flight = SimpleNamespace(flight_id="FL-999", travel_class="Business")
        cancelled_booking = SimpleNamespace(
            user_id="USR-0001",
            flight_id="FL-100",
            status="Cancelled",
            booking_reference="BK-201",
        )

        mismatch = self.service.award_booking_points(booking, wrong_flight)
        self.assertFalse(mismatch["success"])
        self.assertIn("flight does not match", mismatch["error"].lower())

        ok = self.service.award_booking_points(booking, flight)
        self.assertTrue(ok["success"])
        self.assertEqual(ok["points_earned"], 250)

        dup = self.service.award_booking_points(booking, flight)
        self.assertFalse(dup["success"])
        self.assertIn("already been awarded", dup["error"].lower())

        cancelled = self.service.award_booking_points(cancelled_booking, flight)
        self.assertTrue(cancelled["success"])
        self.assertEqual(cancelled["points_earned"], 0)

    # Equivalence partitioning - broken JSON, non-list root or bad record fails safely
    def test_ep_invalid_json_store_rejected(self):
        cases = [
            ("{not valid json", "invalid json"),
            ("{}", "format is invalid"),
            (json.dumps([{"account_id": 1, "user_id": "USR-0001", "points": 0}]), "invalid account"),
        ]
        for contents, keyword in cases:
            with open(self.store_path, "w", encoding="utf-8") as file:
                file.write(contents)

            calls = [
                self.service.create_account("USR-0001"),
                self.service.get_account("USR-0001"),
                self.service.add_points("USR-0001", 100),
                self.service.award_flight_points("USR-0001", "Economy"),
            ]
            for res in calls:
                with self.subTest(contents=contents):
                    self.assertFalse(res["success"])
                    self.assertIn(keyword, res["error"].lower())

    # Boundary value - LoyaltyAccount model enforces non-negative int and tier thresholds
    def test_ep_loyalty_account_model_tier_and_add_points(self):
        acc = LoyaltyAccount("LOY-0001", "USR-0001")
        acc.add_points(0)
        self.assertEqual(acc.points, 0)
        self.assertEqual(acc.calculate_tier(), "Bronze")

        with self.assertRaises(ValueError):
            acc.add_points(-1)
        with self.assertRaises(ValueError):
            acc.add_points(True)

        for pts, expected in [(999, "Bronze"), (1000, "Silver"), (4999, "Silver"), (5000, "Gold")]:
            with self.subTest(points=pts):
                acc.points = pts
                self.assertEqual(acc.calculate_tier(), expected)


if __name__ == "__main__":
    unittest.main()