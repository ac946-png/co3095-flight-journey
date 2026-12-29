import json
import os
from datetime import datetime

from services.flight_service import FlightService
from services.journey_service import JourneyService


class BookingService(JourneyService):
    """Handle flight bookings."""

    def __init__(self, store_path="data/bookings.json",
                 flights_path="data/flights.json"):
        super().__init__(bookings_path=store_path, flights_path=flights_path)
        self.store_path = store_path
        self.flight_service = FlightService(flights_path)

    def create_booking(self, user_id, flight_id, passengers):
        """Create a booking for a selected flight."""
        pass

    def get_booking(self, booking_reference):
        """Retrieve a booking using its reference."""
        pass

    def get_user_bookings(self, user_id, now=None):
        """Retrieve a user's upcoming and past bookings."""
        if not isinstance(user_id, str) or not user_id.strip():
            return {"success": False, "error": "User ID is required."}

        current_time = now if now is not None else datetime.now()
        upcoming = []
        past = []

        try:
            if os.path.isfile(self.store_path):
                with open(self.store_path, "r", encoding="utf-8") as file:
                    bookings = json.load(file)
            else:
                bookings = []

            if not isinstance(bookings, list):
                raise ValueError("Invalid booking store.")

            user_bookings = [
                booking for booking in bookings
                if booking["user_id"] == user_id
            ]

            if user_bookings:
                flights = {
                    flight.flight_id: flight
                    for flight in self.flight_service._load_flights()
                }

                for booking in user_bookings:
                    flight = flights.get(booking["flight_id"])
                    if flight is None:
                        raise ValueError("Booking references a missing flight.")

                    if flight.departure_time > current_time:
                        upcoming.append(booking)
                    else:
                        past.append(booking)

        except (OSError, ValueError, KeyError, TypeError) as error:
            return {"success": False, "error": str(error)}

        return {
            "success": True,
            "upcoming_bookings": upcoming,
            "past_bookings": past,
            "message": "You have no bookings." if not upcoming and not past else "",
        }

