# Story #32 (co_passenger_service) - white-box branch coverage tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime

from services.co_passenger_service import CoPassengerService
from services.passport_service import PassportService


class TestCoPassengerServiceBranches(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "co_passengers.json")
        self.service = CoPassengerService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_raw(self, content):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write(content)

    # Branch coverage - hits explicit passport_service and _save_store with no parent folder
    def test_branch_init_and_save_without_parent_dir(self):
        custom_ps = PassportService()
        old_cwd = os.getcwd()
        try:
            os.chdir(self.temp_dir.name)
            local_service = CoPassengerService(
                store_path="co_passengers_local.json", passport_service=custom_ps
            )
            self.assertIs(local_service.passport_service, custom_ps)
            res = local_service.add_co_passenger(
                "USR-0001", "Emma", "Smith", "14-05-1998", "AB123456", today=self.today
            )
            self.assertTrue(res["success"])
            self.assertTrue(os.path.isfile("co_passengers_local.json"))
        finally:
            os.chdir(old_cwd)

    # Branch coverage - hits missing file, non-dict JSON, non-list user entry and JSONDecodeError
    def test_branch_load_store_errors(self):
        self.assertEqual(self.service._load_store(), {})

        self._write_raw("{bad json")
        with self.assertRaises(json.JSONDecodeError):
            self.service._load_store()

        self._write_raw("[]")
        with self.assertRaises(ValueError):
            self.service._load_store()

        self._write_raw(json.dumps({"USR-0001": "not-a-list"}))
        with self.assertRaises(ValueError):
            self.service._load_store()

    # Branch coverage - hits non-string and normal branches in helper methods
    def test_branch_helpers_non_string_and_edge_paths(self):
        self.assertEqual(self.service._clean_user_id(123), "")
        self.assertEqual(self.service._clean_user_id(" USR-1 "), "USR-1")
        self.assertEqual(self.service._normalize_name(123), "")
        self.assertEqual(self.service._normalize_name("  Anna   May "), "Anna May")

        self.assertFalse(self.service._validate_name("", "First name")["success"])
        self.assertFalse(self.service._validate_name("Anna1", "First name")["success"])
        self.assertTrue(self.service._validate_name("Anna-May", "First name")["success"])

    # Branch coverage - hits datetime, date, bad type, bad regex, fake date, today=None, future and >120
    def test_branch_validate_dob_all_types_and_age_check(self):
        self.assertTrue(self.service._validate_dob(datetime(2000, 1, 1, 8, 0), today=self.today)["success"])
        self.assertTrue(self.service._validate_dob(date(2000, 1, 1), today=self.today)["success"])
        self.assertFalse(self.service._validate_dob(20000101, today=self.today)["success"])
        self.assertFalse(self.service._validate_dob("2000-01-01", today=self.today)["success"])
        self.assertFalse(self.service._validate_dob("30-02-2000", today=self.today)["success"])
        self.assertFalse(self.service._validate_dob("22-12-2026", today=self.today)["success"])
        self.assertTrue(self.service._validate_dob("22-12-1905", today=self.today)["success"])
        self.assertFalse(self.service._validate_dob("21-12-1905", today=self.today)["success"])
        self.assertTrue(self.service._validate_dob("01-01-2000", today=None)["success"])

    # Branch coverage - hits nationality-based and general passport validation paths
    def test_branch_validate_passport_with_and_without_nationality(self):
        self.assertTrue(self.service._validate_passport("123456789", "GB")["success"])
        self.assertFalse(self.service._validate_passport("12345", "GB")["success"])
        self.assertFalse(self.service._validate_passport(123456, None)["success"])
        self.assertFalse(self.service._validate_passport("AB12", None)["success"])
        self.assertTrue(self.service._validate_passport("ab1234", None)["success"])

    # Branch coverage - skips bad rows and excluded item, hits both duplicate types and clean return
    def test_branch_find_duplicate_skips_bad_rows_and_matches(self):
        self_record = {
            "passenger_id": "CP-0001",
            "first_name": "Emma",
            "last_name": "Smith",
            "date_of_birth": "14-05-1998",
            "passport_number": "AB123456",
        }
        other_record = {
            "passenger_id": "CP-0002",
            "first_name": "Liam",
            "last_name": "Brown",
            "date_of_birth": "01-01-1990",
            "passport_number": "CD123456",
        }
        rows = [
            "bad-row",
            self_record,
            {"passport_number": 999, "first_name": 1, "last_name": 2, "date_of_birth": 3},
            other_record,
        ]
        self.assertIsNone(
            self.service._find_duplicate_error(
                rows, "Emma", "Smith", "14-05-1998", "AB123456", exclude_passenger=self_record
            )
        )
        self.assertIn(
            "passport number",
            self.service._find_duplicate_error(
                rows, "New", "Person", "05-05-2000", "CD123456"
            ).lower(),
        )
        self.assertIn(
            "same name",
            self.service._find_duplicate_error(
                rows, "liam", "BROWN", "01-01-1990", "EF999999"
            ).lower(),
        )

    # Branch coverage - hits blank user_id, JSONDecodeError, ValueError and success on get
    def test_branch_get_co_passengers(self):
        self.assertFalse(self.service.get_co_passengers("")["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.get_co_passengers("USR-0001")["success"])

        self._write_raw("[]")
        self.assertFalse(self.service.get_co_passengers("USR-0001")["success"])

        os.remove(self.store_path)
        self.assertTrue(self.service.get_co_passengers("USR-0001")["success"])

    # Branch coverage - hits every guard, validation error, duplicate and ID collision on add
    def test_branch_add_co_passenger_errors_and_id_collision(self):
        self.assertFalse(
            self.service.add_co_passenger("", "A", "B", "01-01-2000", "AB1234", today=self.today)["success"]
        )
        self._write_raw("{bad")
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "A", "B", "01-01-2000", "AB1234", today=self.today)["success"]
        )
        self._write_raw("[]")
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "A", "B", "01-01-2000", "AB1234", today=self.today)["success"]
        )

        full_list = [{"passenger_id": f"CP-{i:04d}"} for i in range(1, 9)]
        self._write_raw(json.dumps({"USR-0001": full_list}))
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "Emma", "Smith", "01-01-2000", "AB1234", today=self.today)["success"]
        )

        # Seed bad row + CP-0003 so len == 2 makes next_num start at 3 and collide
        self._write_raw(json.dumps({
            "USR-0001": [
                "not-a-dict",
                {
                    "passenger_id": "CP-0003",
                    "first_name": "Other",
                    "last_name": "One",
                    "date_of_birth": "02-02-1990",
                    "passport_number": "ZZ999999",
                    "nationality": None,
                },
            ]
        }))
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "", "Smith", "01-01-2000", "AB1234", today=self.today)["success"]
        )
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "Emma", "", "01-01-2000", "AB1234", today=self.today)["success"]
        )
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "Emma", "Smith", "bad", "AB1234", today=self.today)["success"]
        )
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "Emma", "Smith", "01-01-2000", "123", today=self.today)["success"]
        )
        self.assertFalse(
            self.service.add_co_passenger("USR-0001", "Emma", "Smith", "01-01-2000", "ZZ999999", today=self.today)["success"]
        )

        created = self.service.add_co_passenger(
            "USR-0001", "Emma", "Smith", "01-01-2000", "AB1234", today=self.today
        )
        self.assertTrue(created["success"])
        self.assertEqual(created["co_passenger"]["passenger_id"], "CP-0004")

    # Branch coverage - hits input guards, store errors, skipped rows and not-found on edit
    def test_branch_edit_co_passenger_guard_and_not_found(self):
        self.assertFalse(self.service.edit_co_passenger("", "CP-0001", first_name="Mia")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", 123, first_name="Mia")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", "CP-0001")["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.edit_co_passenger("USR-0001", "CP-0001", first_name="Mia")["success"])
        self._write_raw("[]")
        self.assertFalse(self.service.edit_co_passenger("USR-0001", "CP-0001", first_name="Mia")["success"])

        self._write_raw(json.dumps({"USR-0001": ["bad-row", {"passenger_id": 999}]}))
        self.assertFalse(self.service.edit_co_passenger("USR-0001", "CP-0001", first_name="Mia")["success"])

    # Branch coverage - hits fail and pass branches for every optional field on edit
    def test_branch_edit_co_passenger_each_field_and_errors(self):
        cp1 = self.service.add_co_passenger(
            "USR-0001", "Emma", "Smith", "14-05-1998", "123456789", today=self.today
        )["co_passenger"]["passenger_id"]
        self.service.add_co_passenger(
            "USR-0001", "Noah", "Brown", "01-01-1990", "987654321", today=self.today
        )

        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1, first_name="123")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1, last_name="123")["success"])
        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", cp1, date_of_birth="bad", today=self.today)["success"]
        )
        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1, passport_number="123")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1, passport_number="987654321")["success"])

        self.assertTrue(self.service.edit_co_passenger("USR-0001", cp1, first_name="Emilia")["success"])
        self.assertTrue(self.service.edit_co_passenger("USR-0001", cp1, last_name="Jones")["success"])
        self.assertTrue(
            self.service.edit_co_passenger("USR-0001", cp1, date_of_birth="15-05-1998", today=self.today)["success"]
        )
        self.assertTrue(self.service.edit_co_passenger("USR-0001", cp1, nationality="GB")["success"])
        self.assertTrue(self.service.edit_co_passenger("USR-0001", cp1, passport_number="111222333")["success"])

    # Branch coverage - hits guards, store errors, skipped rows, match and not-found on remove
    def test_branch_remove_co_passenger(self):
        self.assertFalse(self.service.remove_co_passenger("", "CP-0001")["success"])
        self.assertFalse(self.service.remove_co_passenger("USR-0001", 123)["success"])

        self._write_raw("{bad")
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "CP-0001")["success"])
        self._write_raw("[]")
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "CP-0001")["success"])

        self._write_raw(json.dumps({
            "USR-0001": ["bad-row", {"passenger_id": 999}, {"passenger_id": "CP-0002"}]
        }))
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "CP-9999")["success"])
        self.assertTrue(self.service.remove_co_passenger("USR-0001", "CP-0002")["success"])


if __name__ == "__main__":
    unittest.main()