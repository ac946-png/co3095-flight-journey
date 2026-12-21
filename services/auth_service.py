import hashlib
import json
import os
import re
import secrets
from dataclasses import asdict
from datetime import date, datetime
from typing import Optional

from models.user import User

EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._%+-]*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}"
)
DOB_PATTERN = re.compile(r"\d{2}-\d{2}-\d{4}")
MIN_PASSWORD_LENGTH = 8
MIN_AGE = 16


class AuthService:
    """This handles the user registration and authentication."""

    def __init__(self, store_path: str = "data/users.json"):
        self.store_path = store_path

    def _load_users(self) -> list:
        """This loads the list of user records from the JSON store."""
        if not os.path.isfile(self.store_path):
            return []

        with open(self.store_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError("User store format is invalid.")

        return data

    def _save_users(self, users: list) -> None:
        """This writes the list of user records to the JSON store."""
        parent_dir = os.path.dirname(self.store_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)

    def register_user(
            self,
            user: User,
            password: str = "",
            date_of_birth: str = "",
            today: Optional[date] = None,
    ) -> dict:
        """This registers a new user after validating details and saving to JSON."""
        # 1. Validating the names of the users
        first_name = user.first_name.strip() if isinstance(user.first_name, str) else ""
        last_name = user.last_name.strip() if isinstance(user.last_name, str) else ""
        if not first_name or not last_name:
            return {"success": False, "error": "First and last name are required."}

        # 2. Validating the email's format
        cleaned_email = user.email.strip().lower() if isinstance(user.email, str) else ""
        if (
                not EMAIL_PATTERN.fullmatch(cleaned_email)
                or ".." in cleaned_email
                or ".@" in cleaned_email
        ):
            return {"success": False, "error": "Invalid email format."}

        # 3. Validating the password strength (It has to be at least 8 characters long, needs to have at least one uppercase letter and one number)
        if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
            return {
                "success": False,
                "error": f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
            }

        if not any(char.isupper() for char in password):
            return {
                "success": False,
                "error": "Password must contain at least one uppercase letter.",
            }

        if not any(char.isdigit() for char in password):
            return {
                "success": False,
                "error": "Password must contain at least one digit.",
            }

        # 4. Validating the date of birth and minimum age of the user (user has to be 16+)
        dob_text = date_of_birth.strip() if isinstance(date_of_birth, str) else ""
        if not DOB_PATTERN.fullmatch(dob_text):
            return {
                "success": False,
                "error": "Date of birth must be in DD-MM-YYYY format.",
            }

        try:
            dob = datetime.strptime(dob_text, "%d-%m-%Y").date()
        except ValueError:
            return {
                "success": False,
                "error": "Date of birth is not a valid calendar date.",
            }

        current_date = today if today is not None else date.today()
        if dob > current_date:
            return {"success": False, "error": "Date of birth cannot be in the future."}

        age = current_date.year - dob.year
        if (current_date.month, current_date.day) < (dob.month, dob.day):
            age -= 1

        if age < MIN_AGE:
            return {
                "success": False,
                "error": f"User must be at least {MIN_AGE} years old to register.",
            }

        # 5. Load the existing users and reject any and all duplicate emails
        try:
            users = self._load_users()
        except json.JSONDecodeError:
            return {"success": False, "error": "User store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        for existing_user in users:
            if not isinstance(existing_user, dict):
                continue
            existing_email = existing_user.get("email", "")
            if isinstance(existing_email, str) and existing_email.strip().lower() == cleaned_email:
                return {
                    "success": False,
                    "error": "An account with this email already exists.",
                }

        # 6. Hashing the password with a random salt and save to JSON
        salt = secrets.token_hex(16)
        password_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            100_000,
        ).hex()

        assigned_id = user.user_id.strip() if isinstance(user.user_id, str) else ""
        if not assigned_id:
            existing_ids = {u.get("user_id") for u in users if isinstance(u, dict)}
            next_num = len(users) + 1
            while f"USR-{next_num:04d}" in existing_ids:
                next_num += 1
            assigned_id = f"USR-{next_num:04d}"

        user.user_id = assigned_id
        user.first_name = first_name
        user.last_name = last_name
        user.email = cleaned_email
        user.password_hash = password_hash

        # Keeping any extra registration/auth metadata in JSON without changing the models/user.py
        record = asdict(user)
        record["password_salt"] = salt
        record["date_of_birth"] = dob.strftime("%d-%m-%Y")
        record["failed_attempts"] = 0
        record["locked_until"] = None

        users.append(record)
        self._save_users(users)

        return {
            "success": True,
            "user": {
                "user_id": user.user_id,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "role": user.role,
                "loyalty_account_id": user.loyalty_account_id,
                "date_of_birth": record["date_of_birth"],
            },
        }

    def login(self, email, password):
        """Authenticate a user."""
        pass

    def logout(self, user_id):
        """Log out a user."""
        pass

    def find_user(self, user_id):
        """Find a user by their ID."""
        pass