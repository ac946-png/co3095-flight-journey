import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    user_id: str
    first_name: str
    last_name: str
    email: str
    password_hash: str
    role: str = "customer"
    loyalty_account_id: Optional[str] = None

    def get_full_name(self) -> str:
        """Return the user's full name."""
        return f"{self.first_name} {self.last_name}"

    def validate_email(self) -> bool:
        """Check whether the user's email address is valid."""
        pattern = r"^[\w.+-]+@[\w-]+\.[\w.-]+$"
        return bool(re.match(pattern, self.email))

    def has_permission(self, permission: str) -> bool:
        """Check whether the user's role allows an action."""
        permissions = {
            "customer": ["create_booking", "view_booking", "cancel_booking"],
            "staff": ["create_booking", "view_booking", "cancel_booking",
                      "manage_flights"],
            "admin": ["create_booking", "view_booking", "cancel_booking",
                      "manage_flights", "manage_users"]
        }

        return permission in permissions.get(self.role, [])

    def update_details(
        self,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        email: Optional[str] = None
    ) -> bool:
        """Update the user's personal details."""
        if first_name is not None:
            if not first_name.strip():
                return False
            self.first_name = first_name.strip()

        if last_name is not None:
            if not last_name.strip():
                return False
            self.last_name = last_name.strip()

        if email is not None:
            if not re.match(r"^[\w.+-]+@[\w-]+\.[\w.-]+$", email):
                return False
            self.email = email

        return True

