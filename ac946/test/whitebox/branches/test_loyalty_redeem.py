# Story #46 (loyalty_redeem) - white-box branch coverage tests

import os
import tempfile
import unittest
from types import SimpleNamespace

from models.loyalty import LoyaltyAccount
from services.loyalty_service import LoyaltyService


class TestLoyaltyRedeemBranches(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_raw(self, content):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write(content)

    # Branch coverage - hits invalid type, <=0, over-balance, downgrade and <500 in model
    def test_branch_model_redeem_points(self):
        acc = LoyaltyAccount("LOY-0001", "USR-0001", points=1000, tier="Silver")
        self.assertFalse(acc.redeem_points(True))
        self.assertFalse(acc.redeem_points(10.5))
        self.assertFalse(acc.redeem_points(0))
        self.assertFalse(acc.redeem_points(1001))
        self.assertTrue(acc.redeem_points(501))
        self.assertEqual(acc.points, 499)
        self.assertEqual(acc.tier, "Bronze")
        self.assertFalse(acc.redeem_points(1))

    # Branch coverage - hits every input guard and store error branch in redeem_points
    def test_branch_redeem_points_input_and_store_errors(self):
        self.assertFalse(self.service.redeem_points("", 100)["success"])
        self.assertFalse(self.service.redeem_points("USR-0001", 0)["success"])
        for bad_fare in [True, "10", float("nan"), float("inf"), -1]:
            self.assertFalse(self.service.redeem_points("USR-0001", 100, fare_amount=bad_fare)["success"])
        self.assertFalse(self.service.redeem_points("USR-0001", 100, booking_reference="")["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.redeem_points("USR-0001", 100)["success"])
        self._write_raw("{}")
        self.assertFalse(self.service.redeem_points("USR-0001", 100)["success"])

        os.remove(self.store_path)
        self.assertFalse(self.service.redeem_points("USR-0001", 100)["success"])

    # Branch coverage - hits duplicate ref, refunded ref reuse, <500, >balance, >fare and success paths
    def test_branch_redeem_points_rules_and_success(self):
        self.service.create_account("USR-0001")
        self.assertFalse(self.service.redeem_points("USR-0001", 100)["success"])

        self.service.add_points("USR-0001", 1000)
        self.assertFalse(self.service.redeem_points("USR-0001", 1001)["success"])
        self.assertFalse(self.service.redeem_points("USR-0001", 500, fare_amount=4.0)["success"])

        # Without fare_amount or booking_reference
        self.assertTrue(self.service.redeem_points("USR-0001", 100)["success"])
        # With fare_amount and booking_reference
        self.assertTrue(
            self.service.redeem_points("USR-0001", 200, fare_amount=10.0, booking_reference="BK-1")["success"]
        )
        # Duplicate active ref blocked, then allowed again after refund
        self.assertFalse(self.service.redeem_points("USR-0001", 100, booking_reference="BK-1")["success"])
        self.assertTrue(self.service.refund_points("USR-0001", "BK-1")["success"])
        self.assertTrue(self.service.redeem_points("USR-0001", 100, booking_reference="BK-1")["success"])

    # Branch coverage - hits cancelled, non-str status and active branches in redeem_booking_points
    def test_branch_redeem_booking_points(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 1000)

        cancelled = SimpleNamespace(
            user_id="USR-0001", status="cancelled", total_price=20.0, booking_reference="BK-10"
        )
        non_str_status = SimpleNamespace(
            user_id="USR-0001", status=None, total_price=20.0, booking_reference="BK-11"
        )
        active = SimpleNamespace(
            user_id="USR-0001", status="Confirmed", total_price=20.0, booking_reference="BK-12"
        )

        self.assertFalse(self.service.redeem_booking_points(cancelled, 100)["success"])
        self.assertTrue(self.service.redeem_booking_points(non_str_status, 100)["success"])
        self.assertTrue(self.service.redeem_booking_points(active, 100)["success"])

    # Branch coverage - hits every guard, store error, missing/duplicate entry and upgrade branch
    def test_branch_refund_points(self):
        self.assertFalse(self.service.refund_points("", "BK-1")["success"])
        self.assertFalse(self.service.refund_points("USR-0001", 123)["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.refund_points("USR-0001", "BK-1")["success"])
        self._write_raw("{}")
        self.assertFalse(self.service.refund_points("USR-0001", "BK-1")["success"])

        os.remove(self.store_path)
        self.assertFalse(self.service.refund_points("USR-0001", "BK-1")["success"])

        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 1000)
        self.assertFalse(self.service.refund_points("USR-0001", "BK-MISSING")["success"])

        self.service.redeem_points("USR-0001", 500, booking_reference="BK-UPGRADE")
        refund_up = self.service.refund_points("USR-0001", "BK-UPGRADE")
        self.assertTrue(refund_up["success"])
        self.assertTrue(refund_up["tier_upgraded"])
        self.assertFalse(self.service.refund_points("USR-0001", "BK-UPGRADE")["success"])

        self.service.add_points("USR-0001", 500)  # now 1500
        self.service.redeem_points("USR-0001", 100, booking_reference="BK-SAME")
        refund_same = self.service.refund_points("USR-0001", "BK-SAME")
        self.assertTrue(refund_same["success"])
        self.assertFalse(refund_same["tier_upgraded"])

    # Branch coverage - hits non-str status, non-cancelled and canceled branches in refund_booking_points
    def test_branch_refund_booking_points(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 1000)
        self.service.redeem_points("USR-0001", 200, booking_reference="BK-20")

        self.assertFalse(
            self.service.refund_booking_points(
                SimpleNamespace(user_id="USR-0001", status=None, booking_reference="BK-20")
            )["success"]
        )
        self.assertFalse(
            self.service.refund_booking_points(
                SimpleNamespace(user_id="USR-0001", status="Confirmed", booking_reference="BK-20")
            )["success"]
        )
        self.assertTrue(
            self.service.refund_booking_points(
                SimpleNamespace(user_id="USR-0001", status="canceled", booking_reference="BK-20")
            )["success"]
        )


if __name__ == "__main__":
    unittest.main()