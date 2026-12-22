import json
import os
import re
from datetime import date, datetime
from typing import Optional, Union

from services.passport_service import PassportService

MAX_CO_PASSENGERS = 8
MAX_AGE_YEARS = 120
DATE_PATTERN = re.compile(r"\d{2}-\d{2}-\d{4}")
NAME_PATTERN = re.compile(r"[^\W\d_]+(?:[ '\u2019-][^\W\d_]+)*")
GENERAL_PASSPORT_PATTERN = re.compile(r"[A-Z0-9]{6,12}")


class CoPassengerService:
    """Managing saved co-passengers for user accounts."""

    def __init__(
            self,
            store_path: str = "data/co_passengers.json",
            passport_service: Optional[PassportService] = None,
    ):
        self.store_path = store_path
        self.passport_service = (
            passport_service if passport_service is not None else PassportService()
        )

    def _load_store(self) -> dict:
        """Loading the per-user co-passenger map from the JSON store."""
        if not os.path.isfile(self.store_path):
            return {}

        with open(self.store_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError("Co-passenger store format is invalid.")

        for user_list in data.values():
            if not isinstance(user_list, list):
                raise ValueError("Co-passenger store format is invalid.")

        return data

    def _save_store(self, store: dict) -> None:
        """Writing the per-user co-passenger map to the JSON store."""
        parent_dir = os.path.dirname(self.store_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(store, file, indent=2)

    @staticmethod
    def _clean_user_id(user_id: str) -> str:
        return user_id.strip() if isinstance(user_id, str) else ""

    @staticmethod
    def _normalize_name(name: str) -> str:
        if not isinstance(name, str):
            return ""
        return " ".join(name.strip().split())

    def _validate_name(self, value: str, label: str) -> dict:
        """Validating the first or last name (letters, spaces, hyphens, apostrophes)."""
        cleaned = self._normalize_name(value)
        if not cleaned:
            return {"success": False, "error": f"{label} is required."}
        if not NAME_PATTERN.fullmatch(cleaned):
            return {
                "success": False,
                "error": f"{label} may only contain letters, spaces, hyphens, and apostrophes.",
            }
        return {"success": True, "value": cleaned}

    @staticmethod
    def _validate_dob(
            value: Union[str, date, datetime],
            today: Optional[date] = None,
    ) -> dict:
        """Validating the date of birth in DD-MM-YYYY format (or date/datetime object)."""
        if isinstance(value, datetime):
            dob = value.date()
        elif isinstance(value, date):
            dob = value
        else:
            text = value.strip() if isinstance(value, str) else ""
            if not DATE_PATTERN.fullmatch(text):
                return {
                    "success": False,
                    "error": "Date of birth must be in DD-MM-YYYY format.",
                }
            try:
                dob = datetime.strptime(text, "%d-%m-%Y").date()
            except ValueError:
                return {
                    "success": False,
                    "error": "Date of birth is not a valid calendar date.",
                }

        # Co-passengers can be infants or children, so only future and unrealistic ages will be blocked
        current_date = today if today is not None else date.today()
        if dob > current_date:
            return {"success": False, "error": "Date of birth cannot be in the future."}

        age = current_date.year - dob.year
        if (current_date.month, current_date.day) < (dob.month, dob.day):
            age -= 1

        if age > MAX_AGE_YEARS:
            return {"success": False, "error": "Date of birth is not realistic."}

        return {"success": True, "value": dob.strftime("%d-%m-%Y")}

    def _validate_passport(
            self,
            passport_number: str,
            nationality: Optional[str],
    ) -> dict:
        """Validating a passport number, using nationality rules when provided."""
        if nationality is not None:
            return self.passport_service.validate_passport_number(passport_number, nationality)

        cleaned_number = passport_number.strip().upper() if isinstance(passport_number, str) else ""
        if not cleaned_number:
            return {"success": False, "error": "Passport number is required."}

        if not GENERAL_PASSPORT_PATTERN.fullmatch(cleaned_number):
            return {
                "success": False,
                "error": "Passport number must be 6 to 12 letters or digits.",
            }

        return {
            "success": True,
            "passport_number": cleaned_number,
            "nationality": None,
        }

    def _find_duplicate_error(
            self,
            passengers: list,
            first_name: str,
            last_name: str,
            date_of_birth: str,
            passport_number: str,
            exclude_passenger: Optional[dict] = None,
    ) -> Optional[str]:
        """Returning an error message if another saved co-passenger matches."""
        target_first = first_name.lower()
        target_last = last_name.lower()

        for existing in passengers:
            if not isinstance(existing, dict) or existing is exclude_passenger:
                continue

            existing_passport = existing.get("passport_number", "")
            if (
                    isinstance(existing_passport, str)
                    and existing_passport.strip().upper() == passport_number
            ):
                return "A co-passenger with this passport number is already saved."

            existing_first = existing.get("first_name", "")
            existing_last = existing.get("last_name", "")
            existing_dob = existing.get("date_of_birth", "")
            if (
                    isinstance(existing_first, str)
                    and isinstance(existing_last, str)
                    and isinstance(existing_dob, str)
                    and self._normalize_name(existing_first).lower() == target_first
                    and self._normalize_name(existing_last).lower() == target_last
                    and existing_dob.strip() == date_of_birth
            ):
                return "A co-passenger with the same name and date of birth is already saved."

        return None

    def get_co_passengers(self, user_id: str) -> dict:
        """Retrieving all saved co-passengers for a user."""
        cleaned_user_id = self._clean_user_id(user_id)
        if not cleaned_user_id:
            return {"success": False, "error": "User ID is required."}

        try:
            store = self._load_store()
        except json.JSONDecodeError:
            return {"success": False, "error": "Co-passenger store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        return {
            "success": True,
            "co_passengers": store.get(cleaned_user_id, []),
        }

    def add_co_passenger(
            self,
            user_id: str,
            first_name: str,
            last_name: str,
            date_of_birth: Union[str, date, datetime],
            passport_number: str,
            nationality: Optional[str] = None,
            today: Optional[date] = None,
    ) -> dict:
        """Validating and saving new co-passenger for a user (up to 8 in total)."""
        cleaned_user_id = self._clean_user_id(user_id)
        if not cleaned_user_id:
            return {"success": False, "error": "User ID is required."}

        # 1. Loading the store and enforce the 8 co-passenger limit
        try:
            store = self._load_store()
        except json.JSONDecodeError:
            return {"success": False, "error": "Co-passenger store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        user_passengers = store.setdefault(cleaned_user_id, [])
        if len(user_passengers) >= MAX_CO_PASSENGERS:
            return {
                "success": False,
                "error": f"You can save at most {MAX_CO_PASSENGERS} co-passengers.",
            }

        # 2. Validating the name, date of birth, and passport
        first_check = self._validate_name(first_name, "First name")
        if not first_check["success"]:
            return first_check

        last_check = self._validate_name(last_name, "Last name")
        if not last_check["success"]:
            return last_check

        dob_check = self._validate_dob(date_of_birth, today=today)
        if not dob_check["success"]:
            return dob_check

        passport_check = self._validate_passport(passport_number, nationality)
        if not passport_check["success"]:
            return passport_check

        # 3. Rejecting duplicate passport or name + date of birth on this account
        duplicate_error = self._find_duplicate_error(
            user_passengers,
            first_check["value"],
            last_check["value"],
            dob_check["value"],
            passport_check["passport_number"],
        )
        if duplicate_error is not None:
            return {"success": False, "error": duplicate_error}

        # 4. Generating a unique ID per user and save
        existing_ids = {
            p.get("passenger_id") for p in user_passengers if isinstance(p, dict)
        }
        next_num = len(user_passengers) + 1
        while f"CP-{next_num:04d}" in existing_ids:
            next_num += 1

        record = {
            "passenger_id": f"CP-{next_num:04d}",
            "first_name": first_check["value"],
            "last_name": last_check["value"],
            "date_of_birth": dob_check["value"],
            "passport_number": passport_check["passport_number"],
            "nationality": passport_check["nationality"],
        }
        user_passengers.append(record)
        self._save_store(store)

        return {"success": True, "co_passenger": record}

    def edit_co_passenger(
            self,
            user_id: str,
            passenger_id: str,
            first_name: Optional[str] = None,
            last_name: Optional[str] = None,
            date_of_birth: Optional[Union[str, date, datetime]] = None,
            passport_number: Optional[str] = None,
            nationality: Optional[str] = None,
            today: Optional[date] = None,
    ) -> dict:
        """Updating an existing saved co-passenger after validating changes."""
        cleaned_user_id = self._clean_user_id(user_id)
        if not cleaned_user_id:
            return {"success": False, "error": "User ID is required."}

        cleaned_passenger_id = passenger_id.strip() if isinstance(passenger_id, str) else ""
        if not cleaned_passenger_id:
            return {"success": False, "error": "Passenger ID is required."}

        if (
                first_name is None
                and last_name is None
                and date_of_birth is None
                and passport_number is None
                and nationality is None
        ):
            return {"success": False, "error": "Provide at least one field to update."}

        # 1. Loading the store and locating the co-passenger belonging to this user
        try:
            store = self._load_store()
        except json.JSONDecodeError:
            return {"success": False, "error": "Co-passenger store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        user_passengers = store.get(cleaned_user_id, [])
        matched_passenger = None
        for existing in user_passengers:
            if not isinstance(existing, dict):
                continue
            existing_id = existing.get("passenger_id", "")
            if isinstance(existing_id, str) and existing_id.strip() == cleaned_passenger_id:
                matched_passenger = existing
                break

        if matched_passenger is None:
            return {"success": False, "error": "Co-passenger not found."}

        # 2. Validating updated fields against existing values before changing anything
        target_first = self._normalize_name(matched_passenger.get("first_name", ""))
        if first_name is not None:
            first_check = self._validate_name(first_name, "First name")
            if not first_check["success"]:
                return first_check
            target_first = first_check["value"]

        target_last = self._normalize_name(matched_passenger.get("last_name", ""))
        if last_name is not None:
            last_check = self._validate_name(last_name, "Last name")
            if not last_check["success"]:
                return last_check
            target_last = last_check["value"]

        target_dob = matched_passenger.get("date_of_birth", "")
        if date_of_birth is not None:
            dob_check = self._validate_dob(date_of_birth, today=today)
            if not dob_check["success"]:
                return dob_check
            target_dob = dob_check["value"]

        target_passport = matched_passenger.get("passport_number", "")
        target_nationality = matched_passenger.get("nationality")
        if passport_number is not None or nationality is not None:
            passport_to_check = passport_number if passport_number is not None else target_passport
            nationality_to_check = nationality if nationality is not None else target_nationality
            passport_check = self._validate_passport(passport_to_check, nationality_to_check)
            if not passport_check["success"]:
                return passport_check
            target_passport = passport_check["passport_number"]
            target_nationality = passport_check["nationality"]

        # 3. Ensuring edits do not duplicate a different co-passenger on this account
        duplicate_error = self._find_duplicate_error(
            user_passengers,
            target_first,
            target_last,
            target_dob,
            target_passport,
            exclude_passenger=matched_passenger,
        )
        if duplicate_error is not None:
            return {"success": False, "error": duplicate_error}

        # 4. Applying updates and save
        matched_passenger["first_name"] = target_first
        matched_passenger["last_name"] = target_last
        matched_passenger["date_of_birth"] = target_dob
        matched_passenger["passport_number"] = target_passport
        matched_passenger["nationality"] = target_nationality
        self._save_store(store)

        return {"success": True, "co_passenger": matched_passenger}

    def remove_co_passenger(self, user_id: str, passenger_id: str) -> dict:
        """Removing a saved co-passenger belonging to a user."""
        cleaned_user_id = self._clean_user_id(user_id)
        if not cleaned_user_id:
            return {"success": False, "error": "User ID is required."}

        cleaned_passenger_id = passenger_id.strip() if isinstance(passenger_id, str) else ""
        if not cleaned_passenger_id:
            return {"success": False, "error": "Passenger ID is required."}

        try:
            store = self._load_store()
        except json.JSONDecodeError:
            return {"success": False, "error": "Co-passenger store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        user_passengers = store.get(cleaned_user_id, [])
        for index, existing in enumerate(user_passengers):
            if not isinstance(existing, dict):
                continue
            existing_id = existing.get("passenger_id", "")
            if isinstance(existing_id, str) and existing_id.strip() == cleaned_passenger_id:
                removed = user_passengers.pop(index)
                self._save_store(store)
                return {"success": True, "removed": removed}

        return {"success": False, "error": "Co-passenger not found."}