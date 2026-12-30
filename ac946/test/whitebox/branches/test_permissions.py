# Story #47 (permissions) - white-box branch coverage tests

import unittest

from models.user import User
from services.permission_service import PermissionService


def _make_user(role="customer", user_id="USR-0001"):
    return User(
        user_id=user_id,
        first_name="Alice",
        last_name="Smith",
        email="alice@example.com",
        password_hash="hashed",
        role=role,
    )


class TestPermissionsBranches(unittest.TestCase):
    def setUp(self):
        self.service = PermissionService()
        self.customer = _make_user(role="customer", user_id="USR-0001")
        self.admin = _make_user(role="admin", user_id="USR-0002")

    # Branch coverage - hits User, empty dict, non-str role dict, valid dict and other type
    def test_branch_extract_user(self):
        self.assertIs(self.service._extract_user(self.admin), self.admin)
        self.assertIsNone(self.service._extract_user({}))
        non_str_role = self.service._extract_user({"user_id": "U1", "role": 123})
        self.assertEqual(non_str_role.role, "")
        valid_dict = self.service._extract_user({"user_id": "U2", "role": "admin"})
        self.assertEqual(valid_dict.role, "admin")
        self.assertIsNone(self.service._extract_user("not-a-user"))

    # Branch coverage - hits str and non-str branches in _normalize_role
    def test_branch_normalize_role(self):
        self.assertEqual(self.service._normalize_role("  ADMIN "), "admin")
        self.assertEqual(self.service._normalize_role(123), "")

    # Branch coverage - hits all 5 return branches in check_permission
    def test_branch_check_permission(self):
        self.assertFalse(self.service.check_permission(None, "create_booking")["success"])
        self.assertFalse(self.service.check_permission(self.admin, 123)["success"])
        self.assertFalse(self.service.check_permission(_make_user("guest"), "create_booking")["success"])
        self.assertFalse(self.service.check_permission(self.customer, "manage_users")["success"])
        self.assertTrue(self.service.check_permission(self.admin, "manage_users")["success"])

    # Branch coverage - hits logged-out, non-admin and admin branches in require_admin and menu helper
    def test_branch_require_admin_and_can_access(self):
        self.assertFalse(self.service.require_admin(None)["success"])
        self.assertFalse(self.service.require_admin(self.customer)["success"])
        self.assertTrue(self.service.require_admin(self.admin)["success"])
        self.assertFalse(self.service.can_access_admin_menu(self.customer))
        self.assertTrue(self.service.can_access_admin_menu(self.admin))

    # Branch coverage - hits non-admin, non-str option, invalid option and valid option branches
    def test_branch_check_admin_menu_option(self):
        self.assertFalse(self.service.check_admin_menu_option(self.customer, "1")["success"])
        self.assertFalse(self.service.check_admin_menu_option(self.admin, 1)["success"])
        self.assertFalse(self.service.check_admin_menu_option(self.admin, "99")["success"])
        self.assertTrue(self.service.check_admin_menu_option(self.admin, "1")["success"])

    # Branch coverage - hits denied actor, invalid target, invalid role and valid update branches
    def test_branch_change_user_role(self):
        self.assertFalse(self.service.change_user_role(self.customer, self.customer, "admin")["success"])
        self.assertFalse(self.service.change_user_role(self.admin, {}, "admin")["success"])
        self.assertFalse(self.service.change_user_role(self.admin, self.customer, "owner")["success"])
        self.assertTrue(self.service.change_user_role(self.admin, self.customer, "admin")["success"])


if __name__ == "__main__":
    unittest.main()