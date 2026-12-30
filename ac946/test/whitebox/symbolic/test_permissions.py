# Story #47 (permissions) - symbolic execution path tests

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


class TestPermissionsSymbolic(unittest.TestCase):
    def setUp(self):
        self.service = PermissionService()
        self.customer = _make_user(role="customer", user_id="USR-0001")
        self.admin = _make_user(role="admin", user_id="USR-0002")

    # Symbolic (Path 1) - check_permission with no logged-in user
    def test_path_p1_check_permission_logged_out(self):
        res = self.service.check_permission(None, "create_booking")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "You must be logged in to perform this action.")

    # Symbolic (Path 2) - check_permission with blank permission
    def test_path_p2_check_permission_blank_action(self):
        res = self.service.check_permission(self.admin, "")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Permission name is required.")

    # Symbolic (Path 3) - check_permission with unrecognised user role
    def test_path_p3_check_permission_unknown_role(self):
        res = self.service.check_permission(_make_user("guest"), "create_booking")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Access denied: unrecognised user role.")

    # Symbolic (Path 4) - check_permission with valid role missing requested permission
    def test_path_p4_check_permission_denied(self):
        res = self.service.check_permission(self.customer, "manage_users")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Access denied: missing 'manage_users' permission.")

    # Symbolic (Path 5) - check_permission succeeds
    def test_path_p5_check_permission_allowed(self):
        res = self.service.check_permission(self.admin, "manage_users")
        self.assertTrue(res["success"])
        self.assertEqual(res["role"], "admin")

    # Symbolic (Path 6) - require_admin with no logged-in user
    def test_path_p6_require_admin_logged_out(self):
        res = self.service.require_admin(None)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "You must be logged in to access admin features.")

    # Symbolic (Path 7) - require_admin with non-admin user
    def test_path_p7_require_admin_non_admin(self):
        res = self.service.require_admin(self.customer)
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Access denied: admin role required.")

    # Symbolic (Path 8) - require_admin succeeds for admin
    def test_path_p8_require_admin_success(self):
        res = self.service.require_admin(self.admin)
        self.assertTrue(res["success"])
        self.assertEqual(res["role"], "admin")

    # Symbolic (Path 9) - check_admin_menu_option fails when user is not admin
    def test_path_p9_menu_option_non_admin(self):
        res = self.service.check_admin_menu_option(self.customer, "1")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Access denied: admin role required.")

    # Symbolic (Path 10) - check_admin_menu_option fails for invalid menu option
    def test_path_p10_menu_option_invalid(self):
        res = self.service.check_admin_menu_option(self.admin, "99")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "Invalid admin menu option.")

    # Symbolic (Path 11) - check_admin_menu_option succeeds for admin and valid option
    def test_path_p11_menu_option_success(self):
        res = self.service.check_admin_menu_option(self.admin, "1")
        self.assertTrue(res["success"])
        self.assertEqual(res["role"], "admin")

    # Symbolic (Path 12) - change_user_role denied for non-admin actor
    def test_path_p12_change_role_actor_denied(self):
        res = self.service.change_user_role(self.customer, self.customer, "admin")
        self.assertFalse(res["success"])
        self.assertIn("access denied", res["error"].lower())

    # Symbolic (Path 13) - change_user_role fails for non-User target
    def test_path_p13_change_role_invalid_target(self):
        res = self.service.change_user_role(self.admin, None, "admin")
        self.assertFalse(res["success"])
        self.assertEqual(res["error"], "A valid target user is required.")

    # Symbolic (Path 14) - change_user_role fails for unsupported new_role
    def test_path_p14_change_role_invalid_role(self):
        res = self.service.change_user_role(self.admin, self.customer, "owner")
        self.assertFalse(res["success"])
        self.assertIn("invalid role", res["error"].lower())

    # Symbolic (Path 15) - change_user_role updates target user's role cleanly
    def test_path_p15_change_role_success(self):
        res = self.service.change_user_role(self.admin, self.customer, "admin")
        self.assertTrue(res["success"])
        self.assertEqual(self.customer.role, "admin")


if __name__ == "__main__":
    unittest.main()