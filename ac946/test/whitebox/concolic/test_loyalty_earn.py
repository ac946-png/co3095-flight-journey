# Story #45 (loyalty_earn) - concolic tests (start with seeds, then flip one check at a time)

import os
import tempfile
import unittest
from types import SimpleNamespace

from services.loyalty_service import LoyaltyService


class TestLoyaltyEarnConcolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    # Concolic C0 - starting valid input for calculate_points
    def test_c0_calc_concrete_seed(self):
        res = self.service.calculate_points("Economy", "Silver")
        self.assertTrue(res["success"])
        self.assertEqual(res["points"], 120)

    # Concolic C1 - flips tier to unsupported value
    def test_c1_calc_flip_tier_check(self):
        res = self.service.calculate_points("Economy", "Platinum")
        self.assertFalse(res["success"])
        self.assertIn("invalid loyalty tier", res["error"].lower())

    # Concolic C2 - flips fare class to unsupported value
    def test_c2_calc_flip_fare_check(self):
        res = self.service.calculate_points("Charter", "Silver")
        self.assertFalse(res["success"])
        self.assertIn("invalid fare class", res["error"].lower())

    # Concolic C3 - starting valid input for create_account
    def test_c3_create_concrete_seed(self):
        res = self.service.create_account("USR-0001")
        self.assertTrue(res["success"])
        self.assertEqual(res["account"]["account_id"], "LOY-0001")

    # Concolic C4 - repeats user_id to flip duplicate account check
    def test_c4_create_flip_duplicate_check(self):
        self.service.create_account("USR-0001")
        res = self.service.create_account("USR-0001")
        self.assertFalse(res["success"])
        self.assertIn("already exists", res["error"].lower())

    # Concolic C5 - sets JSON store to {} to flip list check
    def test_c5_create_flip_store_format_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        res = self.service.create_account("USR-0001")
        self.assertFalse(res["success"])
        self.assertIn("format is invalid", res["error"].lower())

    # Concolic C6 - corrupts JSON text to trigger JSONDecodeError
    def test_c6_create_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        res = self.service.create_account("USR-0001")
        self.assertFalse(res["success"])
        self.assertIn("invalid json", res["error"].lower())

    # Concolic C7 - blanks user_id to flip required check
    def test_c7_create_flip_user_id_check(self):
        res = self.service.create_account("")
        self.assertFalse(res["success"])
        self.assertIn("user id", res["error"].lower())

    # Concolic C8 - starting valid input for get_account
    def test_c8_get_concrete_seed(self):
        self.service.create_account("USR-0001")
        res = self.service.get_account("USR-0001")
        self.assertTrue(res["success"])

    # Concolic C9 - changes user_id to flip not-found check
    def test_c9_get_flip_not_found_check(self):
        res = self.service.get_account("USR-9999")
        self.assertFalse(res["success"])
        self.assertIn("not found", res["error"].lower())

    # Concolic C10 - blanks user_id to flip required check
    def test_c10_get_flip_user_id_check(self):
        res = self.service.get_account("")
        self.assertFalse(res["success"])
        self.assertIn("user id", res["error"].lower())

    # Concolic C11 - starting valid input for add_points (stays Bronze)
    def test_c11_add_concrete_seed(self):
        self.service.create_account("USR-0001")
        res = self.service.add_points("USR-0001", 500)
        self.assertTrue(res["success"])
        self.assertFalse(res["tier_upgraded"])

    # Concolic C12 - raises points to 1000 to flip tier upgrade
    def test_c12_add_flip_tier_upgrade(self):
        self.service.create_account("USR-0001")
        res = self.service.add_points("USR-0001", 1000)
        self.assertTrue(res["success"])
        self.assertTrue(res["tier_upgraded"])

    # Concolic C13 - changes user_id to flip not-found check
    def test_c13_add_flip_not_found_check(self):
        res = self.service.add_points("USR-9999", 500)
        self.assertFalse(res["success"])
        self.assertIn("not found", res["error"].lower())

    # Concolic C14 - drops points to 0 to flip positive whole number check
    def test_c14_add_flip_points_check(self):
        res = self.service.add_points("USR-0001", 0)
        self.assertFalse(res["success"])
        self.assertIn("positive whole number", res["error"].lower())

    # Concolic C15 - blanks user_id to flip required check
    def test_c15_add_flip_user_id_check(self):
        res = self.service.add_points("", 500)
        self.assertFalse(res["success"])
        self.assertIn("user id", res["error"].lower())

    # Concolic C16 - starting valid input for award_flight_points
    def test_c16_award_concrete_seed(self):
        self.service.create_account("USR-0001")
        res = self.service.award_flight_points("USR-0001", "Economy", "Confirmed", "BK-100")
        self.assertTrue(res["success"])
        self.assertEqual(res["points_earned"], 100)

    # Concolic C17 - reuses BK-100 to flip duplicate booking reference check
    def test_c17_award_flip_duplicate_ref_check(self):
        self.service.create_account("USR-0001")
        self.service.award_flight_points("USR-0001", "Economy", "Confirmed", "BK-100")
        res = self.service.award_flight_points("USR-0001", "Economy", "Confirmed", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("already been awarded", res["error"].lower())

    # Concolic C18 - switches status to Cancelled to flip zero-points branch
    def test_c18_award_flip_cancelled_check(self):
        self.service.create_account("USR-0001")
        res = self.service.award_flight_points("USR-0001", "Economy", "Cancelled", "BK-100")
        self.assertTrue(res["success"])
        self.assertEqual(res["points_earned"], 0)

    # Concolic C19 - changes user_id to flip not-found check
    def test_c19_award_flip_not_found_check(self):
        res = self.service.award_flight_points("USR-9999", "Economy", "Confirmed", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("not found", res["error"].lower())

    # Concolic C20 - blanks booking_reference to flip non-empty check
    def test_c20_award_flip_booking_ref_check(self):
        res = self.service.award_flight_points("USR-0001", "Economy", "Confirmed", "")
        self.assertFalse(res["success"])
        self.assertIn("cannot be empty", res["error"].lower())

    # Concolic C21 - switches fare class to invalid value
    def test_c21_award_flip_fare_check(self):
        res = self.service.award_flight_points("USR-0001", "Charter", "Confirmed", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("invalid fare class", res["error"].lower())

    # Concolic C22 - switches status to Pending to flip status check
    def test_c22_award_flip_status_check(self):
        res = self.service.award_flight_points("USR-0001", "Economy", "Pending", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("confirmed, completed, or cancelled", res["error"].lower())

    # Concolic C23 - blanks user_id to flip required check
    def test_c23_award_flip_user_id_check(self):
        res = self.service.award_flight_points("", "Economy", "Confirmed", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("user id", res["error"].lower())

    # Concolic C24 - starting valid input for award_booking_points
    def test_c24_award_booking_concrete_seed(self):
        self.service.create_account("USR-0001")
        booking = SimpleNamespace(
            user_id="USR-0001", flight_id="FL-100", status="Confirmed", booking_reference="BK-100"
        )
        flight = SimpleNamespace(flight_id="FL-100", travel_class="Economy")
        res = self.service.award_booking_points(booking, flight)
        self.assertTrue(res["success"])

    # Concolic C25 - changes flight_id to flip flight match check
    def test_c25_award_booking_flip_flight_match_check(self):
        booking = SimpleNamespace(
            user_id="USR-0001", flight_id="FL-100", status="Confirmed", booking_reference="BK-100"
        )
        flight = SimpleNamespace(flight_id="FL-999", travel_class="Economy")
        res = self.service.award_booking_points(booking, flight)
        self.assertFalse(res["success"])
        self.assertIn("flight does not match", res["error"].lower())


if __name__ == "__main__":
    unittest.main()