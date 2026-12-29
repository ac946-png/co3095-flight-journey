from datetime import datetime, timedelta
from typing import List, Optional

from models.flight import Flight
from services.flight_service import FlightService
from services.journey_service import money

MIN_LAYOVER = timedelta(minutes=60)
MIN_INTERNATIONAL_LAYOVER = timedelta(minutes=90)
MAX_LAYOVER = timedelta(hours=24)


class ConnectionService:
    """Find one-stop journeys between airports without a direct flight."""

    def __init__(self, store_path: str = "data/flights.json"):
        self.flights = FlightService(store_path)

    @staticmethod
    def _minimum_layover(first: Flight, second: Flight) -> timedelta:
        """Return the shortest layover allowed between two flights.

        A flight not marked as domestic or international is treated as
        international, so that a connection is never too short.
        """
        if first.is_international is False and second.is_international is False:
            return MIN_LAYOVER
        return MIN_INTERNATIONAL_LAYOVER

    def _build_journey(self, first: Flight, second: Flight) -> Optional[dict]:
        """Combine two flights, or return None if they do not connect."""
        if first.destination != second.origin:
            return None

        # Known delays are included, as they can break a connection
        departure = first.departure_time + timedelta(minutes=first.delay_minutes)
        connection_arrival = first.arrival_time + timedelta(minutes=first.delay_minutes)
        connection_departure = second.departure_time + timedelta(minutes=second.delay_minutes)
        arrival = second.arrival_time + timedelta(minutes=second.delay_minutes)

        layover = connection_departure - connection_arrival
        if not self._minimum_layover(first, second) <= layover <= MAX_LAYOVER:
            return None

        return {
            "flights": [first, second],
            "connection_airport": first.destination,
            "layover": layover,
            "total_price": float(money(first.price) + money(second.price)),
            "total_time": arrival - departure,
        }

    def _find_connections(
            self, flights: List[Flight], origin: str, destination: str, travel_date, now: datetime
    ) -> List[dict]:
        """Return one-stop journeys leaving on a date, quickest first."""
        first_flights = []
        second_flights = []
        for flight in flights:
            departure = flight.departure_time
            if (
                    departure <= now
                    or flight.seats_available <= 0
                    or flight.status in {"Cancelled", "Departed"}
            ):
                continue
            if flight.origin == origin and departure.date() == travel_date:
                first_flights.append(flight)
            elif flight.destination == destination:
                second_flights.append(flight)

        journeys = []
        for first in first_flights:
            for second in second_flights:
                journey = self._build_journey(first, second)
                if journey is not None:
                    journeys.append(journey)
        return sorted(journeys, key=lambda j: (j["total_time"], j["total_price"]))

    def search_journeys(
            self,
            origin: str,
            destination: str,
            departure_date: str,
            now: Optional[datetime] = None,
    ) -> dict:
        """Search for direct flights, or one-stop journeys if there are none.

        The date uses DD-MM-YYYY and is the day the first flight leaves.
        """
        # 1. Reusing the normal search for validation and direct flights
        current_time = now if now is not None else datetime.now()
        search = self.flights.search_flights(origin, destination, departure_date, now=current_time)
        if not search["success"]:
            return search
        if search["outbound_flights"]:
            return {
                "success": True,
                "direct_flights": search["outbound_flights"],
                "connections": [],
                "message": "",
            }

        # 2. Looking for connections, as there is no direct flight
        try:
            connections = self._find_connections(
                self.flights._load_flights(),
                origin.strip().upper(),
                destination.strip().upper(),
                self.flights._parse_date(departure_date),
                current_time,
            )
        except ValueError as err:
            return {"success": False, "error": str(err)}

        return {
            "success": True,
            "direct_flights": [],
            "connections": connections,
            "message": "" if connections else search["message"],
        }
