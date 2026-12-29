import hashlib
import hmac
import json
import os
import re
import secrets
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Optional

from models.user import User

EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._%+-]*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}"
)
DOB_PATTERN = re.compile(r"\d{2}-\d{2}-\d{4}")
PHONE_PATTERN = re.compile(r"\+?[0-9 \-()]+")
MIN_PASSWORD_LENGTH = 8
MIN_AGE = 16
MAX_FAILED_ATTEMPTS = 3
LOCKOUT_MINUTES = 15
MIN_PHONE_DIGITS = 10
MAX_PHONE_DIGITS = 15
RESET_CODE_LENGTH = 6
RESET_CODE_EXPIRY_MINUTES = 15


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

    def login(
            self,
            email: str,
            password: str,
            now: Optional[datetime] = None,
    ) -> dict:
        """This authenticates a user and locks the account after 3 failed attempts."""
        # 1. Checks that email and password are not just left blank
        cleaned_email = email.strip().lower() if isinstance(email, str) else ""
        if not cleaned_email or not isinstance(password, str) or not password:
            return {"success": False, "error": "Email and password are required."}

        # 2. Loads the users from the JSON store
        try:
            users = self._load_users()
        except json.JSONDecodeError:
            return {"success": False, "error": "User store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        # 3. Finds the matching accounts (unknown accounts end up getting its own message)
        matched_user = None
        for existing_user in users:
            if not isinstance(existing_user, dict):
                continue
            existing_email = existing_user.get("email", "")
            if isinstance(existing_email, str) and existing_email.strip().lower() == cleaned_email:
                matched_user = existing_user
                break

        if matched_user is None:
            return {"success": False, "error": "No account found with that email."}

        # 4. Checks if the account is currently locked (this will be a different message from unknown email)
        current_time = now if now is not None else datetime.now()
        lock_expired = False
        locked_until_str = matched_user.get("locked_until")
        if isinstance(locked_until_str, str) and locked_until_str:
            try:
                locked_until = datetime.fromisoformat(locked_until_str)
            except ValueError:
                locked_until = None

            if locked_until is not None:
                if current_time < locked_until:
                    return {
                        "success": False,
                        "error": "Account is locked due to too many failed attempts. Please try again later.",
                    }
                # Lockout has expired, so reset it before checking the password
                matched_user["failed_attempts"] = 0
                matched_user["locked_until"] = None
                lock_expired = True

        # 5. Hashing the entered password with the saved salt and compare safely
        salt = matched_user.get("password_salt", "")
        stored_hash = matched_user.get("password_hash", "")
        if not isinstance(salt, str) or not isinstance(stored_hash, str) or not salt or not stored_hash:
            return {"success": False, "error": "Account credentials are invalid or corrupted."}

        attempted_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            100_000,
        ).hex()

        if not hmac.compare_digest(attempted_hash, stored_hash):
            failed_attempts = matched_user.get("failed_attempts", 0)
            if not isinstance(failed_attempts, int) or failed_attempts < 0:
                failed_attempts = 0
            failed_attempts += 1
            matched_user["failed_attempts"] = failed_attempts

            if failed_attempts >= MAX_FAILED_ATTEMPTS:
                unlock_time = current_time + timedelta(minutes=LOCKOUT_MINUTES)
                matched_user["locked_until"] = unlock_time.isoformat()
                self._save_users(users)
                return {
                    "success": False,
                    "error": f"Account locked for {LOCKOUT_MINUTES} minutes after {MAX_FAILED_ATTEMPTS} failed attempts.",
                }

            self._save_users(users)
            remaining = MAX_FAILED_ATTEMPTS - failed_attempts
            return {
                "success": False,
                "error": f"Incorrect password. {remaining} attempt(s) remaining before lockout.",
            }

        # 6. Reset the failed attempts/lockout on a successful login and return user information
        if (
                lock_expired
                or matched_user.get("failed_attempts", 0) != 0
                or matched_user.get("locked_until") is not None
        ):
            matched_user["failed_attempts"] = 0
            matched_user["locked_until"] = None
            self._save_users(users)

        return {
            "success": True,
            "user": {
                "user_id": matched_user.get("user_id"),
                "first_name": matched_user.get("first_name"),
                "last_name": matched_user.get("last_name"),
                "email": matched_user.get("email"),
                "role": matched_user.get("role"),
                "loyalty_account_id": matched_user.get("loyalty_account_id"),
                "date_of_birth": matched_user.get("date_of_birth"),
            },
        }

    def update_profile(
            self,
            user_id: str,
            first_name: Optional[str] = None,
            last_name: Optional[str] = None,
            email: Optional[str] = None,
            phone_number: Optional[str] = None,
    ) -> dict:
        """This updates a user's name, email, and phone number within the JSON store."""
        # 1.This checks that a user ID and at least one field were provided
        cleaned_user_id = user_id.strip() if isinstance(user_id, str) else ""
        if not cleaned_user_id:
            return {"success": False, "error": "User ID is required."}

        if (
                first_name is None
                and last_name is None
                and email is None
                and phone_number is None
        ):
            return {"success": False, "error": "Provide at least one field to update."}

        # 2. This loads users and finds the matching accounts
        try:
            users = self._load_users()
        except json.JSONDecodeError:
            return {"success": False, "error": "User store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        matched_user = None
        for existing_user in users:
            if not isinstance(existing_user, dict):
                continue
            existing_id = existing_user.get("user_id", "")
            if isinstance(existing_id, str) and existing_id.strip() == cleaned_user_id:
                matched_user = existing_user
                break

        if matched_user is None:
            return {"success": False, "error": "User not found."}

        # 3. This validates each field before changing anything on the account
        new_first_name = None
        if first_name is not None:
            new_first_name = first_name.strip() if isinstance(first_name, str) else ""
            if not new_first_name:
                return {"success": False, "error": "First name cannot be empty."}

        new_last_name = None
        if last_name is not None:
            new_last_name = last_name.strip() if isinstance(last_name, str) else ""
            if not new_last_name:
                return {"success": False, "error": "Last name cannot be empty."}

        new_email = None
        if email is not None:
            new_email = email.strip().lower() if isinstance(email, str) else ""
            if (
                    not EMAIL_PATTERN.fullmatch(new_email)
                    or ".." in new_email
                    or ".@" in new_email
            ):
                return {"success": False, "error": "Invalid email format."}

            # This rejects the email only if a different user already owns it
            for existing_user in users:
                if not isinstance(existing_user, dict) or existing_user is matched_user:
                    continue
                existing_email = existing_user.get("email", "")
                if isinstance(existing_email, str) and existing_email.strip().lower() == new_email:
                    return {
                        "success": False,
                        "error": "An account with this email already exists.",
                    }

        new_phone = None
        if phone_number is not None:
            new_phone = phone_number.strip() if isinstance(phone_number, str) else ""
            if not PHONE_PATTERN.fullmatch(new_phone):
                return {"success": False, "error": "Invalid phone number format."}

            digits_only = "".join(char for char in new_phone if char.isdigit())
            if not (MIN_PHONE_DIGITS <= len(digits_only) <= MAX_PHONE_DIGITS):
                return {
                    "success": False,
                    "error": f"Phone number must contain between {MIN_PHONE_DIGITS} and {MAX_PHONE_DIGITS} digits.",
                }

        # 4. This saves the validated updates to the JSON store
        if new_first_name is not None:
            matched_user["first_name"] = new_first_name
        if new_last_name is not None:
            matched_user["last_name"] = new_last_name
        if new_email is not None:
            matched_user["email"] = new_email
        if new_phone is not None:
            matched_user["phone_number"] = new_phone

        self._save_users(users)

        return {
            "success": True,
            "user": {
                "user_id": matched_user.get("user_id"),
                "first_name": matched_user.get("first_name"),
                "last_name": matched_user.get("last_name"),
                "email": matched_user.get("email"),
                "phone_number": matched_user.get("phone_number"),
                "role": matched_user.get("role"),
                "loyalty_account_id": matched_user.get("loyalty_account_id"),
                "date_of_birth": matched_user.get("date_of_birth"),
            },
        }

    @staticmethod
    def _hash_value(value: str, salt: str) -> str:
        """Hashing a password or resetting code with the given salt."""
        return hashlib.pbkdf2_hmac(
            "sha256",
            value.encode("utf-8"),
            salt.encode("utf-8"),
            100_000,
        ).hex()

    def request_password_reset(
            self,
            email: str,
            now: Optional[datetime] = None,
    ) -> dict:
        """Generating a 6 digit password reset code that will be valid for 15 minutes."""
        # 1. Checking that an email was provided
        cleaned_email = email.strip().lower() if isinstance(email, str) else ""
        if not cleaned_email:
            return {"success": False, "error": "Email is required."}

        # 2. Loading users and finding the matching account
        try:
            users = self._load_users()
        except json.JSONDecodeError:
            return {"success": False, "error": "User store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        matched_user = None
        for existing_user in users:
            if not isinstance(existing_user, dict):
                continue
            existing_email = existing_user.get("email", "")
            if isinstance(existing_email, str) and existing_email.strip().lower() == cleaned_email:
                matched_user = existing_user
                break

        if matched_user is None:
            return {"success": False, "error": "No account found with that email."}

        # 3. Generating a 6 digit code, store it hashed with a 15-minute expiry, and save
        current_time = now if now is not None else datetime.now()
        reset_code = f"{secrets.randbelow(10 ** RESET_CODE_LENGTH):0{RESET_CODE_LENGTH}d}"
        code_salt = secrets.token_hex(16)
        code_hash = self._hash_value(reset_code, code_salt)
        expires_at = current_time + timedelta(minutes=RESET_CODE_EXPIRY_MINUTES)

        matched_user["reset_code_hash"] = code_hash
        matched_user["reset_code_salt"] = code_salt
        matched_user["reset_code_expires_at"] = expires_at.isoformat()
        self._save_users(users)

        # Returned directly because the app does not have an email service yet
        return {
            "success": True,
            "reset_code": reset_code,
            "expires_at": expires_at.isoformat(),
        }

    def reset_password(
            self,
            email: str,
            reset_code: str,
            new_password: str,
            now: Optional[datetime] = None,
    ) -> dict:
        """Resetting a user's password using a valid, unexpired reset code."""
        # 1. Checking that all fields were provided
        cleaned_email = email.strip().lower() if isinstance(email, str) else ""
        cleaned_code = reset_code.strip() if isinstance(reset_code, str) else ""
        if (
                not cleaned_email
                or not cleaned_code
                or not isinstance(new_password, str)
                or not new_password
        ):
            return {
                "success": False,
                "error": "Email, reset code, and new password are required.",
            }

        # 2. Loading users and finding the matching account
        try:
            users = self._load_users()
        except json.JSONDecodeError:
            return {"success": False, "error": "User store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        matched_user = None
        for existing_user in users:
            if not isinstance(existing_user, dict):
                continue
            existing_email = existing_user.get("email", "")
            if isinstance(existing_email, str) and existing_email.strip().lower() == cleaned_email:
                matched_user = existing_user
                break

        if matched_user is None:
            return {"success": False, "error": "No account found with that email."}

        # 3. Checking that an active reset code exists and has not expired
        code_hash = matched_user.get("reset_code_hash")
        code_salt = matched_user.get("reset_code_salt")
        expires_at_str = matched_user.get("reset_code_expires_at")
        if (
                not isinstance(code_hash, str)
                or not isinstance(code_salt, str)
                or not isinstance(expires_at_str, str)
                or not code_hash
                or not code_salt
                or not expires_at_str
        ):
            return {
                "success": False,
                "error": "No active reset code found for this account.",
            }

        try:
            expires_at = datetime.fromisoformat(expires_at_str)
        except ValueError:
            return {"success": False, "error": "Reset code data is invalid or corrupted."}

        current_time = now if now is not None else datetime.now()
        if current_time >= expires_at:
            matched_user["reset_code_hash"] = None
            matched_user["reset_code_salt"] = None
            matched_user["reset_code_expires_at"] = None
            self._save_users(users)
            return {
                "success": False,
                "error": "Reset code has expired. Please request a new one.",
            }

        # 4. Verifying the reset code matches the stored hash
        if not (
                len(cleaned_code) == RESET_CODE_LENGTH
                and cleaned_code.isascii()
                and cleaned_code.isdigit()
        ):
            return {"success": False, "error": "Invalid reset code."}

        attempted_code_hash = self._hash_value(cleaned_code, code_salt)
        if not hmac.compare_digest(attempted_code_hash, code_hash):
            return {"success": False, "error": "Invalid reset code."}

        # 5. Validating the new password against the same rules as registration
        if len(new_password) < MIN_PASSWORD_LENGTH:
            return {
                "success": False,
                "error": f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
            }

        if not any(char.isupper() for char in new_password):
            return {
                "success": False,
                "error": "Password must contain at least one uppercase letter.",
            }

        if not any(char.isdigit() for char in new_password):
            return {
                "success": False,
                "error": "Password must contain at least one digit.",
            }

        # 6. Blocking the ability of reusing the current password or the last replaced password
        current_salt = matched_user.get("password_salt", "")
        current_hash = matched_user.get("password_hash", "")
        if (
                not isinstance(current_salt, str)
                or not isinstance(current_hash, str)
                or not current_salt
                or not current_hash
        ):
            return {"success": False, "error": "Account credentials are invalid or corrupted."}

        if hmac.compare_digest(self._hash_value(new_password, current_salt), current_hash):
            return {
                "success": False,
                "error": "New password cannot be the same as your previous password.",
            }

        prev_salt = matched_user.get("previous_password_salt")
        prev_hash = matched_user.get("previous_password_hash")
        if (
                isinstance(prev_salt, str)
                and isinstance(prev_hash, str)
                and prev_salt
                and prev_hash
                and hmac.compare_digest(self._hash_value(new_password, prev_salt), prev_hash)
        ):
            return {
                "success": False,
                "error": "New password cannot be the same as your previous password.",
            }

        # 7. Saving the new password, clearing the used code, and unlocking the account
        matched_user["previous_password_hash"] = current_hash
        matched_user["previous_password_salt"] = current_salt

        new_salt = secrets.token_hex(16)
        matched_user["password_salt"] = new_salt
        matched_user["password_hash"] = self._hash_value(new_password, new_salt)
        matched_user["reset_code_hash"] = None
        matched_user["reset_code_salt"] = None
        matched_user["reset_code_expires_at"] = None
        matched_user["failed_attempts"] = 0
        matched_user["locked_until"] = None
        self._save_users(users)

        return {
            "success": True,
            "message": "Password has been reset successfully.",
        }

    def logout(self, user_id):
        """Log out a user."""
        pass

    def find_user(self, user_id):
        """Find a user by their ID."""
        pass