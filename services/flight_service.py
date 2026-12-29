import json
import math
import os
import re
from datetime import date, datetime, time, timedelta
from typing import List, Optional

from models.flight import Flight
from services.journey_service import JourneyService

AIRPORT_CODE_PATTERN = re.compile(r"[A-Z]{3}")
DATE_PATTERN = re.compile(r"\d{2}-\d{2}-\d{4}")
TIME_PATTERN = re.compile(r"\d{2}:\d{2}")
SORT_KEYS = {
    "price": lambda flight: flight.price,
    "duration": lambda flight: flight.duration,
    "departure_time": lambda flight: flight.departure_time,
}
FLEXIBLE_DAYS = 3


class FlightService(JourneyService):
    """Handle flight-related operations."""

    def __init__(self, store_path: str = "data/flights.json", bookings_path: str = "data/bookings.json"):
        super().__init__(bookings_path=bookings_path, flights_path=store_path)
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
    def _parse_time(value) -> Optional[time]:
        """Parse an HH:MM time, returning None if it is invalid."""
        text = value.strip() if isinstance(value, str) else ""
        if not TIME_PATTERN.fullmatch(text):
            return None
        try:
            return datetime.strptime(text, "%H:%M").time()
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
            and flight.status not in {"Cancelled", "Departed"}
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

    def filter_flights(
            self,
            flights: List[Flight],
            min_price: Optional[float] = None,
            max_price: Optional[float] = None,
            max_stops: Optional[int] = None,
            airline: Optional[str] = None,
            earliest_departure: Optional[str] = None,
            latest_departure: Optional[str] = None,
    ) -> dict:
        """Filter search results by any combination of filters.

        All limits are inclusive and departure times use HH:MM. The given list
        is never changed, so filtering it again with no filters set restores
        all results.
        """
        # 1. Validating the price range
        for price in (min_price, max_price):
            if price is None:
                continue
            if (
                    isinstance(price, bool)
                    or not isinstance(price, (int, float))
                    or not math.isfinite(price)
            ):
                return {"success": False, "error": "Price must be a number."}
            if price < 0:
                return {"success": False, "error": "Price cannot be negative."}
        if min_price is not None and max_price is not None and min_price > max_price:
            return {
                "success": False,
                "error": "Minimum price cannot be greater than maximum price.",
            }

        # 2. Validating the number of stops and the airline
        if max_stops is not None and (
                isinstance(max_stops, bool) or not isinstance(max_stops, int) or max_stops < 0
        ):
            return {
                "success": False,
                "error": "Number of stops must be a whole number of 0 or more.",
            }

        airline_name = None
        if airline is not None:
            airline_name = airline.strip().lower() if isinstance(airline, str) else ""
            if not airline_name:
                return {"success": False, "error": "Airline cannot be empty."}

        # 3. Validating the departure time range
        earliest = latest = None
        if earliest_departure is not None:
            earliest = self._parse_time(earliest_departure)
            if earliest is None:
                return {"success": False, "error": "Earliest departure must be in HH:MM format."}
        if latest_departure is not None:
            latest = self._parse_time(latest_departure)
            if latest is None:
                return {"success": False, "error": "Latest departure must be in HH:MM format."}
        if earliest is not None and latest is not None and earliest > latest:
            return {
                "success": False,
                "error": "Earliest departure cannot be after latest departure.",
            }

        # 4. Keeping the flights that pass every filter that was set
        matches = []
        for flight in flights:
            # Seconds are dropped so that a 10:00 limit includes all of 10:00
            departure = flight.departure_time.time().replace(second=0, microsecond=0)
            if min_price is not None and flight.price < min_price:
                continue
            if max_price is not None and flight.price > max_price:
                continue
            if max_stops is not None and flight.stops > max_stops:
                continue
            if airline_name is not None and flight.airline.strip().lower() != airline_name:
                continue
            if earliest is not None and departure < earliest:
                continue
            if latest is not None and departure > latest:
                continue
            matches.append(flight)

        return {
            "success": True,
            "flights": matches,
            "message": "" if matches else "No flights match the selected filters.",
        }

    def sort_flights(
            self,
            flights: List[Flight],
            sort_by: str = "price",
            descending: bool = False,
    ) -> dict:
        """Sort search results by price, duration or departure_time.

        Ties are always broken by earliest departure, in either direction.
        """
        sort_key = sort_by.strip().lower() if isinstance(sort_by, str) else ""
        if sort_key not in SORT_KEYS:
            return {
                "success": False,
                "error": f"Sort key must be one of: {', '.join(SORT_KEYS)}.",
            }

        # Sorting is stable, so sorting by departure first settles the ties
        by_departure = sorted(flights, key=SORT_KEYS["departure_time"])
        return {
            "success": True,
            "flights": sorted(by_departure, key=SORT_KEYS[sort_key], reverse=descending),
        }

    def search_flexible_dates(
            self,
            origin: str,
            destination: str,
            departure_date: str,
            now: Optional[datetime] = None,
    ) -> dict:
        """Find the cheapest fare on each day within 3 days of a DD-MM-YYYY date.

        Past dates are left out. Days with no flights have available set to
        False and no fare.
        """
        # 1. Reusing the normal search to validate the route and date
        current_time = now if now is not None else datetime.now()
        search = self.search_flights(origin, destination, departure_date, now=current_time)
        if not search["success"]:
            return search

        # 2. Finding the cheapest flight on each day (ties go to the earliest)
        flights = self._load_flights()
        origin_code = origin.strip().upper()
        destination_code = destination.strip().upper()
        chosen_date = self._parse_date(departure_date)
        days = []
        for offset in range(-FLEXIBLE_DAYS, FLEXIBLE_DAYS + 1):
            travel_date = chosen_date + timedelta(days=offset)
            if travel_date < current_time.date():
                continue
            matches = self._find_flights(
                flights, origin_code, destination_code, travel_date, current_time
            )
            cheapest = min(
                matches, key=lambda flight: (flight.price, flight.departure_time), default=None
            )
            days.append({
                "date": travel_date.strftime("%d-%m-%Y"),
                "available": cheapest is not None,
                "cheapest_fare": cheapest.price if cheapest else None,
                "flight": cheapest,
            })

        message = ""
        if not any(day["available"] for day in days):
            message = (
                f"No flights found from {origin_code} to {destination_code} "
                f"within {FLEXIBLE_DAYS} days of {chosen_date.strftime('%d-%m-%Y')}."
            )
        return {"success": True, "days": days, "message": message}

    def get_flight(self, flight_id):
        """Retrieve a flight by its ID."""
        pass

    def get_available_seats(self, flight_id):
        """Retrieve available seats for a flight."""
        pass

    def update_flight(self, flight):
        """Update flight information."""
        pass
