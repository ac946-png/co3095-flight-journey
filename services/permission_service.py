from typing import Optional, Union

from models.user import User, VALID_ROLES

ADMIN_MENU_PERMISSIONS = {
    "1": "manage_flights",
    "2": "manage_users",
    "3": "manage_promos",
    "4": "view_all_bookings",
    "5": "view_reports",
}


class PermissionService:
    """Checking user roles and enforcing access control for customer and admin actions."""

    @staticmethod
    def _extract_user(user: Optional[Union[User, dict]]) -> Optional[User]:
        """Returning a User object from a User instance or user dictionary."""
        if isinstance(user, User):
            return user
        if isinstance(user, dict):
            if not user:
                return None
            role = user.get("role")
            if not isinstance(role, str):
                role = ""
            return User(
                user_id=str(user.get("user_id", "")),
                first_name=str(user.get("first_name", "")),
                last_name=str(user.get("last_name", "")),
                email=str(user.get("email", "")),
                password_hash="",
                role=role,
            )
        return None

    @staticmethod
    def _normalize_role(role: str) -> str:
        return role.strip().lower() if isinstance(role, str) else ""

    def check_permission(self, user: Optional[Union[User, dict]], permission: str) -> dict:
        """Checking whether a user is allowed to perform an action."""
        resolved = self._extract_user(user)
        if resolved is None:
            return {
                "success": False,
                "error": "You must be logged in to perform this action.",
            }

        action = permission.strip().lower() if isinstance(permission, str) else ""
        if not action:
            return {"success": False, "error": "Permission name is required."}

        if self._normalize_role(resolved.role) not in VALID_ROLES:
            return {
                "success": False,
                "error": "Access denied: unrecognised user role.",
            }

        if not resolved.has_permission(action):
            return {
                "success": False,
                "error": f"Access denied: missing '{action}' permission.",
            }

        return {"success": True, "role": self._normalize_role(resolved.role)}

    def require_admin(self, user: Optional[Union[User, dict]]) -> dict:
        """Ensuring the user is logged in with the admin role."""
        resolved = self._extract_user(user)
        if resolved is None:
            return {
                "success": False,
                "error": "You must be logged in to access admin features.",
            }

        if not resolved.is_admin():
            return {
                "success": False,
                "error": "Access denied: admin role required.",
            }

        return {"success": True, "role": "admin"}

    def can_access_admin_menu(self, user: Optional[Union[User, dict]]) -> bool:
        """Returning True only if and when the user has the admin role."""
        return self.require_admin(user)["success"]

    def check_admin_menu_option(
            self,
            user: Optional[Union[User, dict]],
            option: str,
    ) -> dict:
        """Verifying both admin role and option permission for an admin menu choice."""
        admin_check = self.require_admin(user)
        if not admin_check["success"]:
            return admin_check

        cleaned_option = option.strip() if isinstance(option, str) else ""
        permission = ADMIN_MENU_PERMISSIONS.get(cleaned_option)
        if permission is None:
            return {"success": False, "error": "Invalid admin menu option."}

        return self.check_permission(user, permission)

    def change_user_role(
            self,
            actor: Optional[Union[User, dict]],
            target_user: User,
            new_role: str,
    ) -> dict:
        """Allowing an admin to update another user's role."""
        admin_check = self.check_permission(actor, "manage_users")
        if not admin_check["success"]:
            return admin_check

        if not isinstance(target_user, User):
            return {"success": False, "error": "A valid target user is required."}

        cleaned_role = self._normalize_role(new_role)
        if cleaned_role not in VALID_ROLES:
            return {
                "success": False,
                "error": f"Invalid role. Allowed roles: {', '.join(sorted(VALID_ROLES))}.",
            }

        target_user.role = cleaned_role
        return {"success": True, "user": target_user, "role": cleaned_role}