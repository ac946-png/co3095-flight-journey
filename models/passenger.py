
import re
from dataclasses import dataclass
from datetime import date


@dataclass
class Passenger:
    passenger_id: str
    first_name: str
    last_name: str
    date_of_birth: date
    passport_number: str
    seat: str = ""
    nationality: str = ""

    def get_full_name(self) -> str:
        """Return the passenger's full name."""
        return f"{self.first_name.strip()} {self.last_name.strip()}"

    def get_age(self, travel_date: date) -> int:
        """Calculate passenger age on the date of travel."""
        if not isinstance(self.date_of_birth, date):
            raise ValueError("Invalid date of birth.")

        if not isinstance(travel_date, date):
            raise ValueError("Invalid travel date.")

        if self.date_of_birth > travel_date:
            raise ValueError("Date of birth cannot be after the travel date.")

        age = travel_date.year - self.date_of_birth.year

        if (travel_date.month, travel_date.day) < (
            self.date_of_birth.month,
            self.date_of_birth.day,
        ):
            age -= 1

        return age

    def get_passenger_type(self, travel_date: date) -> str:
        """Determine passenger type using age on the travel date."""
        age = self.get_age(travel_date)

        if age < 2:
            return "Infant"
        if age < 12:
            return "Child"
        return "Adult"

    def validate_details(self, travel_date=None) -> bool:
        """Check whether passenger details are valid."""
        if not isinstance(self.passenger_id, str) or not self.passenger_id.strip():
            return False

        for name in (self.first_name, self.last_name):
            if not isinstance(name, str) or not name.strip():
                return False

            if not all(
                character.isalpha() or character in " -'"
                for character in name
            ):
                return False

        if not isinstance(self.date_of_birth, date):
            return False

        if not isinstance(self.nationality, str) or not self.nationality.strip():
            return False

        if not all(
            character.isalpha() or character in " -"
            for character in self.nationality
        ):
            return False

        if not isinstance(self.passport_number, str):
            return False

        passport = self.passport_number.strip()

        if not re.fullmatch(r"[A-Za-z0-9]{5,20}", passport):
            return False

        if travel_date is not None:
            try:
                self.get_age(travel_date)
            except ValueError:
                return False

        return True
