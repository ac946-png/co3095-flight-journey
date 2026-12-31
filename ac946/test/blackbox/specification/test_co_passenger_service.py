# Story #32 (co_passenger_service) - black-box specification tests

import json
import os
import tempfile
import unittest
from datetime import date, datetime

from services.co_passenger_service import CoPassengerService


class TestCoPassengerServiceSpecification(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "co_passengers.json")
        self.service = CoPassengerService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _add_default(self, user_id="USR-0001", **overrides):
        params = {
            "user_id": user_id,
            "first_name": "Emma",
            "last_name": "Johnson",
            "date_of_birth": "14-05-1998",
            "passport_number": "AB123456",
            "nationality": None,
            "today": self.today,
        }
        params.update(overrides)
        return self.service.add_co_passenger(**params)

    # Equivalence partitioning - returns empty list first, then saved co-passengers
    def test_ep_get_co_passengers_empty_and_populated(self):
        empty = self.service.get_co_passengers("USR-0001")
        self.assertTrue(empty["success"])
        self.assertEqual(empty["co_passengers"], [])

        added = self._add_default()
        self.assertTrue(added["success"])

        loaded = self.service.get_co_passengers("  USR-0001  ")
        self.assertTrue(loaded["success"])
        self.assertEqual(len(loaded["co_passengers"]), 1)
        self.assertEqual(loaded["co_passengers"][0]["passenger_id"], "CP-0001")

    # Equivalence partitioning - blank or missing user_id fails on get
    def test_ep_get_co_passengers_rejects_blank_or_missing_user_id(self):
        for bad_id in ["", "   ", None]:
            with self.subTest(user_id=bad_id):
                result = self.service.get_co_passengers(bad_id)
                self.assertFalse(result["success"])
                self.assertIn("user id", result["error"].lower())

    # Equivalence partitioning - valid add works with general passport and nationality rules
    def test_ep_add_valid_co_passenger_general_and_nationality(self):
        general = self._add_default(
            first_name="  Mary   Jane ",
            last_name="O'Connor-Smith",
            passport_number=" ab1234cd ",
        )
        self.assertTrue(general["success"])
        cp1 = general["co_passenger"]
        self.assertEqual(cp1["passenger_id"], "CP-0001")
        self.assertEqual(cp1["first_name"], "Mary Jane")
        self.assertEqual(cp1["last_name"], "O'Connor-Smith")
        self.assertEqual(cp1["passport_number"], "AB1234CD")
        self.assertIsNone(cp1["nationality"])

        with_nat = self._add_default(
            first_name="Luca",
            last_name="Rossi",
            date_of_birth="03-09-1995",
            passport_number="ab1234567",
            nationality="  italian  ",
        )
        self.assertTrue(with_nat["success"])
        cp2 = with_nat["co_passenger"]
        self.assertEqual(cp2["passenger_id"], "CP-0002")
        self.assertEqual(cp2["passport_number"], "AB1234567")
        self.assertEqual(cp2["nationality"], "IT")

    # Boundary value - 8 co-passengers allowed, 9th rejected on the same account
    def test_bva_max_co_passengers_limit(self):
        names = ["Alex", "Ben", "Cara", "Dan", "Eva", "Finn", "Gina", "Hugo"]
        for i, name in enumerate(names, start=1):
            res = self._add_default(
                first_name=name,
                last_name="Tester",
                date_of_birth=f"{i:02d}-01-1995",
                passport_number=f"10000000{i}",
            )
            self.assertTrue(res["success"])

        ninth = self._add_default(
            first_name="Ivy",
            last_name="Tester",
            date_of_birth="09-01-1995",
            passport_number="100000009",
        )
        self.assertFalse(ninth["success"])
        self.assertIn("at most 8", ninth["error"].lower())

    # Equivalence partitioning - blank names, digits and bad symbols fail
    def test_ep_add_invalid_names_rejected(self):
        for bad_name in ["", "   ", None]:
            with self.subTest(blank_name=bad_name):
                res_first = self._add_default(first_name=bad_name)
                res_last = self._add_default(last_name=bad_name)
                self.assertFalse(res_first["success"])
                self.assertIn("first name is required", res_first["error"].lower())
                self.assertFalse(res_last["success"])
                self.assertIn("last name is required", res_last["error"].lower())

        for bad_name in ["Alice2", "Alice_Smith", "-Alice", "Alice-", "Alice--Bob", "Alice!"]:
            with self.subTest(invalid_name=bad_name):
                res_first = self._add_default(first_name=bad_name)
                res_last = self._add_default(last_name=bad_name)
                self.assertFalse(res_first["success"])
                self.assertIn("may only contain", res_first["error"].lower())
                self.assertFalse(res_last["success"])
                self.assertIn("may only contain", res_last["error"].lower())

    # Boundary value - newborn today passes, tomorrow fails; age 120 passes, age 121 fails
    def test_bva_dob_newborn_and_max_age_boundaries(self):
        cases = [
            ("21-12-2026", True, "100000001", "Baby"),      # born today (age 0)
            ("22-12-2026", False, "100000002", "Future"),   # tomorrow (future)
            ("22-12-1905", True, "100000003", "Elder"),     # still 120 today
            ("21-12-1905", False, "100000004", "TooOld"),   # turns 121 today
        ]
        for dob, expected, passport, first in cases:
            with self.subTest(dob=dob):
                result = self._add_default(
                    first_name=first,
                    date_of_birth=dob,
                    passport_number=passport,
                )
                self.assertEqual(result["success"], expected)

    # Equivalence partitioning - accepts date/datetime objects, rejects bad DOB strings
    def test_ep_add_invalid_dobs_and_date_objects(self):
        res_date = self._add_default(
            first_name="Liam",
            date_of_birth=date(2000, 3, 15),
            passport_number="200000001",
        )
        res_dt = self._add_default(
            first_name="Noah",
            date_of_birth=datetime(2001, 4, 20, 9, 30),
            passport_number="200000002",
        )
        self.assertTrue(res_date["success"])
        self.assertEqual(res_date["co_passenger"]["date_of_birth"], "15-03-2000")
        self.assertTrue(res_dt["success"])
        self.assertEqual(res_dt["co_passenger"]["date_of_birth"], "20-04-2001")

        for bad_dob in ["2000-03-15", "15/03/2000", "30-02-2000", "", None]:
            with self.subTest(dob=bad_dob):
                result = self._add_default(
                    first_name="Owen",
                    date_of_birth=bad_dob,
                    passport_number="200000003",
                )
                self.assertFalse(result["success"])

    # Boundary value - general passport length at 5 (fail), 6 (pass), 12 (pass) and 13 (fail)
    def test_bva_general_passport_length(self):
        cases = [
            ("AB123", False, "LenFive"),           # 5 chars
            ("AB1234", True, "LenSix"),            # 6 chars
            ("AB1234567890", True, "LenTwelve"),   # 12 chars
            ("AB12345678901", False, "LenThirteen"),  # 13 chars
        ]
        for passport, expected, first in cases:
            with self.subTest(length=len(passport)):
                result = self._add_default(first_name=first, passport_number=passport)
                self.assertEqual(result["success"], expected)

    # Equivalence partitioning - blank, bad chars and wrong nationality formats fail
    def test_ep_add_invalid_passports_and_nationality(self):
        for bad_passport in ["", "   ", None]:
            with self.subTest(blank_passport=bad_passport):
                res = self._add_default(passport_number=bad_passport)
                self.assertFalse(res["success"])
                self.assertIn("required", res["error"].lower())

        bad_chars = self._add_default(passport_number="AB-1234")
        self.assertFalse(bad_chars["success"])
        self.assertIn("6 to 12", bad_chars["error"].lower())

        bad_nat = self._add_default(passport_number="123456789", nationality="ZZ")
        self.assertFalse(bad_nat["success"])
        self.assertIn("unsupported nationality", bad_nat["error"].lower())

        bad_gb = self._add_default(passport_number="AB123456", nationality="GB")
        self.assertFalse(bad_gb["success"])
        self.assertIn("invalid passport number format for gb", bad_gb["error"].lower())

    # Equivalence partitioning - blocks duplicate passport or name+DOB, isolates other users
    def test_ep_add_duplicates_rejected_and_users_isolated(self):
        self.assertTrue(self._add_default()["success"])

        dup_passport = self._add_default(
            first_name="Different",
            last_name="Person",
            date_of_birth="01-01-1990",
            passport_number="  ab123456  ",
        )
        self.assertFalse(dup_passport["success"])
        self.assertIn("passport number is already saved", dup_passport["error"].lower())

        dup_identity = self._add_default(
            first_name="  emma ",
            last_name="JOHNSON",
            date_of_birth="14-05-1998",
            passport_number="CD987654",
        )
        self.assertFalse(dup_identity["success"])
        self.assertIn("same name and date of birth", dup_identity["error"].lower())

        other_user = self._add_default(user_id="USR-0002")
        self.assertTrue(other_user["success"])
        self.assertEqual(other_user["co_passenger"]["passenger_id"], "CP-0001")

    # Equivalence partitioning - valid partial edit keeps other fields and allows keeping own details
    def test_ep_edit_valid_partial_and_own_details_kept(self):
        cp_id = self._add_default()["co_passenger"]["passenger_id"]

        partial = self.service.edit_co_passenger(
            "USR-0001", cp_id, first_name="  Emilia  ", today=self.today
        )
        self.assertTrue(partial["success"])
        self.assertEqual(partial["co_passenger"]["first_name"], "Emilia")
        self.assertEqual(partial["co_passenger"]["last_name"], "Johnson")
        self.assertEqual(partial["co_passenger"]["passport_number"], "AB123456")

        keep_own = self.service.edit_co_passenger(
            "USR-0001",
            cp_id,
            first_name="emilia",
            last_name="johnson",
            date_of_birth="14-05-1998",
            passport_number="ab123456",
            today=self.today,
        )
        self.assertTrue(keep_own["success"])

    # Equivalence partitioning - adding or changing nationality rechecks the existing passport number
    def test_ep_edit_nationality_revalidates_existing_passport(self):
        cp1_id = self._add_default(passport_number="123456789")["co_passenger"]["passenger_id"]
        ok = self.service.edit_co_passenger("USR-0001", cp1_id, nationality="GB")
        self.assertTrue(ok["success"])
        self.assertEqual(ok["co_passenger"]["nationality"], "GB")

        bad_update = self.service.edit_co_passenger("USR-0001", cp1_id, passport_number="AB1234")
        self.assertFalse(bad_update["success"])
        self.assertIn("invalid passport number format for gb", bad_update["error"].lower())

        cp2_id = self._add_default(
            first_name="Noah",
            date_of_birth="01-02-1990",
            passport_number="AB1234",
        )["co_passenger"]["passenger_id"]
        fail_nat = self.service.edit_co_passenger("USR-0001", cp2_id, nationality="GB")
        self.assertFalse(fail_nat["success"])
        self.assertIn("invalid passport number format for gb", fail_nat["error"].lower())

    # Equivalence partitioning - edit rejects missing IDs, empty update, bad fields and duplicates
    def test_ep_edit_validation_and_duplicate_errors(self):
        cp1_id = self._add_default()["co_passenger"]["passenger_id"]
        self._add_default(
            first_name="Lucas",
            last_name="Brown",
            date_of_birth="10-10-1992",
            passport_number="CD654321",
        )

        self.assertFalse(self.service.edit_co_passenger("", cp1_id, first_name="Mia")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", "", first_name="Mia")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1_id)["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", "CP-9999", first_name="Mia")["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0002", cp1_id, first_name="Mia")["success"])

        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1_id, first_name=123)["success"])
        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1_id, last_name="Bad!")["success"])
        self.assertFalse(
            self.service.edit_co_passenger("USR-0001", cp1_id, date_of_birth="30-02-2000", today=self.today)["success"]
        )
        self.assertFalse(self.service.edit_co_passenger("USR-0001", cp1_id, passport_number="123")["success"])

        dup = self.service.edit_co_passenger("USR-0001", cp1_id, passport_number="CD654321")
        self.assertFalse(dup["success"])
        self.assertIn("already saved", dup["error"].lower())

        # Failed edit must leave the saved record untouched
        saved = self.service.get_co_passengers("USR-0001")["co_passengers"][0]
        self.assertEqual(saved["first_name"], "Emma")
        self.assertEqual(saved["passport_number"], "AB123456")

    # Equivalence partitioning - removes matching passenger and blocks removing other users' records
    def test_ep_remove_co_passenger_and_user_isolation(self):
        cp_id = self._add_default()["co_passenger"]["passenger_id"]

        self.assertFalse(self.service.remove_co_passenger("", cp_id)["success"])
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "")["success"])
        self.assertFalse(self.service.remove_co_passenger("USR-0002", cp_id)["success"])
        self.assertFalse(self.service.remove_co_passenger("USR-0001", "CP-9999")["success"])

        removed = self.service.remove_co_passenger("USR-0001", f" {cp_id} ")
        self.assertTrue(removed["success"])
        self.assertEqual(removed["removed"]["passenger_id"], cp_id)
        self.assertEqual(self.service.get_co_passengers("USR-0001")["co_passengers"], [])

    # Equivalence partitioning - broken JSON or wrong store shape fails safely across all methods
    def test_ep_invalid_json_store_rejected(self):
        for contents, keyword in [
            ("{not valid json", "invalid json"),
            ("[]", "format is invalid"),
            (json.dumps({"USR-0001": {}}), "format is invalid"),
        ]:
            with open(self.store_path, "w", encoding="utf-8") as file:
                file.write(contents)

            calls = [
                self.service.get_co_passengers("USR-0001"),
                self._add_default(),
                self.service.edit_co_passenger("USR-0001", "CP-0001", first_name="Mia"),
                self.service.remove_co_passenger("USR-0001", "CP-0001"),
            ]
            for res in calls:
                with self.subTest(contents=contents):
                    self.assertFalse(res["success"])
                    self.assertIn(keyword, res["error"].lower())


if __name__ == "__main__":
    unittest.main()