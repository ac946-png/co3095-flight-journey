import json
import os
import re
from datetime import date, datetime
from typing import List, Optional

from models.flight import Flight

AIRPORT_CODE_PATTERN = re.compile(r"[A-Z]{3}")
DATE_PATTERN = re.compile(r"\d{2}-\d{2}-\d{4}")


class FlightService:
    """Handle flight-related operations."""

    def __init__(self, store_path: str = "data/flights.json"):
        self.store_path = store_path

    def _load_flights(self) -> List[Flight]:
        """Load all flights from the JSON store.

        Departure and arrival times are ISO strings without a UTC offset, and
        must share one clock (e.g. UTC) so that durations are correct.
        """
        if not os.path.isfile(self.store_path):
            return []

        with open(self.store_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError("Flight store format is invalid.")

        flights = []
        for record in data:
            try:
                flight = Flight(**{
                    **record,
                    "departure_time": datetime.fromisoformat(record["departure_time"]),
                    "arrival_time": datetime.fromisoformat(record["arrival_time"]),
                })
            except (KeyError, TypeError, ValueError):
                raise ValueError("Flight store contains an invalid flight.") from None
            if flight.departure_time.tzinfo or flight.arrival_time.tzinfo:
                raise ValueError("Flight store contains an invalid flight.")
            flights.append(flight)

        return flights

    @staticmethod
    def _parse_date(value) -> Optional[date]:
        """Parse a DD-MM-YYYY date, returning None if it is invalid."""
        text = value.strip() if isinstance(value, str) else ""
        if not DATE_PATTERN.fullmatch(text):
            return None
        try:
            return datetime.strptime(text, "%d-%m-%Y").date()
        except ValueError:
            return None

    @staticmethod
    def _find_flights(
            flights: List[Flight],
            origin: str,
            destination: str,
            travel_date: date,
            now: datetime,
    ) -> List[Flight]:
        """Return flights on a route and date that can still be booked."""
        return [
            flight for flight in flights
            if flight.origin == origin
            and flight.destination == destination
            and flight.departure_time.date() == travel_date
            and flight.departure_time > now
            and flight.seats_available > 0
        ]

    def search_flights(
            self,
            origin: str,
            destination: str,
            departure_date: str,
            return_date: Optional[str] = None,
            now: Optional[datetime] = None,
    ) -> dict:
        """Search for available flights, one-way or return.

        Dates use DD-MM-YYYY. Leave out return_date for a one-way search.
        """
        # 1. Validating the airport codes
        origin_code = origin.strip().upper() if isinstance(origin, str) else ""
        destination_code = destination.strip().upper() if isinstance(destination, str) else ""
        if not AIRPORT_CODE_PATTERN.fullmatch(origin_code):
            return {"success": False, "error": "Origin must be a 3-letter airport code."}
        if not AIRPORT_CODE_PATTERN.fullmatch(destination_code):
            return {"success": False, "error": "Destination must be a 3-letter airport code."}
        if origin_code == destination_code:
            return {"success": False, "error": "Origin and destination must be different."}

        # 2. Validating the travel dates
        current_time = now if now is not None else datetime.now()
        outbound_date = self._parse_date(departure_date)
        if outbound_date is None:
            return {
                "success": False,
                "error": "Departure date must be a valid date in DD-MM-YYYY format.",
            }
        if outbound_date < current_time.date():
            return {"success": False, "error": "Departure date cannot be in the past."}

        inbound_date = None
        if return_date is not None:
            inbound_date = self._parse_date(return_date)
            if inbound_date is None:
                return {
                    "success": False,
                    "error": "Return date must be a valid date in DD-MM-YYYY format.",
                }
            if inbound_date < outbound_date:
                return {
                    "success": False,
                    "error": "Return date cannot be before the departure date.",
                }

        # 3. Loading the flights and matching each direction
        try:
            flights = self._load_flights()
        except json.JSONDecodeError:
            return {"success": False, "error": "Flight store contains invalid JSON."}
        except ValueError as err:
            return {"success": False, "error": str(err)}

        outbound_flights = self._find_flights(
            flights, origin_code, destination_code, outbound_date, current_time
        )
        return_flights = []
        if inbound_date is not None:
            return_flights = self._find_flights(
                flights, destination_code, origin_code, inbound_date, current_time
            )

        # 4. Explaining any direction that has no matches
        messages = []
        if not outbound_flights:
            messages.append(
                f"No flights found from {origin_code} to {destination_code} "
                f"on {outbound_date.strftime('%d-%m-%Y')}."
            )
        if inbound_date is not None and not return_flights:
            messages.append(
                f"No flights found from {destination_code} to {origin_code} "
                f"on {inbound_date.strftime('%d-%m-%Y')}."
            )

        return {
            "success": True,
            "outbound_flights": outbound_flights,
            "return_flights": return_flights,
            "message": " ".join(messages),
        }

    def get_flight(self, flight_id):
        """Retrieve a flight by its ID."""
        pass

    def get_available_seats(self, flight_id):
        """Retrieve available seats for a flight."""
        pass

    def update_flight(self, flight):
        """Update flight information."""
        pass
