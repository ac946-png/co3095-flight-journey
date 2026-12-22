from dataclasses import dataclass
from datetime import datetime


@dataclass
class Flight:
    flight_id: str
    origin: str
    destination: str
    departure_time: datetime
    arrival_time: datetime
    price: float
    seat_capacity: int
    seats_available: int
    travel_class: str = "Economy"
    airline: str = ""
    stops: int = 0

    def is_available(self, passenger_count: int) -> bool:
        """Check whether enough seats are available."""
        pass

    def update_availability(self, passenger_count: int) -> None:
        """Update the number of available seats."""
        pass