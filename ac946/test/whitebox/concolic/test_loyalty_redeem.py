# Story #46 (loyalty_redeem) - concolic tests (start with seeds, then flip one check at a time)

import os
import tempfile
import unittest
from types import SimpleNamespace

from services.loyalty_service import LoyaltyService


class TestLoyaltyRedeemConcolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _seed_account(self, points=1000):
        self.service.create_account("USR-0001")
        if points > 0:
            self.service.add_points("USR-0001", points)

    # Concolic C0 - starting valid input for redeem_points
    def test_c0_redeem_concrete_seed(self):
        self._seed_account(1000)
        res = self.service.redeem_points("USR-0001", 500, fare_amount=20.0, booking_reference="BK-100")
        self.assertTrue(res["success"])
        self.assertEqual(res["final_fare"], 15.0)

    # Concolic C1 - lowers fare_amount below discount to flip discount > fare check
    def test_c1_redeem_flip_discount_exceeds_fare(self):
        self._seed_account(1000)
        res = self.service.redeem_points("USR-0001", 500, fare_amount=4.99, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("cannot exceed", res["error"].lower())

    # Concolic C2 - raises points to 1001 to flip insufficient balance check
    def test_c2_redeem_flip_insufficient_balance(self):
        self._seed_account(1000)
        res = self.service.redeem_points("USR-0001", 1001, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("insufficient", res["error"].lower())

    # Concolic C3 - drops account balance to 499 to flip minimum balance check
    def test_c3_redeem_flip_min_balance_check(self):
        self._seed_account(499)
        res = self.service.redeem_points("USR-0001", 100, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("minimum balance of 500", res["error"].lower())

    # Concolic C4 - repeats booking reference to flip duplicate redemption check
    def test_c4_redeem_flip_already_redeemed_check(self):
        self._seed_account(1000)
        self.service.redeem_points("USR-0001", 100, fare_amount=20.0, booking_reference="BK-100")
        res = self.service.redeem_points("USR-0001", 100, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("already been redeemed", res["error"].lower())

    # Concolic C5 - changes user_id to flip account not-found check
    def test_c5_redeem_flip_not_found_check(self):
        res = self.service.redeem_points("USR-9999", 500, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("not found", res["error"].lower())

    # Concolic C6 - sets JSON store to {} to flip list check
    def test_c6_redeem_flip_store_format_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{}")
        res = self.service.redeem_points("USR-0001", 500, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("format is invalid", res["error"].lower())

    # Concolic C7 - corrupts JSON text to trigger JSONDecodeError
    def test_c7_redeem_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        res = self.service.redeem_points("USR-0001", 500, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("invalid json", res["error"].lower())

    # Concolic C8 - blanks booking_reference to flip non-empty check
    def test_c8_redeem_flip_booking_ref_check(self):
        res = self.service.redeem_points("USR-0001", 500, fare_amount=20.0, booking_reference="")
        self.assertFalse(res["success"])
        self.assertIn("cannot be empty", res["error"].lower())

    # Concolic C9 - sets fare_amount negative to flip fare validation check
    def test_c9_redeem_flip_fare_amount_check(self):
        res = self.service.redeem_points("USR-0001", 500, fare_amount=-1, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("non-negative", res["error"].lower())

    # Concolic C10 - sets points to 0 to flip positive integer check
    def test_c10_redeem_flip_points_check(self):
        res = self.service.redeem_points("USR-0001", 0, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("positive whole number", res["error"].lower())

    # Concolic C11 - blanks user_id to flip required check
    def test_c11_redeem_flip_user_id_check(self):
        res = self.service.redeem_points("", 500, fare_amount=20.0, booking_reference="BK-100")
        self.assertFalse(res["success"])
        self.assertIn("user id", res["error"].lower())

    # Concolic C12 - starting valid input for redeem_booking_points
    def test_c12_redeem_booking_concrete_seed(self):
        self._seed_account(1000)
        booking = SimpleNamespace(
            user_id="USR-0001", status="Confirmed", total_price=20.0, booking_reference="BK-100"
        )
        res = self.service.redeem_booking_points(booking, 500)
        self.assertTrue(res["success"])

    # Concolic C13 - flips status to Cancelled
    def test_c13_redeem_booking_flip_cancelled_check(self):
        booking = SimpleNamespace(
            user_id="USR-0001", status="Cancelled", total_price=20.0, booking_reference="BK-100"
        )
        res = self.service.redeem_booking_points(booking, 500)
        self.assertFalse(res["success"])
        self.assertIn("cancelled booking", res["error"].lower())

    # Concolic C14 - starting valid input for refund_points
    def test_c14_refund_concrete_seed(self):
        self._seed_account(1000)
        self.service.redeem_points("USR-0001", 500, booking_reference="BK-100")
        res = self.service.refund_points("USR-0001", "BK-100")
        self.assertTrue(res["success"])
        self.assertEqual(res["account"]["points"], 1000)
        self.assertTrue(res["tier_upgraded"])

    # Concolic C15 - repeats refund to flip already-refunded check
    def test_c15_refund_flip_already_refunded_check(self):
        self._seed_account(1000)
        self.service.redeem_points("USR-0001", 500, booking_reference="BK-100")
        self.service.refund_points("USR-0001", "BK-100")
        res = self.service.refund_points("USR-0001", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("already been refunded", res["error"].lower())

    # Concolic C16 - uses unknown booking_reference to flip entry exists check
    def test_c16_refund_flip_entry_exists_check(self):
        self._seed_account(1000)
        res = self.service.refund_points("USR-0001", "BK-999")
        self.assertFalse(res["success"])
        self.assertIn("no redeemed points", res["error"].lower())

    # Concolic C17 - changes user_id to flip account not-found check
    def test_c17_refund_flip_not_found_check(self):
        res = self.service.refund_points("USR-9999", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("not found", res["error"].lower())

    # Concolic C18 - blanks booking_reference to flip required check
    def test_c18_refund_flip_booking_ref_check(self):
        res = self.service.refund_points("USR-0001", "")
        self.assertFalse(res["success"])
        self.assertIn("booking reference is required", res["error"].lower())

    # Concolic C19 - blanks user_id to flip required check
    def test_c19_refund_flip_user_id_check(self):
        res = self.service.refund_points("", "BK-100")
        self.assertFalse(res["success"])
        self.assertIn("user id", res["error"].lower())

    # Concolic C20 - starting valid input for refund_booking_points
    def test_c20_refund_booking_concrete_seed(self):
        self._seed_account(1000)
        self.service.redeem_points("USR-0001", 500, booking_reference="BK-100")
        booking = SimpleNamespace(user_id="USR-0001", status="Cancelled", booking_reference="BK-100")
        res = self.service.refund_booking_points(booking)
        self.assertTrue(res["success"])

    # Concolic C21 - flips status to Confirmed
    def test_c21_refund_booking_flip_cancelled_check(self):
        booking = SimpleNamespace(user_id="USR-0001", status="Confirmed", booking_reference="BK-100")
        res = self.service.refund_booking_points(booking)
        self.assertFalse(res["success"])
        self.assertIn("only be refunded for cancelled", res["error"].lower())


if __name__ == "__main__":
    unittest.main()