# Story #3 (update_profile) - white-box branch coverage tests

import json
import os
import tempfile
import unittest
from datetime import date

from models.user import User
from services.auth_service import AuthService


class TestUpdateProfileBranches(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "users.json")
        self.auth = AuthService(store_path=self.store_path)
        self.today = date(2026, 12, 21)

        alice = User("", "Alice", "Smith", "alice@example.com", "")
        bob = User("", "Bob", "Brown", "bob@example.com", "")
        self.alice_id = self.auth.register_user(
            alice, "Pass1234", "15-06-2005", today=self.today
        )["user"]["user_id"]
        self.bob_id = self.auth.register_user(
            bob, "Pass1234", "20-08-2004", today=self.today
        )["user"]["user_id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_users(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _save_users(self, users):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)

    # Branch coverage - hits non-string user_id, blank user_id and no-fields check
    def test_branch_user_id_and_no_fields(self):
        self.assertFalse(self.auth.update_profile(123, first_name="Alicia")["success"])
        self.assertFalse(self.auth.update_profile("   ", first_name="Alicia")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id)["success"])

    # Branch coverage - hits missing file, JSONDecodeError and ValueError branches
    def test_branch_store_load_errors(self):
        os.remove(self.store_path)
        self.assertFalse(self.auth.update_profile(self.alice_id, first_name="Alicia")["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{bad json")
        self.assertFalse(self.auth.update_profile(self.alice_id, first_name="Alicia")["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write('{"not": "a list"}')
        self.assertFalse(self.auth.update_profile(self.alice_id, first_name="Alicia")["success"])

    # Branch coverage - skips bad rows and non-string IDs when searching for user
    def test_branch_skips_bad_rows_and_non_matching_ids(self):
        users = self._load_users()
        self._save_users(["bad-row", {"user_id": 999}] + users)

        self.assertTrue(self.auth.update_profile(self.alice_id, first_name="Alicia")["success"])
        self.assertFalse(self.auth.update_profile("USR-9999", first_name="Ghost")["success"])

    # Branch coverage - hits non-string and blank checks for first and last name
    def test_branch_first_and_last_name_validation(self):
        self.assertFalse(self.auth.update_profile(self.alice_id, first_name=123)["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, first_name="   ")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, last_name=123)["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, last_name="   ")["success"])

    # Branch coverage - hits email type, regex, '..', '.@' and duplicate loop branches
    def test_branch_email_validation_and_duplicate_loop(self):
        self.assertFalse(self.auth.update_profile(self.alice_id, email=123)["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, email="invalid")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, email="a..b@example.com")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, email="a.@example.com")["success"])

        users = self._load_users()
        self._save_users(["bad-row", users[0], {"user_id": "USR-0003", "email": 123}, users[1]])

        self.assertTrue(self.auth.update_profile(self.alice_id, email="alice@example.com")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, email="bob@example.com")["success"])

    # Branch coverage - hits non-string phone, bad format, too short and too long
    def test_branch_phone_validation(self):
        self.assertFalse(self.auth.update_profile(self.alice_id, phone_number=1234567890)["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, phone_number="07700abc123")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, phone_number="012345678")["success"])
        self.assertFalse(self.auth.update_profile(self.alice_id, phone_number="0123456789012345")["success"])

    # Branch coverage - hits both True and False for all 4 field-saving checks
    def test_branch_save_each_optional_field_individually(self):
        self.assertTrue(self.auth.update_profile(self.alice_id, first_name="Alicia")["success"])
        self.assertTrue(self.auth.update_profile(self.alice_id, last_name="Jones")["success"])
        self.assertTrue(self.auth.update_profile(self.alice_id, email="alicia@example.com")["success"])
        self.assertTrue(self.auth.update_profile(self.alice_id, phone_number="07700900123")["success"])


if __name__ == "__main__":
    unittest.main()