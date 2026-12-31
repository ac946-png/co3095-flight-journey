# Story #45 (loyalty_earn) - white-box branch coverage tests

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from models.loyalty import LoyaltyAccount
from services.loyalty_service import LoyaltyService


class TestLoyaltyEarnBranches(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_raw(self, content):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write(content)

    # Branch coverage - hits valid, negative and bool branches in LoyaltyAccount.add_points and tiers
    def test_branch_model_add_points_and_calculate_tier(self):
        acc = LoyaltyAccount("LOY-0001", "USR-0001")
        with self.assertRaises(ValueError):
            acc.add_points(True)
        with self.assertRaises(ValueError):
            acc.add_points(-5)

        acc.add_points(0)
        self.assertEqual(acc.tier, "Bronze")
        acc.add_points(1000)
        self.assertEqual(acc.tier, "Silver")
        acc.add_points(4000)
        self.assertEqual(acc.tier, "Gold")

    # Branch coverage - hits _save_accounts branch when store_path has no parent directory
    def test_branch_save_accounts_without_parent_dir(self):
        old_cwd = os.getcwd()
        try:
            os.chdir(self.temp_dir.name)
            local_service = LoyaltyService(store_path="loyalty_local.json")
            res = local_service.create_account("USR-0001")
            self.assertTrue(res["success"])
            self.assertTrue(os.path.isfile("loyalty_local.json"))
        finally:
            os.chdir(old_cwd)

    # Branch coverage - hits every validation branch in _load_accounts and _record_to_account
    def test_branch_load_accounts_all_validation_branches(self):
        self.assertEqual(self.service._load_accounts(), [])

        self._write_raw("{bad json")
        with self.assertRaises(json.JSONDecodeError):
            self.service._load_accounts()

        bad_payloads = [
            {},
            ["not-a-dict"],
            [{"account_id": 1, "user_id": "U", "points": 0}],
            [{"account_id": "LOY-1", "user_id": 1, "points": 0}],
            [{"account_id": "LOY-1", "user_id": "U", "points": True}],
            [{"account_id": "LOY-1", "user_id": "U", "points": 1.5}],
            [{"account_id": "LOY-1", "user_id": "U", "points": -1}],
            [{"account_id": "LOY-1", "user_id": "U", "points": 0, "awarded_bookings": {}}],
            [{"account_id": "LOY-1", "user_id": "U", "points": 0, "redeemed_bookings": []}],
            [{"account_id": "LOY-1", "user_id": "U", "points": 0, "redeemed_bookings": {"BK-1": "bad"}}],
            [{"account_id": "LOY-1", "user_id": "U", "points": 0, "redeemed_bookings": {"BK-1": {"points": True}}}],
            [{"account_id": "LOY-1", "user_id": "U", "points": 0, "redeemed_bookings": {"BK-1": {"points": 0}}}],
            [
                {
                    "account_id": "LOY-1",
                    "user_id": "U",
                    "points": 0,
                    "redeemed_bookings": {"BK-1": {"points": 100, "refunded": "no"}},
                }
            ],
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                self._write_raw(json.dumps(payload))
                with self.assertRaises(ValueError):
                    self.service._load_accounts()

        valid_payload = [
            {
                "account_id": "LOY-0001",
                "user_id": "USR-0001",
                "points": 100,
                "awarded_bookings": ["BK-1"],
                "redeemed_bookings": {"BK-2": {"points": 50, "refunded": False}},
            }
        ]
        self._write_raw(json.dumps(valid_payload))
        self.assertEqual(len(self.service._load_accounts()), 1)

    # Branch coverage - hits non-string and match/miss branches in helper methods
    def test_branch_helpers_non_string_and_find_record(self):
        self.assertEqual(self.service._clean_user_id(123), "")
        self.assertEqual(self.service._normalize_fare_class(123), "")
        self.assertEqual(self.service._normalize_tier(123), "")

        accounts = [{"user_id": 999}, {"user_id": "USR-0001"}]
        self.assertIsNotNone(self.service._find_record(accounts, "USR-0001"))
        self.assertIsNone(self.service._find_record(accounts, "USR-9999"))

    # Branch coverage - hits bad fare, bad tier and valid branches in calculate_points
    def test_branch_calculate_points(self):
        self.assertFalse(self.service.calculate_points("Invalid")["success"])
        self.assertFalse(self.service.calculate_points("Economy", "Platinum")["success"])
        self.assertTrue(self.service.calculate_points("Business", "Gold")["success"])

    # Branch coverage - hits guard, store errors, duplicate and ID collision loop in create_account
    def test_branch_create_account_and_id_collision(self):
        self.assertFalse(self.service.create_account("")["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.create_account("USR-0001")["success"])
        self._write_raw("{}")
        self.assertFalse(self.service.create_account("USR-0001")["success"])

        # Seed LOY-0002 with len == 1 so next_num starts at 2 and collides
        self._write_raw(json.dumps([{"account_id": "LOY-0002", "user_id": "USR-0002", "points": 0}]))
        self.assertFalse(self.service.create_account("USR-0002")["success"])

        created = self.service.create_account("USR-0001")
        self.assertTrue(created["success"])
        self.assertEqual(created["account"]["account_id"], "LOY-0003")

    # Branch coverage - hits all validation, store error, lookup and upgrade branches in add_points
    def test_branch_add_points(self):
        self.assertFalse(self.service.add_points("", 100)["success"])
        self.assertFalse(self.service.add_points("USR-0001", 0)["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.add_points("USR-0001", 100)["success"])
        self._write_raw("{}")
        self.assertFalse(self.service.add_points("USR-0001", 100)["success"])

        os.remove(self.store_path)
        self.assertFalse(self.service.add_points("USR-0001", 100)["success"])

        self.service.create_account("USR-0001")
        no_upgrade = self.service.add_points("USR-0001", 500)
        self.assertFalse(no_upgrade["tier_upgraded"])
        upgrade = self.service.add_points("USR-0001", 500)
        self.assertTrue(upgrade["tier_upgraded"])

    # Branch coverage - hits every guard, error, cancelled, duplicate and award branch
    def test_branch_award_flight_points(self):
        self.assertFalse(self.service.award_flight_points("", "Economy")["success"])
        self.assertFalse(self.service.award_flight_points("USR-0001", "Economy", status=123)["success"])
        self.assertFalse(self.service.award_flight_points("USR-0001", "Charter")["success"])
        self.assertFalse(
            self.service.award_flight_points("USR-0001", "Economy", booking_reference="")["success"]
        )

        self._write_raw("{bad")
        self.assertFalse(self.service.award_flight_points("USR-0001", "Economy")["success"])
        self._write_raw("{}")
        self.assertFalse(self.service.award_flight_points("USR-0001", "Economy")["success"])

        os.remove(self.store_path)
        self.assertFalse(self.service.award_flight_points("USR-0001", "Economy")["success"])

        self.service.create_account("USR-0001")
        self.assertTrue(
            self.service.award_flight_points("USR-0001", "Economy", status="canceled")["success"]
        )
        self.assertTrue(self.service.award_flight_points("USR-0001", "Economy")["success"])
        self.assertTrue(
            self.service.award_flight_points("USR-0001", "Economy", booking_reference="BK-1")["success"]
        )
        self.assertFalse(
            self.service.award_flight_points("USR-0001", "Economy", booking_reference="BK-1")["success"]
        )

    # Branch coverage - hits flight mismatch and match branches in award_booking_points
    def test_branch_award_booking_points(self):
        self.service.create_account("USR-0001")
        booking = SimpleNamespace(
            user_id="USR-0001",
            flight_id="FL-100",
            status="Confirmed",
            booking_reference="BK-10",
        )
        self.assertFalse(
            self.service.award_booking_points(
                booking, SimpleNamespace(flight_id="FL-200", travel_class="Economy")
            )["success"]
        )
        self.assertTrue(
            self.service.award_booking_points(
                booking, SimpleNamespace(flight_id="FL-100", travel_class="Economy")
            )["success"]
        )

    # Branch coverage - hits guard, store errors, not found and success in get_account
    def test_branch_get_account(self):
        self.assertFalse(self.service.get_account("")["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.get_account("USR-0001")["success"])
        self._write_raw("{}")
        self.assertFalse(self.service.get_account("USR-0001")["success"])

        os.remove(self.store_path)
        self.assertFalse(self.service.get_account("USR-0001")["success"])

        self.service.create_account("USR-0001")
        self.assertTrue(self.service.get_account("USR-0001")["success"])


if __name__ == "__main__":
    unittest.main()