# Story #45 (loyalty_earn) - symbolic execution path tests

import os
import tempfile
import unittest
from types import SimpleNamespace

from services.loyalty_service import LoyaltyService


class TestLoyaltyEarnSymbolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Symbolic (Path 1) - calculate_points with invalid fare class
    def test_path_p1_calc_invalid_fare(self):
        res = self.service.calculate_points("Charter", "Bronze")
        self.assertFalse(res["success"])
        self.assertIn("invalid fare class", res["error"].lower())

    # Symbolic (Path 2) - calculate_points with invalid loyalty tier
    def test_path_p2_calc_invalid_tier(self):
        res = self.service.calculate_points("Economy", "Platinum")
        self.assertFalse(res["success"])
        self.assertIn("invalid loyalty tier", res["error"].lower())

    # Symbolic (Path 3) - calculate_points succeeds
    def test_path_p3_calc_success(self):
        res = self.service.calculate_points("Economy", "Silver")
        self.assertTrue(res["success"])
        self.assertEqual(res["points"], 120)

    # Symbolic (Path 4) - create_account with blank user_id
    def test_path_p4_create_blank_user_id(self):
        res = self.service.create_account("")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "User ID is required.")

    # Symbolic (Path 5) - create_account with corrupt JSON
    def test_path_p5_create_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        res = self.service.create_account("USR-0001")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty store contains invalid JSON.")

    # Symbolic (Path 6) - create_account with non-list JSON store
    def test_path_p6_create_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        res = self.service.create_account("USR-0001")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty store format is invalid.")

    # Symbolic (Path 7) - create_account for user who already has an account
    def test_path_p7_create_duplicate_user(self):
        self.service.create_account("USR-0001")
        res = self.service.create_account("USR-0001")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "A loyalty account already exists for this user.")

    # Symbolic (Path 8) - create_account succeeds
    def test_path_p8_create_success(self):
        res = self.service.create_account("USR-0001")
        self.assertTrue(res["success"])
        self.assertEqual(res["account"]["account_id"], "LOY-0001")

    # Symbolic (Path 9) - get_account with blank user_id
    def test_path_p9_get_blank_user_id(self):
        res = self.service.get_account("")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "User ID is required.")

    # Symbolic (Path 10) - get_account when user has no account
    def test_path_p10_get_not_found(self):
        res = self.service.get_account("USR-9999")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty account not found.")

    # Symbolic (Path 11) - get_account succeeds
    def test_path_p11_get_success(self):
        self.service.create_account("USR-0001")
        res = self.service.get_account("USR-0001")
        self.assertTrue(res["success"])
        self.assertEqual(res["account"]["user_id"], "USR-0001")

    # Symbolic (Path 12) - add_points with blank user_id
    def test_path_p12_add_blank_user_id(self):
        res = self.service.add_points("", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "User ID is required.")

    # Symbolic (Path 13) - add_points with non-positive points
    def test_path_p13_add_non_positive_points(self):
        res = self.service.add_points("USR-0001", 0)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Points must be a positive whole number.")

    # Symbolic (Path 14) - add_points when account does not exist
    def test_path_p14_add_not_found(self):
        res = self.service.add_points("USR-9999", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty account not found.")

    # Symbolic (Path 15) - add_points succeeds without tier upgrade
    def test_path_p15_add_success_no_upgrade(self):
        self.service.create_account("USR-0001")
        res = self.service.add_points("USR-0001", 500)
        self.assertTrue(res["success"])
        self.assertFalse(res["tier_upgraded"])

    # Symbolic (Path 16) - add_points succeeds with tier upgrade to Silver
    def test_path_p16_add_success_with_upgrade(self):
        self.service.create_account("USR-0001")
        res = self.service.add_points("USR-0001", 1000)
        self.assertTrue(res["success"])
        self.assertTrue(res["tier_upgraded"])
        self.assertEqual(res["account"]["tier"], "Silver")

    # Symbolic (Path 17) - award_flight_points with blank user_id
    def test_path_p17_award_blank_user_id(self):
        res = self.service.award_flight_points("", "Economy")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "User ID is required.")

    # Symbolic (Path 18) - award_flight_points with invalid status
    def test_path_p18_award_invalid_status(self):
        res = self.service.award_flight_points("USR-0001", "Economy", status="Pending")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Flight status must be Confirmed, Completed, or Cancelled.")

    # Symbolic (Path 19) - award_flight_points with invalid fare class
    def test_path_p19_award_invalid_fare(self):
        res = self.service.award_flight_points("USR-0001", "Charter")
        self.assertFalse(res["success"])
        self.assertIn("invalid fare class", res["error"].lower())

    # Symbolic (Path 20) - award_flight_points with blank booking_reference
    def test_path_p20_award_blank_booking_ref(self):
        res = self.service.award_flight_points("USR-0001", "Economy", booking_reference="")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Booking reference cannot be empty.")

    # Symbolic (Path 21) - award_flight_points when account does not exist
    def test_path_p21_award_not_found(self):
        res = self.service.award_flight_points("USR-9999", "Economy")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty account not found.")

    # Symbolic (Path 22) - award_flight_points for cancelled flight earns 0
    def test_path_p22_award_cancelled_flight(self):
        self.service.create_account("USR-0001")
        res = self.service.award_flight_points("USR-0001", "Economy", status="Cancelled")
        self.assertTrue(res["success"])
        self.assertEqual(res["points_earned"], 0)

    # Symbolic (Path 23) - award_flight_points rejects duplicate booking reference
    def test_path_p23_award_duplicate_booking_ref(self):
        self.service.create_account("USR-0001")
        self.service.award_flight_points("USR-0001", "Economy", booking_reference="BK-100")
        res = self.service.award_flight_points("USR-0001", "Economy", booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty points have already been awarded for this booking.")

    # Symbolic (Path 24) - award_flight_points succeeds on Confirmed flight
    def test_path_p24_award_success(self):
        self.service.create_account("USR-0001")
        res = self.service.award_flight_points("USR-0001", "Economy", status="Confirmed", booking_reference="BK-100")
        self.assertTrue(res["success"])
        self.assertEqual(res["points_earned"], 100)

    # Symbolic (Path 25) - award_booking_points with mismatched flight_id
    def test_path_p25_award_booking_flight_mismatch(self):
        booking = SimpleNamespace(
            user_id="USR-0001", flight_id="FL-100", status="Confirmed", booking_reference="BK-100"
        )
        flight = SimpleNamespace(flight_id="FL-200", travel_class="Economy")
        res = self.service.award_booking_points(booking, flight)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Flight does not match the booking.")

    # Symbolic (Path 26) - award_booking_points with matching flight_id
    def test_path_p26_award_booking_success(self):
        self.service.create_account("USR-0001")
        booking = SimpleNamespace(
            user_id="USR-0001", flight_id="FL-100", status="Confirmed", booking_reference="BK-100"
        )
        flight = SimpleNamespace(flight_id="FL-100", travel_class="Economy")
        res = self.service.award_booking_points(booking, flight)
        self.assertTrue(res["success"])
        self.assertEqual(res["points_earned"], 100)


if __name__ == "__main__":
    unittest.main()