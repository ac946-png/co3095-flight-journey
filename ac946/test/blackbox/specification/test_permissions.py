# Story #47 (permissions) - black-box specification tests

import unittest

from models.user import User
from services.permission_service import ADMIN_MENU_PERMISSIONS, PermissionService


def _make_user(role="customer", user_id="USR-0001"):
    return User(
        user_id=user_id,
        first_name="Alice",
        last_name="Smith",
        email="alice@example.com",
        password_hash="hashed",
        role=role,
    )


class TestPermissionsSpecification(unittest.TestCase):
    def setUp(self):
        self.service = PermissionService()
        self.customer = _make_user(role="customer", user_id="USR-0001")
        self.staff = _make_user(role="staff", user_id="USR-0002")
        self.admin = _make_user(role="admin", user_id="USR-0003")

    # Equivalence partitioning - default role and role helper methods
    def test_ep_user_default_role_and_helpers(self):
        default_user = User("USR-0010", "Bob", "Jones", "bob@example.com", "hashed")
        spaced_admin = _make_user(role=" ADMIN ")

        self.assertEqual(default_user.role, "customer")
        self.assertTrue(default_user.is_customer())
        self.assertFalse(default_user.is_admin())
        self.assertTrue(spaced_admin.is_admin())
        self.assertFalse(spaced_admin.is_customer())
        self.assertFalse(self.staff.is_admin())
        self.assertFalse(self.staff.is_customer())

    # Equivalence partitioning - customer allowed actions pass and admin actions fail
    def test_ep_check_permission_customer_vs_staff_vs_admin(self):
        customer_allowed = ["create_booking", "view_booking", "cancel_booking"]
        admin_only = [
            "manage_flights",
            "manage_users",
            "manage_promos",
            "view_all_bookings",
            "view_reports",
        ]

        for perm in customer_allowed:
            with self.subTest(role="customer", allowed=perm):
                res = self.service.check_permission(self.customer, perm)
                self.assertTrue(res["success"])
                self.assertEqual(res["role"], "customer")

        for perm in admin_only:
            with self.subTest(role="customer", denied=perm):
                res = self.service.check_permission(self.customer, perm)
                self.assertFalse(res["success"])
                self.assertIn("access denied", res["error"].lower())

            with self.subTest(role="admin", allowed=perm):
                res = self.service.check_permission(self.admin, perm)
                self.assertTrue(res["success"])
                self.assertEqual(res["role"], "admin")

        self.assertTrue(self.service.check_permission(self.staff, "manage_flights")["success"])
        for perm in ["manage_users", "manage_promos", "view_all_bookings", "view_reports"]:
            with self.subTest(role="staff", denied=perm):
                self.assertFalse(self.service.check_permission(self.staff, perm)["success"])

    # Equivalence partitioning - logged-out, blank permission, unknown role and unknown action fail
    def test_ep_check_permission_rejects_invalid_inputs(self):
        logged_out = self.service.check_permission(None, "create_booking")
        self.assertFalse(logged_out["success"])
        self.assertIn("logged in", logged_out["error"].lower())

        for bad_perm in ["", "   ", None]:
            with self.subTest(permission=bad_perm):
                res = self.service.check_permission(self.admin, bad_perm)
                self.assertFalse(res["success"])
                self.assertIn("required", res["error"].lower())

        for bad_role in ["guest", "superadmin", "", None]:
            with self.subTest(role=bad_role):
                res = self.service.check_permission(_make_user(role=bad_role), "create_booking")
                self.assertFalse(res["success"])
                self.assertIn("unrecognised user role", res["error"].lower())

        unknown_perm = self.service.check_permission(self.admin, "delete_everything")
        self.assertFalse(unknown_perm["success"])
        self.assertIn("missing", unknown_perm["error"].lower())

    # Equivalence partitioning - accepts valid user dicts and rejects empty or non-user values
    def test_ep_check_permission_user_dicts_and_bad_types(self):
        ok = self.service.check_permission(
            {"user_id": "U1", "role": "  ADMIN "}, " MANAGE_USERS "
        )
        self.assertTrue(ok["success"])
        self.assertEqual(ok["role"], "admin")

        for bad_user in [{}, {"user_id": "U2"}, {"user_id": "U3", "role": 123}, "not-a-user", 42]:
            with self.subTest(user=bad_user):
                res = self.service.check_permission(bad_user, "create_booking")
                self.assertFalse(res["success"])

    # Equivalence partitioning - require_admin and can_access_admin_menu allow admin only
    def test_ep_require_admin_and_can_access_admin_menu(self):
        for blocked in [None, self.customer, self.staff, _make_user(role="guest"), {}]:
            with self.subTest(blocked=blocked):
                res = self.service.require_admin(blocked)
                self.assertFalse(res["success"])
                self.assertFalse(self.service.can_access_admin_menu(blocked))

        for allowed in [
            self.admin,
            _make_user(role=" Admin "),
            {"user_id": "U1", "role": "admin"},
        ]:
            with self.subTest(allowed=allowed):
                res = self.service.require_admin(allowed)
                self.assertTrue(res["success"])
                self.assertEqual(res["role"], "admin")
                self.assertTrue(self.service.can_access_admin_menu(allowed))

    # Equivalence partitioning - check_admin_menu_option checks role and menu option 1..5
    def test_ep_check_admin_menu_option_valid_and_invalid(self):
        for option in ADMIN_MENU_PERMISSIONS:
            with self.subTest(option=option):
                self.assertFalse(self.service.check_admin_menu_option(None, option)["success"])
                self.assertFalse(self.service.check_admin_menu_option(self.customer, option)["success"])
                self.assertFalse(self.service.check_admin_menu_option(self.staff, option)["success"])
                ok = self.service.check_admin_menu_option(self.admin, f" {option} ")
                self.assertTrue(ok["success"])
                self.assertEqual(ok["role"], "admin")

        for bad_option in ["0", "6", "99", "", "   ", None]:
            with self.subTest(bad_option=bad_option):
                res = self.service.check_admin_menu_option(self.admin, bad_option)
                self.assertFalse(res["success"])
                self.assertIn("invalid admin menu option", res["error"].lower())

        non_admin_bad = self.service.check_admin_menu_option(self.customer, "99")
        self.assertFalse(non_admin_bad["success"])
        self.assertIn("admin role required", non_admin_bad["error"].lower())

    # Equivalence partitioning - change_user_role is admin-only and validates target and new role
    def test_ep_change_user_role_valid_and_invalid(self):
        for actor in [None, self.customer, self.staff]:
            with self.subTest(actor=actor):
                denied = self.service.change_user_role(actor, self.customer, "admin")
                self.assertFalse(denied["success"])
                self.assertEqual(self.customer.role, "customer")

        for bad_target in [None, {}, "USR-0001"]:
            with self.subTest(target=bad_target):
                res = self.service.change_user_role(self.admin, bad_target, "admin")
                self.assertFalse(res["success"])
                self.assertIn("valid target user", res["error"].lower())

        for bad_role in ["owner", "superadmin", "", "   ", None]:
            with self.subTest(new_role=bad_role):
                res = self.service.change_user_role(self.admin, self.customer, bad_role)
                self.assertFalse(res["success"])
                self.assertIn("invalid role", res["error"].lower())
                self.assertEqual(self.customer.role, "customer")

        promoted = self.service.change_user_role(self.admin, self.customer, " ADMIN ")
        self.assertTrue(promoted["success"])
        self.assertEqual(promoted["role"], "admin")
        self.assertEqual(self.customer.role, "admin")
        self.assertTrue(self.customer.is_admin())


if __name__ == "__main__":
    unittest.main()