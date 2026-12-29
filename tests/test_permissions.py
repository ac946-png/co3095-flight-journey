import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from frontend.cli import FlightJourneyCLI
from models.user import User
from services.journey_service import JourneyService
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


class TestUserRoles(unittest.TestCase):
    def test_default_role_is_customer_and_role_helpers(self):
        customer = User("USR-0001", "Alice", "Smith", "alice@example.com", "hashed")
        admin = _make_user(role=" ADMIN ")
        staff = _make_user(role="staff")

        self.assertEqual(customer.role, "customer")
        self.assertTrue(customer.is_customer())
        self.assertFalse(customer.is_admin())
        self.assertTrue(admin.is_admin())
        self.assertFalse(admin.is_customer())
        self.assertFalse(staff.is_admin())
        self.assertFalse(staff.is_customer())

    def test_customer_permissions_block_admin_actions(self):
        customer = _make_user(role="customer")

        for allowed in ["create_booking", "view_booking", "cancel_booking"]:
            with self.subTest(allowed=allowed):
                self.assertTrue(customer.has_permission(allowed))

        for blocked in [
            "manage_flights",
            "manage_users",
            "manage_promos",
            "view_all_bookings",
            "view_reports",
            "delete_everything",
        ]:
            with self.subTest(blocked=blocked):
                self.assertFalse(customer.has_permission(blocked))

    def test_admin_permissions_allow_all_actions_and_staff_keeps_manage_flights(self):
        admin = _make_user(role="admin")
        staff = _make_user(role="staff")

        for perm in [
            "create_booking",
            "view_booking",
            "cancel_booking",
            "manage_flights",
            "manage_users",
            "manage_promos",
            "view_all_bookings",
            "view_reports",
        ]:
            with self.subTest(admin_perm=perm):
                self.assertTrue(admin.has_permission(perm))
        self.assertFalse(admin.has_permission("unknown_action"))

        for allowed in ["create_booking", "view_booking", "cancel_booking", "manage_flights"]:
            with self.subTest(staff_allowed=allowed):
                self.assertTrue(staff.has_permission(allowed))
        for blocked in ["manage_users", "manage_promos", "view_all_bookings", "view_reports"]:
            with self.subTest(staff_blocked=blocked):
                self.assertFalse(staff.has_permission(blocked))

    def test_has_permission_handles_case_whitespace_and_invalid_roles(self):
        self.assertTrue(_make_user(role=" Admin ").has_permission(" MANAGE_USERS "))
        self.assertFalse(_make_user(role="superadmin").has_permission("manage_users"))
        self.assertFalse(_make_user(role="").has_permission("create_booking"))
        self.assertFalse(_make_user(role=None).has_permission("create_booking"))
        self.assertFalse(_make_user(role="admin").has_permission(None))


class TestPermissionService(unittest.TestCase):
    def setUp(self):
        self.service = PermissionService()
        self.customer = _make_user(role="customer", user_id="USR-0001")
        self.staff = _make_user(role="staff", user_id="USR-0002")
        self.admin = _make_user(role="admin", user_id="USR-0003")

    def test_check_permission_allows_valid_actions_and_blocks_customer_admin_actions(self):
        for perm in ["create_booking", "view_booking", "cancel_booking"]:
            result = self.service.check_permission(self.customer, perm)
            self.assertTrue(result["success"])
            self.assertEqual(result["role"], "customer")

        for perm in [
            "manage_flights",
            "manage_users",
            "manage_promos",
            "view_all_bookings",
            "view_reports",
        ]:
            denied = self.service.check_permission(self.customer, perm)
            self.assertFalse(denied["success"])
            self.assertIn("access denied", denied["error"].lower())

            allowed = self.service.check_permission(self.admin, perm)
            self.assertTrue(allowed["success"])
            self.assertEqual(allowed["role"], "admin")

    def test_check_permission_blocks_logged_out_invalid_role_and_blank_permission(self):
        logged_out = self.service.check_permission(None, "create_booking")
        self.assertFalse(logged_out["success"])
        self.assertIn("logged in", logged_out["error"].lower())

        invalid_role = self.service.check_permission(
            _make_user(role="guest"), "create_booking"
        )
        self.assertFalse(invalid_role["success"])
        self.assertIn("role", invalid_role["error"].lower())

        self.assertFalse(self.service.check_permission(self.admin, "")["success"])
        self.assertFalse(self.service.check_permission(self.admin, "   ")["success"])

    def test_check_permission_accepts_user_dict_and_rejects_bad_dicts(self):
        self.assertTrue(
            self.service.check_permission({"user_id": "U1", "role": "admin"}, "manage_users")[
                "success"
            ]
        )
        self.assertFalse(
            self.service.check_permission({"user_id": "U2", "role": "customer"}, "manage_users")[
                "success"
            ]
        )
        self.assertFalse(
            self.service.check_permission({"user_id": "U3"}, "create_booking")["success"]
        )
        self.assertFalse(self.service.check_permission({}, "create_booking")["success"])
        self.assertFalse(
            self.service.check_permission("not-a-user", "create_booking")["success"]
        )

    def test_require_admin_and_can_access_admin_menu(self):
        for blocked_user in [None, self.customer, self.staff, _make_user(role="guest")]:
            with self.subTest(user=blocked_user):
                self.assertFalse(self.service.require_admin(blocked_user)["success"])
                self.assertFalse(self.service.can_access_admin_menu(blocked_user))

        for allowed_user in [
            self.admin,
            _make_user(role=" ADMIN "),
            {"user_id": "U1", "role": "admin"},
        ]:
            with self.subTest(user=allowed_user):
                self.assertTrue(self.service.require_admin(allowed_user)["success"])
                self.assertTrue(self.service.can_access_admin_menu(allowed_user))

    def test_check_admin_menu_option_checks_role_for_every_option(self):
        for option in ADMIN_MENU_PERMISSIONS:
            with self.subTest(option=option):
                self.assertFalse(self.service.check_admin_menu_option(None, option)["success"])
                self.assertFalse(
                    self.service.check_admin_menu_option(self.customer, option)["success"]
                )
                self.assertFalse(
                    self.service.check_admin_menu_option(self.staff, option)["success"]
                )
                self.assertTrue(
                    self.service.check_admin_menu_option(self.admin, option)["success"]
                )

        bad_option = self.service.check_admin_menu_option(self.admin, "99")
        self.assertFalse(bad_option["success"])
        self.assertIn("invalid", bad_option["error"].lower())
        self.assertFalse(self.service.check_admin_menu_option(self.admin, "")["success"])

        customer_bad_option = self.service.check_admin_menu_option(self.customer, "99")
        self.assertFalse(customer_bad_option["success"])
        self.assertIn("admin", customer_bad_option["error"].lower())

    def test_change_user_role_is_admin_only_and_validates_role(self):
        for actor in [None, self.customer, self.staff]:
            with self.subTest(actor=actor):
                denied = self.service.change_user_role(actor, self.customer, "admin")
                self.assertFalse(denied["success"])
                self.assertEqual(self.customer.role, "customer")

        self.assertFalse(
            self.service.change_user_role(self.admin, self.customer, "owner")["success"]
        )
        self.assertFalse(
            self.service.change_user_role(self.admin, self.customer, "")["success"]
        )
        self.assertFalse(
            self.service.change_user_role(self.admin, None, "admin")["success"]
        )
        self.assertFalse(
            self.service.change_user_role(self.admin, {}, "admin")["success"]
        )
        self.assertEqual(self.customer.role, "customer")

        updated = self.service.change_user_role(self.admin, self.customer, " ADMIN ")
        self.assertTrue(updated["success"])
        self.assertEqual(self.customer.role, "admin")
        self.assertTrue(self.customer.is_admin())


class TestCLIAdminPermissions(unittest.TestCase):
    def setUp(self):
        self.customer = _make_user(role="customer", user_id="USR-0001")
        self.staff = _make_user(role="staff", user_id="USR-0002")
        self.admin = _make_user(role="admin", user_id="USR-0003")

    def _capture(self, func, *args, **kwargs):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            result = func(*args, **kwargs)
        return result, buffer.getvalue()

    def test_main_menu_hides_admin_option_for_logged_out_customer_and_staff(self):
        for user in [None, self.customer, self.staff]:
            with self.subTest(user=user):
                cli = FlightJourneyCLI(current_user=user)
                _, output = self._capture(cli.display_main_menu)
                self.assertIn("1. Register", output)
                self.assertNotIn("7. Admin menu", output)

    def test_main_menu_shows_admin_option_for_admin(self):
        cli = FlightJourneyCLI(current_user=self.admin)
        _, output = self._capture(cli.display_main_menu)
        self.assertIn("7. Admin menu", output)

    def test_main_menu_blocks_option_7_for_non_admins(self):
        for user in [None, self.customer, self.staff]:
            with self.subTest(user=user):
                cli = FlightJourneyCLI(current_user=user)
                allowed, output = self._capture(cli.handle_main_menu, "7")
                self.assertFalse(allowed)
                self.assertNotIn("Manage users", output)

        admin_cli = FlightJourneyCLI(current_user=self.admin)
        allowed, output = self._capture(admin_cli.handle_main_menu, "7")
        self.assertTrue(allowed)
        self.assertIn("Manage users", output)
        self.assertIn("Revenue reports", output)

    def test_display_and_handle_admin_menu_block_non_admins_on_every_option(self):
        for user in [None, self.customer, self.staff]:
            cli = FlightJourneyCLI(current_user=user)
            shown, show_output = self._capture(cli.display_admin_menu)
            self.assertFalse(shown)
            self.assertNotIn("Manage flights", show_output)

            for option in ["0", "1", "2", "3", "4", "5", "99"]:
                with self.subTest(user=user, option=option):
                    allowed, output = self._capture(cli.handle_admin_menu, option)
                    self.assertFalse(allowed)
                    self.assertNotIn("Manage flights", output)
                    self.assertNotIn("Manage users", output)
                    self.assertNotIn("Revenue reports", output)

    def test_admin_can_access_every_admin_menu_option(self):
        cli = FlightJourneyCLI(current_user=self.admin)
        for option in ["1", "2", "3", "4", "5", "0"]:
            with self.subTest(option=option):
                allowed, _ = self._capture(cli.handle_admin_menu, option)
                self.assertTrue(allowed)

        invalid, output = self._capture(cli.handle_admin_menu, "99")
        self.assertFalse(invalid)
        self.assertIn("invalid", output.lower())

    def test_direct_admin_methods_block_customers_staff_and_logged_out_users(self):
        methods = [
            "manage_flights",
            "manage_users",
            "manage_promos",
            "view_all_bookings",
            "view_revenue_report",
        ]
        for user, expected_text in [
            (None, "logged in"),
            (self.customer, "access denied"),
            (self.staff, "access denied"),
        ]:
            cli = FlightJourneyCLI(current_user=user)
            for method_name in methods:
                with self.subTest(user=user, method=method_name):
                    allowed, output = self._capture(getattr(cli, method_name))
                    self.assertFalse(allowed)
                    self.assertIn(expected_text, output.lower())

    def test_revenue_report_blocks_non_admins_and_allows_admin(self):
        cli = FlightJourneyCLI()
        with patch("frontend.cli.FlightService") as mock_service:
            for user in [None, self.customer, self.staff]:
                with self.subTest(user=user):
                    result, _ = self._capture(cli.revenue_report, user)
                    self.assertFalse(result["success"])
            mock_service.return_value.revenue_report.assert_not_called()

            mock_service.return_value.revenue_report.return_value = {
                "success": True,
                "reports": [{"key": "F1", "revenue": 400.0, "load_factor": 50.0}],
            }
            result, output = self._capture(cli.revenue_report, self.admin)
            self.assertTrue(result["success"])
            mock_service.return_value.revenue_report.assert_called_once_with(
                self.admin, "flight", None, None
            )
            self.assertIn("F1: £400.00 | Load factor 50.00%", output)

    def test_role_downgrade_mid_session_immediately_blocks_admin_actions(self):
        cli = FlightJourneyCLI(current_user=self.admin)
        allowed, _ = self._capture(cli.handle_admin_menu, "2")
        self.assertTrue(allowed)

        self.admin.role = "customer"
        shown, _ = self._capture(cli.display_admin_menu)
        handled, _ = self._capture(cli.handle_admin_menu, "2")
        direct, _ = self._capture(cli.manage_users)
        report, _ = self._capture(cli.view_revenue_report)

        self.assertFalse(shown)
        self.assertFalse(handled)
        self.assertFalse(direct)
        self.assertFalse(report)

    def test_journey_service_admin_actions_block_customers_and_staff(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            bookings_path = directory / "bookings.json"
            flights_path = directory / "flights.json"
            bookings_path.write_text(json.dumps([]), encoding="utf-8")
            flights_path.write_text(
                json.dumps([{
                    "flight_id": "F1",
                    "origin": "BHX",
                    "destination": "DOH",
                    "departure_time": "2027-01-20T10:00:00",
                    "arrival_time": "2027-01-20T17:00:00",
                    "price": 200,
                    "seat_capacity": 100,
                    "seats_available": 90,
                }]),
                encoding="utf-8",
            )
            service = JourneyService(bookings_path, flights_path)
            new_flight = {
                "flight_id": "F2",
                "origin": "BHX",
                "destination": "DOH",
                "departure_time": "2027-01-21T10:00:00",
                "arrival_time": "2027-01-21T17:00:00",
                "price": 200,
                "seat_capacity": 100,
            }

            for actor in [None, self.customer, self.staff]:
                with self.subTest(actor=actor):
                    self.assertFalse(service.add_flight(actor, new_flight)["success"])
                    self.assertFalse(service.edit_flight(actor, "F1", price=250)["success"])
                    self.assertFalse(service.remove_flight(actor, "F1")["success"])
                    self.assertFalse(
                        service.update_flight_status(actor, "F1", "Delayed", 30)["success"]
                    )
                    self.assertFalse(service.revenue_report(actor)["success"])

            self.assertTrue(service.revenue_report(self.admin)["success"])

    def test_main_menu_view_bookings_requires_user_and_uses_current_user_id(self):
        logged_out = FlightJourneyCLI()
        allowed, output = self._capture(logged_out.handle_main_menu, "5")
        self.assertFalse(allowed)
        self.assertIn("logged in", output.lower())

        cli = FlightJourneyCLI(current_user=self.customer)
        fake_result = {
            "success": True,
            "upcoming_bookings": [],
            "past_bookings": [],
            "message": "You have no bookings.",
        }
        with patch("frontend.cli.BookingService") as mock_service:
            mock_service.return_value.get_user_bookings.return_value = fake_result
            allowed, output = self._capture(cli.handle_main_menu, "5")
        self.assertTrue(allowed)
        mock_service.return_value.get_user_bookings.assert_called_once_with("USR-0001")
        self.assertIn("You have no bookings.", output)


if __name__ == "__main__":
    unittest.main()