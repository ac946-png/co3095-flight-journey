import json
import os
import tempfile
import unittest
from datetime import date, datetime

from services.co_passenger_service import CoPassengerService


class TestCoPassengerService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "co_passengers.json")
        self.service = CoPassengerService(store_path=self.store_path)
        self.today = date(2026, 12, 22)
        self.sample_names = [
            "Alice",
            "Bob",
            "Carol",
            "David",
            "Emma",
            "Frank",
            "Grace",
            "Henry",
            "Ivy",
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_store(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _add_alice(self, user_id="USR-0001"):
        return self.service.add_co_passenger(
            user_id=user_id,
            first_name="Alice",
            last_name="Smith",
            date_of_birth="15-06-2005",
            passport_number="123456789",
            nationality="GB",
            today=self.today,
        )

    def test_add_valid_co_passenger_saves_to_json(self):
        result = self.service.add_co_passenger(
            user_id=" USR-0001 ",
            first_name="  Alice  ",
            last_name="  Smith ",
            date_of_birth="15-06-2005",
            passport_number=" 123456789 ",
            nationality="uk",
            today=self.today,
        )

        self.assertTrue(result["success"])
        passenger = result["co_passenger"]
        self.assertEqual(passenger["passenger_id"], "CP-0001")
        self.assertEqual(passenger["first_name"], "Alice")
        self.assertEqual(passenger["last_name"], "Smith")
        self.assertEqual(passenger["date_of_birth"], "15-06-2005")
        self.assertEqual(passenger["passport_number"], "123456789")
        self.assertEqual(passenger["nationality"], "GB")

        listed = self.service.get_co_passengers("USR-0001")
        self.assertTrue(listed["success"])
        self.assertEqual(len(listed["co_passengers"]), 1)
        self.assertEqual(self._load_store()["USR-0001"][0]["passenger_id"], "CP-0001")

    def test_add_valid_co_passenger_without_nationality_and_allows_newborn(self):
        result = self.service.add_co_passenger(
            user_id="USR-0001",
            first_name="Noah",
            last_name="Taylor",
            date_of_birth="22-12-2026",
            passport_number="ab123456",
            today=self.today,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["co_passenger"]["passport_number"], "AB123456")
        self.assertIsNone(result["co_passenger"]["nationality"])

    def test_add_accepts_hyphenated_apostrophe_and_accented_names(self):
        first = self.service.add_co_passenger(
            "USR-0001",
            "Jean-Luc",
            "O'Connor",
            "10-03-1990",
            "123456789",
            nationality="GB",
            today=self.today,
        )
        second = self.service.add_co_passenger(
            "USR-0001",
            "  Anne   Marie ",
            "José",
            "12-04-1992",
            "987654321",
            nationality="GB",
            today=self.today,
        )

        self.assertTrue(first["success"])
        self.assertTrue(second["success"])
        self.assertEqual(second["co_passenger"]["first_name"], "Anne Marie")
        self.assertEqual(second["co_passenger"]["last_name"], "José")

    def test_add_allows_up_to_8_and_rejects_9th(self):
        for i in range(8):
            res = self.service.add_co_passenger(
                "USR-0001",
                self.sample_names[i],
                "Brown",
                f"{10 + i:02d}-05-1995",
                f"10000000{i}",
                nationality="GB",
                today=self.today,
            )
            self.assertTrue(res["success"])

        ninth = self.service.add_co_passenger(
            "USR-0001",
            self.sample_names[8],
            "Brown",
            "20-05-1995",
            "100000008",
            nationality="GB",
            today=self.today,
        )
        self.assertFalse(ninth["success"])
        self.assertIn("8", ninth["error"])
        self.assertEqual(len(self._load_store()["USR-0001"]), 8)

    def test_limit_and_duplicates_are_scoped_per_user(self):
        for i in range(8):
            self.service.add_co_passenger(
                "USR-0001",
                self.sample_names[i],
                "Brown",
                f"{10 + i:02d}-05-1995",
                f"10000000{i}",
                nationality="GB",
                today=self.today,
            )

        user_two = self.service.add_co_passenger(
            "USR-0002",
            self.sample_names[0],
            "Brown",
            "10-05-1995",
            "100000000",
            nationality="GB",
            today=self.today,
        )
        self.assertTrue(user_two["success"])
        self.assertEqual(len(self.service.get_co_passengers("USR-0002")["co_passengers"]), 1)

    def test_removing_passenger_frees_slot_with_unique_id(self):
        for i in range(8):
            self.service.add_co_passenger(
                "USR-0001",
                self.sample_names[i],
                "Brown",
                f"{10 + i:02d}-05-1995",
                f"10000000{i}",
                nationality="GB",
                today=self.today,
            )

        removed = self.service.remove_co_passenger("USR-0001", "CP-0002")
        self.assertTrue(removed["success"])
        self.assertEqual(len(self._load_store()["USR-0001"]), 7)

        replacement = self.service.add_co_passenger(
            "USR-0001",
            self.sample_names[8],
            "Brown",
            "20-05-1995",
            "100000008",
            nationality="GB",
            today=self.today,
        )
        self.assertTrue(replacement["success"])
        ids = [p["passenger_id"] for p in self._load_store()["USR-0001"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_rejects_invalid_names(self):
        bad_names = ["", "   ", "Alice123", "1234", "Alice!", "Alice_Smith", "-Alice", "Alice-", "Jean--Luc"]
        for bad_name in bad_names:
            with self.subTest(first_name=bad_name):
                res = self.service.add_co_passenger(
                    "USR-0001",
                    bad_name,
                    "Smith",
                    "15-06-2005",
                    "123456789",
                    nationality="GB",
                    today=self.today,
                )
                self.assertFalse(res["success"])
            with self.subTest(last_name=bad_name):
                res = self.service.add_co_passenger(
                    "USR-0001",
                    "Alice",
                    bad_name,
                    "15-06-2005",
                    "123456789",
                    nationality="GB",
                    today=self.today,
                )
                self.assertFalse(res["success"])

    def test_rejects_invalid_future_and_unrealistic_dates_of_birth(self):
        bad_dobs = [
            "23-12-2026",  # future date
            "01-01-1890",  # over 120 years old
            "2005-06-15",  # YYYY-MM-DD
            "15/06/2005",  # slashes
            "30-02-2005",  # invalid calendar date
            "",
            "not-a-date",
        ]
        for bad_dob in bad_dobs:
            with self.subTest(dob=bad_dob):
                res = self.service.add_co_passenger(
                    "USR-0001",
                    "Alice",
                    "Smith",
                    bad_dob,
                    "123456789",
                    nationality="GB",
                    today=self.today,
                )
                self.assertFalse(res["success"])

    def test_accepts_date_and_datetime_objects_for_dob(self):
        first = self.service.add_co_passenger(
            "USR-0001",
            "Alice",
            "Smith",
            date(2000, 5, 10),
            "123456789",
            nationality="GB",
            today=self.today,
        )
        second = self.service.add_co_passenger(
            "USR-0001",
            "Bob",
            "Jones",
            datetime(2001, 6, 11, 14, 0),
            "987654321",
            nationality="GB",
            today=self.today,
        )
        self.assertTrue(first["success"])
        self.assertTrue(second["success"])
        self.assertEqual(first["co_passenger"]["date_of_birth"], "10-05-2000")
        self.assertEqual(second["co_passenger"]["date_of_birth"], "11-06-2001")

    def test_rejects_invalid_passport_numbers_and_unsupported_nationality(self):
        cases = [
            ("12345678", "GB"),
            ("YA1234567", "GB"),
            ("", "GB"),
            ("123456789", "ZZ"),
            ("123456789", ""),
            ("", None),
            ("12345", None),
            ("1234567890123", None),
            ("AB 12345", None),
            ("AB-12345", None),
        ]
        for passport, nationality in cases:
            with self.subTest(passport=passport, nationality=nationality):
                res = self.service.add_co_passenger(
                    "USR-0001",
                    "Alice",
                    "Smith",
                    "15-06-2005",
                    passport,
                    nationality=nationality,
                    today=self.today,
                )
                self.assertFalse(res["success"])

    def test_rejects_duplicate_passport_number_case_insensitive(self):
        self.assertTrue(self._add_alice()["success"])

        dup_no_nat = self.service.add_co_passenger(
            "USR-0001",
            "Bob",
            "Jones",
            "20-08-2000",
            " 123456789 ",
            today=self.today,
        )
        dup_other_nat = self.service.add_co_passenger(
            "USR-0001",
            "Carol",
            "White",
            "12-03-1998",
            "123456789",
            nationality="US",
            today=self.today,
        )
        self.assertFalse(dup_no_nat["success"])
        self.assertFalse(dup_other_nat["success"])
        self.assertIn("passport", dup_no_nat["error"].lower())

        self.assertTrue(
            self.service.add_co_passenger(
                "USR-0001",
                "Dave",
                "Green",
                "02-02-1998",
                "ab123456",
                today=self.today,
            )["success"]
        )
        dup_lower = self.service.add_co_passenger(
            "USR-0001",
            "Eve",
            "Black",
            "03-03-1997",
            "  AB123456 ",
            today=self.today,
        )
        self.assertFalse(dup_lower["success"])

    def test_rejects_duplicate_name_and_dob_even_with_different_passport(self):
        self.assertTrue(self._add_alice()["success"])

        dup = self.service.add_co_passenger(
            "USR-0001",
            "  alice ",
            "SMITH",
            "15-06-2005",
            "987654321",
            nationality="GB",
            today=self.today,
        )
        self.assertFalse(dup["success"])
        self.assertIn("name", dup["error"].lower())

    def test_allows_same_name_with_different_dob_and_passport(self):
        self.assertTrue(self._add_alice()["success"])

        other = self.service.add_co_passenger(
            "USR-0001",
            "Alice",
            "Smith",
            "15-06-1980",
            "987654321",
            nationality="GB",
            today=self.today,
        )
        self.assertTrue(other["success"])

    def test_edit_co_passenger_updates_fields_and_persists(self):
        pid = self._add_alice()["co_passenger"]["passenger_id"]

        partial = self.service.edit_co_passenger("USR-0001", pid, first_name="  Alicia ")
        self.assertTrue(partial["success"])
        self.assertEqual(partial["co_passenger"]["first_name"], "Alicia")
        self.assertEqual(partial["co_passenger"]["last_name"], "Smith")

        full = self.service.edit_co_passenger(
            "USR-0001",
            pid,
            last_name="Jones",
            date_of_birth="20-07-2004",
            passport_number="ya7654321",
            nationality="Italy",
            today=self.today,
        )
        self.assertTrue(full["success"])
        saved = self._load_store()["USR-0001"][0]
        self.assertEqual(saved["first_name"], "Alicia")
        self.assertEqual(saved["last_name"], "Jones")
        self.assertEqual(saved["date_of_birth"], "20-07-2004")
        self.assertEqual(saved["passport_number"], "YA7654321")
        self.assertEqual(saved["nationality"], "IT")

    def test_edit_allows_keeping_own_passport_and_name_dob(self):
        pid = self._add_alice()["co_passenger"]["passenger_id"]

        result = self.service.edit_co_passenger(
            "USR-0001",
            pid,
            first_name="ALICE",
            passport_number="123456789",
            today=self.today,
        )
        self.assertTrue(result["success"])

    def test_edit_validates_fields_and_leaves_record_unchanged_on_failure(self):
        pid = self._add_alice()["co_passenger"]["passenger_id"]

        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", pid, first_name="Alice99")["success"]
        )
        self.assertFalse(
            self.service.edit_co_passenger(
                "USR-0001", pid, date_of_birth="23-12-2026", today=self.today
            )["success"]
        )
        # Fails against existing GB nationality
        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", pid, passport_number="YA1234567")["success"]
        )
        # Fails because existing 123456789 does not match IT format
        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", pid, nationality="IT")["success"]
        )

        saved = self._load_store()["USR-0001"][0]
        self.assertEqual(saved["first_name"], "Alice")
        self.assertEqual(saved["date_of_birth"], "15-06-2005")
        self.assertEqual(saved["passport_number"], "123456789")
        self.assertEqual(saved["nationality"], "GB")

    def test_edit_rejects_duplicate_with_another_passenger(self):
        self._add_alice()
        bob_id = self.service.add_co_passenger(
            "USR-0001",
            "Bob",
            "Jones",
            "20-08-2000",
            "987654321",
            nationality="GB",
            today=self.today,
        )["co_passenger"]["passenger_id"]

        dup_passport = self.service.edit_co_passenger(
            "USR-0001", bob_id, passport_number="123456789"
        )
        dup_identity = self.service.edit_co_passenger(
            "USR-0001",
            bob_id,
            first_name="Alice",
            last_name="Smith",
            date_of_birth="15-06-2005",
            today=self.today,
        )
        self.assertFalse(dup_passport["success"])
        self.assertFalse(dup_identity["success"])

        saved_bob = self._load_store()["USR-0001"][1]
        self.assertEqual(saved_bob["first_name"], "Bob")
        self.assertEqual(saved_bob["passport_number"], "987654321")

    def test_edit_rejects_no_fields_missing_passenger_or_wrong_user(self):
        pid = self._add_alice()["co_passenger"]["passenger_id"]

        self.assertFalse(self.service.edit_co_passenger("USR-0001", pid)["success"])
        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", "CP-9999", first_name="New")["success"]
        )
        self.assertFalse(
            self.service.edit_co_passenger("USR-0002", pid, first_name="New")["success"]
        )

    def test_remove_co_passenger_succeeds_and_rejects_missing_or_wrong_user(self):
        pid = self._add_alice()["co_passenger"]["passenger_id"]

        self.assertFalse(self.service.remove_co_passenger("USR-0002", pid)["success"])
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "CP-9999")["success"])
        self.assertEqual(len(self._load_store()["USR-0001"]), 1)

        removed = self.service.remove_co_passenger("USR-0001", pid)
        self.assertTrue(removed["success"])
        self.assertEqual(removed["removed"]["passenger_id"], pid)
        self.assertEqual(self._load_store()["USR-0001"], [])

    def test_rejects_blank_user_id_and_corrupt_json_store(self):
        for blank_id in ["", "   "]:
            self.assertFalse(self.service.get_co_passengers(blank_id)["success"])
            self.assertFalse(
                self.service.add_co_passenger(
                    blank_id, "Alice", "Smith", "15-06-2005", "123456789", today=self.today
                )["success"]
            )
            self.assertFalse(
                self.service.edit_co_passenger(blank_id, "CP-0001", first_name="New")["success"]
            )
            self.assertFalse(self.service.remove_co_passenger(blank_id, "CP-0001")["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")
        self.assertFalse(self.service.get_co_passengers("USR-0001")["success"])
        self.assertFalse(self._add_alice()["success"])
        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", "CP-0001", first_name="New")["success"]
        )
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "CP-0001")["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("[]")
        self.assertFalse(self.service.get_co_passengers("USR-0001")["success"])
        self.assertFalse(self._add_alice()["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write('{"USR-0001": "not-a-list"}')
        self.assertFalse(self.service.get_co_passengers("USR-0001")["success"])
        self.assertFalse(self._add_alice()["success"])


if __name__ == "__main__":
    unittest.main()