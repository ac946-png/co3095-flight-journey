from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional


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
    status: str = "Scheduled"
    delay_minutes: int = 0
    gate: str = ""
    is_international: Optional[bool] = None

    @property
    def duration(self) -> timedelta:
        """Return the journey time from departure to arrival."""
        return self.arrival_time - self.departure_time

    def is_available(self, passenger_count: int) -> bool:
        """Check whether enough seats are available."""
        pass

    def update_availability(self, passenger_count: int) -> None:
        """Update the number of available seats."""
        pass
