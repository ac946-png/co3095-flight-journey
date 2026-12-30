# Story #46 (loyalty_redeem) - symbolic execution path tests

import os
import tempfile
import unittest
from types import SimpleNamespace

from services.loyalty_service import LoyaltyService


class TestLoyaltyRedeemSymbolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_with_points(self, points=1000):
        self.service.create_account("USR-0001")
        if points > 0:
            self.service.add_points("USR-0001", points)

    # Symbolic (Path 1) - redeem_points with blank user_id
    def test_path_p1_redeem_blank_user_id(self):
        res = self.service.redeem_points("", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "User ID is required.")

    # Symbolic (Path 2) - redeem_points with non-positive points
    def test_path_p2_redeem_invalid_points(self):
        res = self.service.redeem_points("USR-0001", 0)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Points must be a positive whole number.")

    # Symbolic (Path 3) - redeem_points with negative fare_amount
    def test_path_p3_redeem_invalid_fare(self):
        res = self.service.redeem_points("USR-0001", 100, fare_amount=-5)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Fare amount must be a valid non-negative number.")

    # Symbolic (Path 4) - redeem_points with blank booking_reference
    def test_path_p4_redeem_blank_booking_ref(self):
        res = self.service.redeem_points("USR-0001", 100, booking_reference="")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Booking reference cannot be empty.")

    # Symbolic (Path 5) - redeem_points with corrupt JSON
    def test_path_p5_redeem_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        res = self.service.redeem_points("USR-0001", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty store contains invalid JSON.")

    # Symbolic (Path 6) - redeem_points with non-list JSON store
    def test_path_p6_redeem_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        res = self.service.redeem_points("USR-0001", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty store format is invalid.")

    # Symbolic (Path 7) - redeem_points when account does not exist
    def test_path_p7_redeem_not_found(self):
        res = self.service.redeem_points("USR-9999", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty account not found.")

    # Symbolic (Path 8) - redeem_points blocks duplicate active booking reference
    def test_path_p8_redeem_duplicate_booking_ref(self):
        self._create_with_points(1000)
        self.service.redeem_points("USR-0001", 100, booking_reference="BK-100")
        res = self.service.redeem_points("USR-0001", 100, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty points have already been redeemed for this booking.")

    # Symbolic (Path 9) - redeem_points blocks balance below minimum 500
    def test_path_p9_redeem_below_minimum_balance(self):
        self._create_with_points(499)
        res = self.service.redeem_points("USR-0001", 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Minimum balance of 500 points is required to redeem.")

    # Symbolic (Path 10) - redeem_points blocks points exceeding balance
    def test_path_p10_redeem_insufficient_balance(self):
        self._create_with_points(1000)
        res = self.service.redeem_points("USR-0001", 1001)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Insufficient loyalty points balance.")

    # Symbolic (Path 11) - redeem_points blocks discount exceeding fare
    def test_path_p11_redeem_discount_exceeds_fare(self):
        self._create_with_points(1000)
        res = self.service.redeem_points("USR-0001", 500, fare_amount=4.99)
        self.assertFalse(res["success"])
        self.assertIn("cannot exceed", res["error"].lower())

    # Symbolic (Path 12) - redeem_points succeeds without fare or booking reference
    def test_path_p12_redeem_success_plain(self):
        self._create_with_points(1000)
        res = self.service.redeem_points("USR-0001", 500)
        self.assertTrue(res["success"])
        self.assertIsNone(res["final_fare"])

    # Symbolic (Path 13) - redeem_points succeeds with fare and ref, including reuse after refund
    def test_path_p13_redeem_success_with_fare_and_ref_reuse(self):
        self._create_with_points(1000)
        first = self.service.redeem_points("USR-0001", 200, fare_amount=10.0, booking_reference="BK-100")
        self.assertTrue(first["success"])
        self.assertEqual(first["final_fare"], 8.0)

        self.service.refund_points("USR-0001", "BK-100")
        second = self.service.redeem_points("USR-0001", 200, fare_amount=10.0, booking_reference="BK-100")
        self.assertTrue(second["success"])

    # Symbolic (Path 14) - redeem_booking_points blocks cancelled booking
    def test_path_p14_redeem_booking_cancelled(self):
        booking = SimpleNamespace(
            user_id="USR-0001", status="Cancelled", total_price=20.0, booking_reference="BK-100"
        )
        res = self.service.redeem_booking_points(booking, 100)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Cannot redeem points on a cancelled booking.")

    # Symbolic (Path 15) - redeem_booking_points succeeds on active booking
    def test_path_p15_redeem_booking_success(self):
        self._create_with_points(1000)
        booking = SimpleNamespace(
            user_id="USR-0001", status="Confirmed", total_price=20.0, booking_reference="BK-100"
        )
        res = self.service.redeem_booking_points(booking, 500)
        self.assertTrue(res["success"])
        self.assertEqual(res["final_fare"], 15.0)

    # Symbolic (Path 16) - refund_points with blank user_id
    def test_path_p16_refund_blank_user_id(self):
        res = self.service.refund_points("", "BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "User ID is required.")

    # Symbolic (Path 17) - refund_points with blank booking_reference
    def test_path_p17_refund_blank_booking_ref(self):
        res = self.service.refund_points("USR-0001", "")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Booking reference is required.")

    # Symbolic (Path 18) - refund_points with corrupt JSON
    def test_path_p18_refund_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        res = self.service.refund_points("USR-0001", "BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty store contains invalid JSON.")

    # Symbolic (Path 19) - refund_points with non-list JSON store
    def test_path_p19_refund_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        res = self.service.refund_points("USR-0001", "BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty store format is invalid.")

    # Symbolic (Path 20) - refund_points when account does not exist
    def test_path_p20_refund_not_found(self):
        res = self.service.refund_points("USR-9999", "BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Loyalty account not found.")

    # Symbolic (Path 21) - refund_points when no redemption exists for booking
    def test_path_p21_refund_no_entry(self):
        self._create_with_points(1000)
        res = self.service.refund_points("USR-0001", "BK-999")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "No redeemed points found for this booking.")

    # Symbolic (Path 22) - refund_points when already refunded
    def test_path_p22_refund_already_refunded(self):
        self._create_with_points(1000)
        self.service.redeem_points("USR-0001", 200, booking_reference="BK-100")
        self.service.refund_points("USR-0001", "BK-100")
        res = self.service.refund_points("USR-0001", "BK-100")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Points for this booking have already been refunded.")

    # Symbolic (Path 23) - refund_points succeeds
    def test_path_p23_refund_success(self):
        self._create_with_points(1000)
        self.service.redeem_points("USR-0001", 500, booking_reference="BK-100")
        res = self.service.refund_points("USR-0001", "BK-100")
        self.assertTrue(res["success"])
        self.assertEqual(res["points_refunded"], 500)

    # Symbolic (Path 24) - refund_booking_points rejects non-cancelled booking
    def test_path_p24_refund_booking_not_cancelled(self):
        booking = SimpleNamespace(user_id="USR-0001", status="Confirmed", booking_reference="BK-100")
        res = self.service.refund_booking_points(booking)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Points can only be refunded for cancelled bookings.")

    # Symbolic (Path 25) - refund_booking_points succeeds on cancelled booking
    def test_path_p25_refund_booking_success(self):
        self._create_with_points(1000)
        self.service.redeem_points("USR-0001", 500, booking_reference="BK-100")
        booking = SimpleNamespace(user_id="USR-0001", status="Cancelled", booking_reference="BK-100")
        res = self.service.refund_booking_points(booking)
        self.assertTrue(res["success"])
        self.assertEqual(res["points_refunded"], 500)


if __name__ == "__main__":
    unittest.main()