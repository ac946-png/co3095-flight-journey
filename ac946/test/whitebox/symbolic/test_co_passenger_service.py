# Story #32 (co_passenger_service) - symbolic execution path tests

import json
import os
import tempfile
import unittest
from datetime import date

from services.co_passenger_service import CoPassengerService


class TestCoPassengerServiceSymbolic(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "co_passengers.json")
        self.service = CoPassengerService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _add(self, **overrides):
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

    # Symbolic (Path 1) - get_co_passengers with blank user_id
    def test_path_p1_get_blank_user_id(self):
        result = self.service.get_co_passengers("")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User ID is required.")

    # Symbolic (Path 2) - get_co_passengers with corrupt JSON
    def test_path_p2_get_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self.service.get_co_passengers("USR-0001")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Co-passenger store contains invalid JSON.")

    # Symbolic (Path 3) - get_co_passengers when JSON root isn't a dict
    def test_path_p3_get_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("[]")
        result = self.service.get_co_passengers("USR-0001")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Co-passenger store format is invalid.")

    # Symbolic (Path 4) - get_co_passengers succeeds
    def test_path_p4_get_success(self):
        result = self.service.get_co_passengers("USR-0001")
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passengers"], [])

    # Symbolic (Path 5) - add_co_passenger with blank user_id
    def test_path_p5_add_blank_user_id(self):
        result = self._add(user_id="")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User ID is required.")

    # Symbolic (Path 6) - add_co_passenger with corrupt JSON
    def test_path_p6_add_corrupt_json(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad")
        result = self._add()
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Co-passenger store contains invalid JSON.")

    # Symbolic (Path 7) - add_co_passenger when user entry isn't a list
    def test_path_p7_add_invalid_store_format(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump({"USR-0001": {}}, file)
        result = self._add()
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Co-passenger store format is invalid.")

    # Symbolic (Path 8) - add_co_passenger when user already has 8 saved
    def test_path_p8_add_max_limit_reached(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump({"USR-0001": [{"passenger_id": f"CP-{i:04d}"} for i in range(1, 9)]}, file)
        result = self._add()
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "You can save at most 8 co-passengers.")

    # Symbolic (Path 9) - add_co_passenger with blank first_name
    def test_path_p9_add_blank_first_name(self):
        result = self._add(first_name="")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "First name is required.")

    # Symbolic (Path 10) - add_co_passenger with invalid chars in first_name
    def test_path_p10_add_invalid_first_name(self):
        result = self._add(first_name="Emma2")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "First name may only contain letters, spaces, hyphens, and apostrophes.",
        )

    # Symbolic (Path 11) - add_co_passenger with blank last_name
    def test_path_p11_add_blank_last_name(self):
        result = self._add(last_name="   ")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Last name is required.")

    # Symbolic (Path 12) - add_co_passenger with invalid chars in last_name
    def test_path_p12_add_invalid_last_name(self):
        result = self._add(last_name="Smith!")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Last name may only contain letters, spaces, hyphens, and apostrophes.",
        )

    # Symbolic (Path 13) - add_co_passenger with wrong DOB format
    def test_path_p13_add_bad_dob_format(self):
        result = self._add(date_of_birth="1998-05-14")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth must be in DD-MM-YYYY format.")

    # Symbolic (Path 14) - add_co_passenger with fake calendar DOB
    def test_path_p14_add_fake_calendar_dob(self):
        result = self._add(date_of_birth="30-02-1998")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth is not a valid calendar date.")

    # Symbolic (Path 15) - add_co_passenger with future DOB
    def test_path_p15_add_future_dob(self):
        result = self._add(date_of_birth="22-12-2026")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth cannot be in the future.")

    # Symbolic (Path 16) - add_co_passenger with age over 120
    def test_path_p16_add_unrealistic_age(self):
        result = self._add(date_of_birth="21-12-1905")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Date of birth is not realistic.")

    # Symbolic (Path 17) - add_co_passenger with blank general passport
    def test_path_p17_add_blank_general_passport(self):
        result = self._add(passport_number="")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passport number is required.")

    # Symbolic (Path 18) - add_co_passenger with invalid general passport length
    def test_path_p18_add_bad_general_passport(self):
        result = self._add(passport_number="AB123")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passport number must be 6 to 12 letters or digits.")

    # Symbolic (Path 19) - add_co_passenger with invalid GB passport format
    def test_path_p19_add_bad_nationality_passport(self):
        result = self._add(passport_number="AB123456", nationality="GB")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid passport number format for GB.")

    # Symbolic (Path 20) - add_co_passenger with duplicate passport number
    def test_path_p20_add_duplicate_passport(self):
        self._add()
        result = self._add(first_name="Liam", date_of_birth="01-01-1990")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "A co-passenger with this passport number is already saved.",
        )

    # Symbolic (Path 21) - add_co_passenger with duplicate name and DOB
    def test_path_p21_add_duplicate_name_and_dob(self):
        self._add()
        result = self._add(passport_number="CD999999")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "A co-passenger with the same name and date of birth is already saved.",
        )

    # Symbolic (Path 22) - add_co_passenger succeeds with general passport rule
    def test_path_p22_add_success_general(self):
        result = self._add()
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["passenger_id"], "CP-0001")
        self.assertIsNone(result["co_passenger"]["nationality"])

    # Symbolic (Path 23) - add_co_passenger succeeds with nationality check
    def test_path_p23_add_success_with_nationality(self):
        result = self._add(passport_number="123456789", nationality="GB")
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["nationality"], "GB")

    # Symbolic (Path 24) - edit_co_passenger with blank user_id
    def test_path_p24_edit_blank_user_id(self):
        result = self.service.edit_co_passenger("", "CP-0001", first_name="Mia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User ID is required.")

    # Symbolic (Path 25) - edit_co_passenger with blank passenger_id
    def test_path_p25_edit_blank_passenger_id(self):
        result = self.service.edit_co_passenger("USR-0001", "", first_name="Mia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passenger ID is required.")

    # Symbolic (Path 26) - edit_co_passenger with no fields to update
    def test_path_p26_edit_no_fields(self):
        result = self.service.edit_co_passenger("USR-0001", "CP-0001")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Provide at least one field to update.")

    # Symbolic (Path 27) - edit_co_passenger when passenger isn't saved
    def test_path_p27_edit_not_found(self):
        result = self.service.edit_co_passenger("USR-0001", "CP-9999", first_name="Mia")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Co-passenger not found.")

    # Symbolic (Path 28) - edit_co_passenger with invalid updated field
    def test_path_p28_edit_invalid_field(self):
        cp_id = self._add()["co_passenger"]["passenger_id"]
        result = self.service.edit_co_passenger("USR-0001", cp_id, passport_number="12")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passport number must be 6 to 12 letters or digits.")

    # Symbolic (Path 29) - edit_co_passenger collides with another saved passenger
    def test_path_p29_edit_duplicate_other(self):
        cp1 = self._add()["co_passenger"]["passenger_id"]
        self._add(first_name="Noah", date_of_birth="01-01-1990", passport_number="CD654321")
        result = self.service.edit_co_passenger("USR-0001", cp1, passport_number="CD654321")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "A co-passenger with this passport number is already saved.",
        )

    # Symbolic (Path 30) - edit_co_passenger updates and saves cleanly
    def test_path_p30_edit_success(self):
        cp_id = self._add()["co_passenger"]["passenger_id"]
        result = self.service.edit_co_passenger("USR-0001", cp_id, first_name="Emilia")
        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["first_name"], "Emilia")

    # Symbolic (Path 31) - remove_co_passenger with blank user_id
    def test_path_p31_remove_blank_user_id(self):
        result = self.service.remove_co_passenger("", "CP-0001")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "User ID is required.")

    # Symbolic (Path 32) - remove_co_passenger with blank passenger_id
    def test_path_p32_remove_blank_passenger_id(self):
        result = self.service.remove_co_passenger("USR-0001", "")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passenger ID is required.")

    # Symbolic (Path 33) - remove_co_passenger when passenger isn't saved
    def test_path_p33_remove_not_found(self):
        result = self.service.remove_co_passenger("USR-0001", "CP-9999")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Co-passenger not found.")

    # Symbolic (Path 34) - remove_co_passenger deletes record cleanly
    def test_path_p34_remove_success(self):
        cp_id = self._add()["co_passenger"]["passenger_id"]
        result = self.service.remove_co_passenger("USR-0001", cp_id)
        self.assertTrue(result["success"])
        self.assertEqual(result["removed"]["passenger_id"], cp_id)


if __name__ == "__main__":
    unittest.main()