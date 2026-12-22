import calendar
import re
from datetime import date, datetime
from typing import Optional, Union

from models.booking import Booking
from models.flight import Flight

DATE_PATTERN = re.compile(r"\d{2}-\d{2}-\d{4}")
MIN_INTERNATIONAL_MONTHS = 6

PASSPORT_PATTERNS = {
    "GB": re.compile(r"[0-9]{9}"),
    "US": re.compile(r"(?:[0-9]{9}|[A-Z][0-9]{8})"),
    "IT": re.compile(r"[A-Z]{2}[0-9]{7}"),
    "FR": re.compile(r"[0-9]{2}[A-Z]{2}[0-9]{5}"),
    "DE": re.compile(r"[CFGHJKLMNPRTVWXYZ][CFGHJKLMNPRTVWXYZ0-9]{8}"),
    "ES": re.compile(r"[A-Z]{3}[0-9]{6}"),
    "CA": re.compile(r"[A-Z]{2}[0-9]{6}"),
    "AU": re.compile(r"[A-Z]{1,2}[0-9]{7}"),
    "IN": re.compile(r"[A-Z][0-9]{7}"),
    "JP": re.compile(r"[A-Z]{2}[0-9]{7}"),
    "PL": re.compile(r"[A-Z]{2}[0-9]{7}"),
    "RO": re.compile(r"[0-9]{8,9}"),
}

NATIONALITY_ALIASES = {
    "GB": "GB",
    "GBR": "GB",
    "UK": "GB",
    "UNITED KINGDOM": "GB",
    "BRITISH": "GB",
    "US": "US",
    "USA": "US",
    "UNITED STATES": "US",
    "AMERICAN": "US",
    "IT": "IT",
    "ITA": "IT",
    "ITALY": "IT",
    "ITALIAN": "IT",
    "FR": "FR",
    "FRA": "FR",
    "FRANCE": "FR",
    "FRENCH": "FR",
    "DE": "DE",
    "DEU": "DE",
    "GER": "DE",
    "GERMANY": "DE",
    "GERMAN": "DE",
    "ES": "ES",
    "ESP": "ES",
    "SPAIN": "ES",
    "SPANISH": "ES",
    "CA": "CA",
    "CAN": "CA",
    "CANADA": "CA",
    "CANADIAN": "CA",
    "AU": "AU",
    "AUS": "AU",
    "AUSTRALIA": "AU",
    "AUSTRALIAN": "AU",
    "IN": "IN",
    "IND": "IN",
    "INDIA": "IN",
    "INDIAN": "IN",
    "JP": "JP",
    "JPN": "JP",
    "JAPAN": "JP",
    "JAPANESE": "JP",
    "PL": "PL",
    "POL": "PL",
    "POLAND": "PL",
    "POLISH": "PL",
    "RO": "RO",
    "ROU": "RO",
    "ROMANIA": "RO",
    "ROMANIAN": "RO",
}


class PassportService:
    """Validating the passport format, expiry rules, and booking name matches."""

    @staticmethod
    def _normalize_nationality(nationality: str) -> Optional[str]:
        """Converting a country name or code to its 2-letter code."""
        if not isinstance(nationality, str):
            return None
        cleaned = " ".join(nationality.strip().upper().split())
        if not cleaned:
            return None
        return NATIONALITY_ALIASES.get(cleaned)

    @staticmethod
    def _parse_date(value: Union[str, date, datetime]) -> Optional[date]:
        """Parsing a DD-MM-YYYY string, date, or datetime into a date."""
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = value.strip() if isinstance(value, str) else ""
        if not DATE_PATTERN.fullmatch(text):
            return None
        try:
            return datetime.strptime(text, "%d-%m-%Y").date()
        except ValueError:
            return None

    @staticmethod
    def _add_months(start_date: date, months: int) -> date:
        """Adding calendar months to a date, stopping at the month's last day if it is shorter."""
        month_index = start_date.month - 1 + months
        year = start_date.year + month_index // 12
        month = month_index % 12 + 1
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, min(start_date.day, last_day))

    @staticmethod
    def _normalize_name(name: str) -> str:
        """Trimming, collapsing extra spaces, and lowercase a name."""
        if not isinstance(name, str):
            return ""
        return " ".join(name.strip().split()).lower()

    def validate_passport_number(self, passport_number: str, nationality: str) -> dict:
        """Checking whether a passport number matches the nationality's format."""
        country_code = self._normalize_nationality(nationality)
        if country_code is None:
            return {
                "success": False,
                "error": f"Unsupported nationality. Supported codes: {', '.join(PASSPORT_PATTERNS)}.",
            }

        cleaned_number = passport_number.strip().upper() if isinstance(passport_number, str) else ""
        if not cleaned_number:
            return {"success": False, "error": "Passport number is required."}

        if not PASSPORT_PATTERNS[country_code].fullmatch(cleaned_number):
            return {
                "success": False,
                "error": f"Invalid passport number format for {country_code}.",
            }

        return {
            "success": True,
            "passport_number": cleaned_number,
            "nationality": country_code,
        }

    def validate_expiry(
            self,
            expiry_date: Union[str, date, datetime],
            travel_date: Union[str, date, datetime],
            is_international: bool = True,
    ) -> dict:
        """Checking that the passport is valid on the day of travel (and having 6+ months for international)."""
        if not isinstance(is_international, bool):
            return {"success": False, "error": "International flight flag must be True or False."}

        expiry = self._parse_date(expiry_date)
        if expiry is None:
            return {
                "success": False,
                "error": "Expiry date must be a valid date in DD-MM-YYYY format.",
            }

        travel = self._parse_date(travel_date)
        if travel is None:
            return {
                "success": False,
                "error": "Travel date must be a valid date in DD-MM-YYYY format.",
            }

        if expiry < travel:
            return {"success": False, "error": "Passport is expired on the travel date."}

        if is_international:
            min_expiry = self._add_months(travel, MIN_INTERNATIONAL_MONTHS)
            if expiry < min_expiry:
                return {
                    "success": False,
                    "error": (
                        f"Passport must be valid for at least {MIN_INTERNATIONAL_MONTHS} months "
                        f"after the travel date (on or after {min_expiry.strftime('%d-%m-%Y')})."
                    ),
                }

        return {
            "success": True,
            "expiry_date": expiry.strftime("%d-%m-%Y"),
            "travel_date": travel.strftime("%d-%m-%Y"),
            "is_international": is_international,
        }

    def validate_name_match(self, passport_name: str, booking_name: str) -> dict:
        """Checking that the name on the passport matches the name on the booking."""
        cleaned_passport = self._normalize_name(passport_name)
        cleaned_booking = self._normalize_name(booking_name)

        if not cleaned_passport or not cleaned_booking:
            return {
                "success": False,
                "error": "Passport name and booking name are required.",
            }

        if cleaned_passport != cleaned_booking:
            return {
                "success": False,
                "error": "Passport name does not match the name on the booking.",
            }

        return {"success": True}

    def validate_passport(
            self,
            passport_number: str,
            nationality: str,
            expiry_date: Union[str, date, datetime],
            passport_name: str,
            booking_name: str,
            travel_date: Union[str, date, datetime],
            is_international: bool = True,
    ) -> dict:
        """Running all the passport checks: format, expiry, and booking name match."""
        # 1. Checking the passport number format for the nationality
        number_check = self.validate_passport_number(passport_number, nationality)
        if not number_check["success"]:
            return number_check

        # 2. Checking the expiry date against the travel date
        expiry_check = self.validate_expiry(expiry_date, travel_date, is_international)
        if not expiry_check["success"]:
            return expiry_check

        # 3. Checking that the passport name matches the booking
        name_check = self.validate_name_match(passport_name, booking_name)
        if not name_check["success"]:
            return name_check

        return {
            "success": True,
            "passport": {
                "passport_number": number_check["passport_number"],
                "nationality": number_check["nationality"],
                "expiry_date": expiry_check["expiry_date"],
                "travel_date": expiry_check["travel_date"],
                "is_international": is_international,
                "name": " ".join(passport_name.strip().split()),
            },
        }

    def validate_booking_passenger(
            self,
            booking: Booking,
            flight: Flight,
            passenger_id: str,
            passport_name: str,
            nationality: str,
            expiry_date: Union[str, date, datetime],
            is_international: bool = True,
    ) -> dict:
        """Validating a passenger's passport against an existing Booking and Flight."""
        if booking.flight_id != flight.flight_id:
            return {"success": False, "error": "Flight does not match the booking."}

        cleaned_id = passenger_id.strip() if isinstance(passenger_id, str) else ""
        matched_passenger = None
        for passenger in booking.passengers:
            if passenger.passenger_id == cleaned_id:
                matched_passenger = passenger
                break

        if matched_passenger is None:
            return {"success": False, "error": "Passenger not found on this booking."}

        # Building the name directly since Passenger.get_full_name() is still a stub
        booking_name = f"{matched_passenger.first_name} {matched_passenger.last_name}"

        return self.validate_passport(
            passport_number=matched_passenger.passport_number,
            nationality=nationality,
            expiry_date=expiry_date,
            passport_name=passport_name,
            booking_name=booking_name,
            travel_date=flight.departure_time,
            is_international=is_international,
        )