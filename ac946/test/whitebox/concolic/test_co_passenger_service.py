# Story #32 (co_passenger_service) - concolic tests (start with seeds, then flip one check at a time)

import json
import os
import tempfile
import unittest
from datetime import date

from services.co_passenger_service import CoPassengerService


class TestCoPassengerServiceConcolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "co_passengers.json")
        self.service = CoPassengerService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run_add_seed(self, **overrides):
        params = {
            "user_id": "USR-0001",
            "first_name": "Emma",
            "last_name": "Smith",
            "date_of_birth": "14-05-1998",
            "passport_number": "AB123456",
            "nationality": None,
            "today": self.today,
        }
        params.update(overrides)
        return self.service.add_co_passenger(**params)

    # Concolic C0 - starting valid input for get_co_passengers
    def test_c0_get_concrete_seed(self):
        result = self.service.get_co_passengers("USR-0001")
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passengers"], [])

    # Concolic C1 - blanks user_id to flip required check on get
    def test_c1_get_flip_user_id_check(self):
        result = self.service.get_co_passengers("")
        self.assertFalse(result["success"])
        self.assertIn("user id", result["error"].lower())

    # Concolic C2 - breaks JSON text to trigger JSONDecodeError on get
    def test_c2_get_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self.service.get_co_passengers("USR-0001")
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C3 - starting valid input for add_co_passenger (general passport rule)
    def test_c3_add_concrete_seed_general(self):
        result = self._run_add_seed()
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["passenger_id"], "CP-0001")

    # Concolic C4 - passes nationality='GB' to flip to country passport rules
    def test_c4_add_flip_nationality_branch(self):
        result = self._run_add_seed(passport_number="123456789", nationality="GB")
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["nationality"], "GB")

    # Concolic C5 - seeds same name and DOB with new passport to flip name+DOB duplicate check
    def test_c5_add_flip_duplicate_name_dob_check(self):
        self._run_add_seed()
        result = self._run_add_seed(passport_number="CD987654")
        self.assertFalse(result["success"])
        self.assertIn("same name and date of birth", result["error"].lower())

    # Concolic C6 - seeds same passport with different name to flip passport duplicate check
    def test_c6_add_flip_duplicate_passport_check(self):
        self._run_add_seed()
        result = self._run_add_seed(first_name="Liam", date_of_birth="01-01-1990")
        self.assertFalse(result["success"])
        self.assertIn("passport number is already saved", result["error"].lower())

    # Concolic C7 - shortens passport under 6 chars to flip general passport format check
    def test_c7_add_flip_general_passport_format(self):
        result = self._run_add_seed(passport_number="AB12")
        self.assertFalse(result["success"])
        self.assertIn("6 to 12", result["error"].lower())

    # Concolic C8 - blanks passport number to flip required passport check
    def test_c8_add_flip_passport_required_check(self):
        result = self._run_add_seed(passport_number="")
        self.assertFalse(result["success"])
        self.assertIn("required", result["error"].lower())

    # Concolic C9 - moves DOB past 120 years ago to flip max age check
    def test_c9_add_flip_max_age_check(self):
        result = self._run_add_seed(date_of_birth="21-12-1905")
        self.assertFalse(result["success"])
        self.assertIn("not realistic", result["error"].lower())

    # Concolic C10 - sets DOB to tomorrow to flip future date check
    def test_c10_add_flip_future_dob_check(self):
        result = self._run_add_seed(date_of_birth="22-12-2026")
        self.assertFalse(result["success"])
        self.assertIn("future", result["error"].lower())

    # Concolic C11 - changes DOB to 30 Feb to trigger invalid calendar date
    def test_c11_add_flip_calendar_date_check(self):
        result = self._run_add_seed(date_of_birth="30-02-1998")
        self.assertFalse(result["success"])
        self.assertIn("calendar date", result["error"].lower())

    # Concolic C12 - switches DOB to YYYY-MM-DD to flip format check
    def test_c12_add_flip_dob_pattern_check(self):
        result = self._run_add_seed(date_of_birth="1998-05-14")
        self.assertFalse(result["success"])
        self.assertIn("dd-mm-yyyy", result["error"].lower())

    # Concolic C13 - adds a symbol to last_name to flip name pattern check
    def test_c13_add_flip_last_name_pattern(self):
        result = self._run_add_seed(last_name="Smith!")
        self.assertFalse(result["success"])
        self.assertIn("may only contain", result["error"].lower())

    # Concolic C14 - blanks first_name to flip required name check
    def test_c14_add_flip_first_name_required(self):
        result = self._run_add_seed(first_name="")
        self.assertFalse(result["success"])
        self.assertIn("first name is required", result["error"].lower())

    # Concolic C15 - fills user list to 8 to flip the max limit check
    def test_c15_add_flip_max_limit_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump({"USR-0001": [{"passenger_id": f"CP-{i:04d}"} for i in range(1, 9)]}, file)
        result = self._run_add_seed()
        self.assertFalse(result["success"])
        self.assertIn("at most 8", result["error"].lower())

    # Concolic C16 - sets JSON root to [] to flip dict format check
    def test_c16_add_flip_store_format_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("[]")
        result = self._run_add_seed()
        self.assertFalse(result["success"])
        self.assertIn("format is invalid", result["error"].lower())

    # Concolic C17 - breaks JSON text to trigger JSONDecodeError on add
    def test_c17_add_flip_json_parse_check(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not json")
        result = self._run_add_seed()
        self.assertFalse(result["success"])
        self.assertIn("invalid json", result["error"].lower())

    # Concolic C18 - blanks user_id to flip required check on add
    def test_c18_add_flip_user_id_required(self):
        result = self._run_add_seed(user_id="")
        self.assertFalse(result["success"])
        self.assertIn("user id", result["error"].lower())

    # Concolic C19 - starting valid input for edit_co_passenger
    def test_c19_edit_concrete_seed(self):
        cp_id = self._run_add_seed()["co_passenger"]["passenger_id"]
        result = self.service.edit_co_passenger("USR-0001", cp_id, first_name="Emilia")
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["first_name"], "Emilia")

    # Concolic C20 - edits passport to match another saved passenger
    def test_c20_edit_flip_duplicate_check(self):
        cp1 = self._run_add_seed()["co_passenger"]["passenger_id"]
        self._run_add_seed(first_name="Noah", date_of_birth="01-01-1990", passport_number="CD654321")
        result = self.service.edit_co_passenger("USR-0001", cp1, passport_number="CD654321")
        self.assertFalse(result["success"])
        self.assertIn("already saved", result["error"].lower())

    # Concolic C21 - sets nationality to GB when saved passport fails GB format
    def test_c21_edit_flip_passport_revalidation(self):
        cp_id = self._run_add_seed()["co_passenger"]["passenger_id"]
        result = self.service.edit_co_passenger("USR-0001", cp_id, nationality="GB")
        self.assertFalse(result["success"])
        self.assertIn("invalid passport number format for gb", result["error"].lower())

    # Concolic C22 - changes passenger_id to unknown ID to flip found check
    def test_c22_edit_flip_not_found_check(self):
        result = self.service.edit_co_passenger("USR-0001", "CP-9999", first_name="Emilia")
        self.assertFalse(result["success"])
        self.assertIn("not found", result["error"].lower())

    # Concolic C23 - leaves all update fields None to flip at-least-one check
    def test_c23_edit_flip_no_fields_check(self):
        cp_id = self._run_add_seed()["co_passenger"]["passenger_id"]
        result = self.service.edit_co_passenger("USR-0001", cp_id)
        self.assertFalse(result["success"])
        self.assertIn("at least one field", result["error"].lower())

    # Concolic C24 - blanks passenger_id to flip required check on edit
    def test_c24_edit_flip_passenger_id_check(self):
        result = self.service.edit_co_passenger("USR-0001", "", first_name="Emilia")
        self.assertFalse(result["success"])
        self.assertIn("passenger id", result["error"].lower())

    # Concolic C25 - starting valid input for remove_co_passenger
    def test_c25_remove_concrete_seed(self):
        cp_id = self._run_add_seed()["co_passenger"]["passenger_id"]
        result = self.service.remove_co_passenger("USR-0001", cp_id)
        self.assertTrue(result["success"])
        self.assertEqual(result["removed"]["passenger_id"], cp_id)

    # Concolic C26 - changes passenger_id to unknown ID to flip found check on remove
    def test_c26_remove_flip_not_found_check(self):
        result = self.service.remove_co_passenger("USR-0001", "CP-9999")
        self.assertFalse(result["success"])
        self.assertIn("not found", result["error"].lower())

    # Concolic C27 - blanks passenger_id to flip required check on remove
    def test_c27_remove_flip_passenger_id_check(self):
        result = self.service.remove_co_passenger("USR-0001", "")
        self.assertFalse(result["success"])
        self.assertIn("passenger id", result["error"].lower())


if __name__ == "__main__":
    unittest.main()