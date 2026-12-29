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

    def get_full_name(self) -> str:
        """Return the passenger's full name."""
        pass

    def validate_details(self) -> bool:
        """Check whether passenger details are valid."""
        pass
