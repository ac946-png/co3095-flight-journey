# Story #47 (permissions) - random black-box tests (fixed seed so results repeat)

import random
import string
import unittest

from models.user import User, VALID_ROLES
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


class TestPermissionsRandom(unittest.TestCase):
    def setUp(self):
        self.service = PermissionService()
        self.rng = random.Random(42)

    # Random testing - random casing/spacing on admin users passes every admin menu option
    def test_random_admin_casing_passes_all_menu_options(self):
        options = list(ADMIN_MENU_PERMISSIONS.keys())
        for i in range(25):
            mixed_role = "".join(
                ch.upper() if self.rng.random() < 0.5 else ch.lower() for ch in "admin"
            )
            padded_role = (" " * self.rng.randint(0, 2)) + mixed_role + (" " * self.rng.randint(0, 2))
            option = self.rng.choice(options)
            actor = _make_user(role=padded_role) if self.rng.random() < 0.5 else {"role": padded_role}

            with self.subTest(iteration=i, role=padded_role, option=option):
                self.assertTrue(self.service.can_access_admin_menu(actor))
                res = self.service.check_admin_menu_option(actor, option)
                self.assertTrue(res["success"])
                self.assertEqual(res["role"], "admin")

    # Random testing - non-admin users never gain access to admin menu options
    def test_random_non_admins_blocked_from_admin_menu(self):
        options = list(ADMIN_MENU_PERMISSIONS.keys())
        for i in range(25):
            role = self.rng.choice(["customer", "staff", "guest", ""])
            actor = None if self.rng.random() < 0.2 else _make_user(role=role)
            option = self.rng.choice(options)

            with self.subTest(iteration=i, role=role, option=option):
                self.assertFalse(self.service.can_access_admin_menu(actor))
                self.assertFalse(self.service.require_admin(actor)["success"])
                self.assertFalse(self.service.check_admin_menu_option(actor, option)["success"])

    # Random testing - admin role updates across valid roles always succeed
    def test_random_admin_role_changes_succeed(self):
        admin = _make_user(role="admin", user_id="USR-0001")
        target = _make_user(role="customer", user_id="USR-0002")
        roles = list(VALID_ROLES)

        for i in range(20):
            chosen = self.rng.choice(roles)
            noisy = f"  {chosen.upper()} " if self.rng.random() < 0.5 else chosen
            with self.subTest(iteration=i, role=noisy):
                res = self.service.change_user_role(admin, target, noisy)
                self.assertTrue(res["success"])
                self.assertEqual(target.role, chosen)

    # Random testing - messy or None inputs never crash any PermissionService method
    def test_random_fuzz_inputs_never_crash(self):
        alphabet = string.ascii_letters + string.digits + " -_"

        def rand_val():
            pick = self.rng.random()
            if pick < 0.25:
                return None
            if pick < 0.4:
                return self.rng.randint(-10, 10)
            if pick < 0.55:
                return {"role": "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 8)))}
            return "".join(self.rng.choices(alphabet, k=self.rng.randint(0, 12)))

        for i in range(25):
            with self.subTest(iteration=i):
                results = [
                    self.service.check_permission(rand_val(), rand_val()),
                    self.service.require_admin(rand_val()),
                    self.service.check_admin_menu_option(rand_val(), rand_val()),
                    self.service.change_user_role(rand_val(), rand_val(), rand_val()),
                ]
                for res in results:
                    self.assertIsInstance(res, dict)
                    self.assertIsInstance(res.get("success"), bool)
                    if not res["success"]:
                        self.assertIsInstance(res.get("error"), str)
                        self.assertTrue(res["error"])
                self.assertIsInstance(self.service.can_access_admin_menu(rand_val()), bool)


if __name__ == "__main__":
    unittest.main()