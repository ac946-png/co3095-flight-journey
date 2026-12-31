# Story #1 (register_user) - white-box branch coverage tests

import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestRegisterUserBranches(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _register(
            self,
            first_name="Alice",
            last_name="Smith",
            email="alice@example.com",
            password="Pass1234",
            dob="15-06-2005",
            today="DEFAULT",
            user_id="",
    ):
        user = User(user_id=user_id, first_name=first_name, last_name=last_name, email=email, password_hash="")
        actual_today = self.today if today == "DEFAULT" else today
        return self.auth.register_user(user, password, dob, today=actual_today)

    # Branch coverage - hits non-string and blank name checks
    def test_branch_name_validation(self):
        self.assertFalse(self._register(first_name=None)["success"])
        self.assertFalse(self._register(first_name="   ")["success"])
        self.assertFalse(self._register(last_name=None)["success"])
        self.assertFalse(self._register(last_name="   ")["success"])

    # Branch coverage - hits non-string, regex, '..', and '.@' email checks
    def test_branch_email_validation(self):
        self.assertFalse(self._register(email=None)["success"])
        self.assertFalse(self._register(email="invalid-email")["success"])
        self.assertFalse(self._register(email="a..b@example.com")["success"])
        self.assertFalse(self._register(email="a.@example.com")["success"])

    # Branch coverage - hits bad type, too short, no uppercase and no digit
    def test_branch_password_validation(self):
        self.assertFalse(self._register(password=12345678)["success"])
        self.assertFalse(self._register(password="Pass1")["success"])
        self.assertFalse(self._register(password="password1")["success"])
        self.assertFalse(self._register(password="Password")["success"])

    # Branch coverage - hits bad DOB type, regex, fake date, future and under 16
    def test_branch_dob_and_age_validation(self):
        self.assertFalse(self._register(dob=20050615)["success"])
        self.assertFalse(self._register(dob="2005-06-15")["success"])
        self.assertFalse(self._register(dob="31-02-2000")["success"])
        self.assertFalse(self._register(dob="22-12-2026")["success"])
        self.assertFalse(self._register(dob="22-12-2010")["success"])

    # Branch coverage - covers birthday later this year vs already passed
    def test_branch_birthday_not_yet_reached_and_passed(self):
        self.assertTrue(self._register(email="later@example.com", dob="22-12-2005")["success"])
        self.assertTrue(self._register(email="passed@example.com", dob="15-06-2005")["success"])

    # Branch coverage - hits JSONDecodeError and ValueError when reading users.json
    def test_branch_store_load_errors(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad json")
        self.assertFalse(self._register()["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write('{"not": "a list"}')
        self.assertFalse(self._register()["success"])

    # Branch coverage - skips bad rows, avoids ID clashes, catches duplicates and tests today=None
    def test_branch_existing_records_id_collision_and_default_today(self):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(["not-a-dict", {"user_id": "USR-0003", "email": 123}], file)

        created = self._register(email="alice@example.com", dob="01-01-2000", today=None, user_id="")
        self.assertTrue(created["success"])
        self.assertEqual(created["user"]["user_id"], "USR-0004")

        duplicate = self._register(email="ALICE@example.com", dob="01-01-2000", today=None)
        self.assertFalse(duplicate["success"])

    # Branch coverage - skips auto ID generation when user_id is already set
    def test_branch_explicit_user_id(self):
        created = self._register(email="custom@example.com", user_id="USR-9000")
        self.assertTrue(created["success"])
        self.assertEqual(created["user"]["user_id"], "USR-9000")


if __name__ == "__main__":
    unittest.main()