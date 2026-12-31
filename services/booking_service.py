
import json
import os
import secrets
from datetime import date, datetime

from models.passenger import Passenger
from services.flight_service import FlightService
from services.journey_service import JourneyService, clock, result_method
from services.passport_service import PassportService
from services.pricing_service import PricingService


class BookingService(JourneyService):
    """Handle flight bookings."""

    MAX_PASSENGERS = 9

    def __init__(self, store_path="data/bookings.json",
                 flights_path="data/flights.json"):
        super().__init__(bookings_path=store_path, flights_path=flights_path)
        self.store_path = store_path
        self.flight_service = FlightService(flights_path)
        self.passport_service = PassportService()

    @result_method
    def create_booking(self, user_id, flight_id, passengers, now=None):
        """Create a booking for a selected flight."""

        # 1. Validate the customer and booking details
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("You must be logged in to create a booking.")

        if not isinstance(flight_id, str) or not flight_id.strip():
            raise ValueError("A valid flight ID is required.")

        if not isinstance(passengers, list) or not passengers:
            raise ValueError("At least one passenger is required.")

        if len(passengers) > self.MAX_PASSENGERS:
            raise ValueError("A maximum of 9 passengers is allowed per booking.")

        for passenger in passengers:
            if not isinstance(passenger, Passenger):
                raise ValueError("Invalid passenger details.")

        current_time = clock(now)

        # 2. Load the booking and flight records
        bookings = self._read(self.bookings_path)
        original_bookings = list(bookings)
        flights = self._read(self.flights_path)

        flight_record = self._flight(flights, flight_id)

        # 3. Check that the flight has not departed or been cancelled
        flight_status = self._status(flight_record, current_time)

        if flight_status in {"Cancelled", "Departed"}:
            raise ValueError("The flight is no longer available to book.")

        # 4. Load the selected flight
        flight = next(
            (
                item for item in self.flight_service._load_flights()
                if item.flight_id == flight_id
            ),
            None,
        )

        if flight is None:
            raise ValueError("Flight not found.")

        travel_date = flight.departure_time.date()

        # 5. Validate passenger details and passports
        passenger_records = []

        for passenger in passengers:
            if (
                isinstance(passenger.date_of_birth, datetime)
                or not isinstance(passenger.date_of_birth, date)
            ):
                raise ValueError("Each passenger must have a valid date of birth.")

            if not passenger.validate_details(travel_date):
                raise ValueError(
                    "Passenger details are invalid. Check the name, "
                    "date of birth and nationality."
                )

            passport_result = self.passport_service.validate_passport_number(
                passenger.passport_number,
                passenger.nationality,
            )

            if not passport_result["success"]:
                raise ValueError(passport_result["error"])

            passenger_records.append({
                "passenger_id": passenger.passenger_id.strip(),
                "first_name": passenger.first_name.strip(),
                "last_name": passenger.last_name.strip(),
                "date_of_birth": passenger.date_of_birth.isoformat(),
                "nationality": passport_result["nationality"],
                "passport_number": passport_result["passport_number"],
                "passenger_type": passenger.get_passenger_type(travel_date),
                "seat": passenger.seat,
            })

        # 6. Check that enough seats are available
        passenger_total = len(passengers)
        available_seats = flight_record.get("seats_available")

        if (
            isinstance(available_seats, bool)
            or not isinstance(available_seats, int)
            or available_seats < 0
        ):
            raise ValueError("Flight seat availability is invalid.")

        if available_seats < passenger_total:
            raise ValueError("Not enough seats available for this booking.")

        # 7. Calculate the booking price
        pricing = PricingService().calculate_total(
            flight,
            passengers,
            now=current_time,
        )

        if not pricing["success"]:
            raise ValueError(pricing["error"])

        # 8. Generate a unique six-character booking reference
        reference_characters = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

        while True:
            booking_reference = "".join(
                secrets.choice(reference_characters)
                for _ in range(6)
            )

            if not any(
                booking.get("booking_reference") == booking_reference
                for booking in bookings
            ):
                break

        # 9. Create the booking with Pending status
        booking = {
            "booking_reference": booking_reference,
            "user_id": user_id.strip(),
            "flight_id": flight_id,
            "passengers": passenger_records,
            "total_price": pricing["total_price"],
            "status": "Pending",
            "created_at": current_time.isoformat(),
            "fare_type": flight.travel_class.lower(),
            "checked_in": False,
        }

        # 10. Reserve seats and save both records
        flight_record["seats_available"] -= passenger_total
        bookings.append(booking)

        self._save(bookings, flights, original_bookings)

        return {"booking": booking}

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