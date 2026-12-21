from dataclasses import dataclass, field
from datetime import datetime
from typing import List

from models.passenger import Passenger


@dataclass
class Booking:
    booking_reference: str
    user_id: str
    flight_id: str
    passengers: List[Passenger]
    total_price: float
    status: str = "Confirmed"
    created_at: datetime = field(default_factory=datetime.now)

    def add_passenger(self, passenger: Passenger) -> None:
        """Add a passenger to the booking."""
        pass

    def remove_passenger(self, passenger_id: str) -> bool:
        """Remove a passenger from the booking."""
        pass

    def get_passenger_count(self) -> int:
        """Return the number of passengers."""
        pass

    def cancel_booking(self) -> None:
        """Cancel the booking."""
        pass