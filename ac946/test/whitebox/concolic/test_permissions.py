# Story #47 (permissions) - concolic tests (start with seeds, then flip one check at a time)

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


class TestPermissionsConcolic(unittest.TestCase):
    def setUp(self):
        self.service = PermissionService()
        self.customer = _make_user(role="customer", user_id="USR-0001")
        self.admin = _make_user(role="admin", user_id="USR-0002")

    # Concolic C0 - starting valid input for check_permission
    def test_c0_check_permission_concrete_seed(self):
        res = self.service.check_permission(self.admin, "manage_users")
        self.assertTrue(res["success"])
        self.assertEqual(res["role"], "admin")

    # Concolic C1 - changes user role to customer to flip has_permission check
    def test_c1_check_permission_flip_permission_denied(self):
        res = self.service.check_permission(self.customer, "manage_users")
        self.assertFalse(res["success"])
        self.assertIn("missing 'manage_users'", res["error"].lower())

    # Concolic C2 - changes user role to guest to flip VALID_ROLES check
    def test_c2_check_permission_flip_valid_role(self):
        res = self.service.check_permission(_make_user("guest"), "manage_users")
        self.assertFalse(res["success"])
        self.assertIn("unrecognised user role", res["error"].lower())

    # Concolic C3 - blanks permission to flip required action check
    def test_c3_check_permission_flip_blank_permission(self):
        res = self.service.check_permission(self.admin, "")
        self.assertFalse(res["success"])
        self.assertIn("required", res["error"].lower())

    # Concolic C4 - sets user to None to flip logged-in check
    def test_c4_check_permission_flip_logged_out(self):
        res = self.service.check_permission(None, "manage_users")
        self.assertFalse(res["success"])
        self.assertIn("logged in", res["error"].lower())

    # Concolic C5 - starting valid input for require_admin
    def test_c5_require_admin_concrete_seed(self):
        res = self.service.require_admin(self.admin)
        self.assertTrue(res["success"])

    # Concolic C6 - flips user to customer to fail is_admin check
    def test_c6_require_admin_flip_non_admin(self):
        res = self.service.require_admin(self.customer)
        self.assertFalse(res["success"])
        self.assertIn("admin role required", res["error"].lower())

    # Concolic C7 - flips user to None to fail logged-in check
    def test_c7_require_admin_flip_logged_out(self):
        res = self.service.require_admin(None)
        self.assertFalse(res["success"])
        self.assertIn("logged in", res["error"].lower())

    # Concolic C8 - starting valid input for check_admin_menu_option
    def test_c8_menu_option_concrete_seed(self):
        res = self.service.check_admin_menu_option(self.admin, "1")
        self.assertTrue(res["success"])

    # Concolic C9 - changes option to 99 to flip valid menu option check
    def test_c9_menu_option_flip_invalid_option(self):
        res = self.service.check_admin_menu_option(self.admin, "99")
        self.assertFalse(res["success"])
        self.assertIn("invalid admin menu option", res["error"].lower())

    # Concolic C10 - changes user to customer to flip admin role check
    def test_c10_menu_option_flip_non_admin(self):
        res = self.service.check_admin_menu_option(self.customer, "1")
        self.assertFalse(res["success"])
        self.assertIn("admin role required", res["error"].lower())

    # Concolic C11 - starting valid input for change_user_role
    def test_c11_change_role_concrete_seed(self):
        res = self.service.change_user_role(self.admin, self.customer, "admin")
        self.assertTrue(res["success"])
        self.assertEqual(self.customer.role, "admin")

    # Concolic C12 - changes new_role to owner to flip VALID_ROLES check
    def test_c12_change_role_flip_invalid_role(self):
        res = self.service.change_user_role(self.admin, self.customer, "owner")
        self.assertFalse(res["success"])
        self.assertIn("invalid role", res["error"].lower())

    # Concolic C13 - changes target_user to None to flip isinstance(User) check
    def test_c13_change_role_flip_invalid_target(self):
        res = self.service.change_user_role(self.admin, None, "admin")
        self.assertFalse(res["success"])
        self.assertIn("valid target user", res["error"].lower())

    # Concolic C14 - changes actor to customer to flip manage_users permission check
    def test_c14_change_role_flip_actor_denied(self):
        res = self.service.change_user_role(self.customer, self.customer, "admin")
        self.assertFalse(res["success"])
        self.assertIn("access denied", res["error"].lower())


if __name__ == "__main__":
    unittest.main()