from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from models.flight import Flight
from models.passenger import Passenger
from services.journey_service import money, result_method

CLASS_MULTIPLIERS = {
    "economy": Decimal("1"),
    "premium economy": Decimal("1.5"),
    "business": Decimal("2.5"),
    "first": Decimal("4"),
}
LATE_BOOKING_SURCHARGE = Decimal("0.20")  # under 14 days before departure
LAST_MINUTE_SURCHARGE = Decimal("0.50")  # under 3 days before departure
DEMAND_SURCHARGE = Decimal("0.25")  # fewer than 20% of seats left

INFANT_RATE = Decimal("0.10")  # under 2
CHILD_RATE = Decimal("0.75")  # 2 to 11
ADULT_RATE = Decimal("1")  # 12 and over


class PricingService:
    """Handle booking prices and promotional discounts."""

    @result_method
    def calculate_fare(
            self,
            flight: Flight,
            travel_class: Optional[str] = None,
            now: Optional[datetime] = None,
    ) -> dict:
        """Calculate the current adult fare for one seat on a flight.

        The flight's price is the base fare. The cabin is the flight's own
        unless travel_class is given.
        """
        # 1. Validating the flight and the cabin class
        base_fare = money(flight.price)
        cabin = travel_class if travel_class is not None else flight.travel_class
        cabin = " ".join(cabin.lower().split()) if isinstance(cabin, str) else ""
        if cabin == "premium":
            cabin = "premium economy"
        if cabin not in CLASS_MULTIPLIERS:
            raise ValueError("Unknown cabin class.")
        if flight.seat_capacity <= 0:
            raise ValueError("Flight capacity must be greater than 0.")

        time_left = flight.departure_time - (now if now is not None else datetime.now())
        if time_left <= timedelta(0) or flight.status in {"Cancelled", "Departed"}:
            raise ValueError("The flight is no longer available to book.")

        # 2. Working out the surcharges (only the higher late-booking one applies)
        late_surcharge = Decimal(0)
        if time_left < timedelta(days=3):
            late_surcharge = LAST_MINUTE_SURCHARGE
        elif time_left < timedelta(days=14):
            late_surcharge = LATE_BOOKING_SURCHARGE

        demand_surcharge = Decimal(0)
        if flight.seats_available * 5 < flight.seat_capacity:
            demand_surcharge = DEMAND_SURCHARGE

        # 3. Combining them, and never charging less than the base fare
        multiplier = CLASS_MULTIPLIERS[cabin]
        fare = base_fare * multiplier * (1 + late_surcharge) * (1 + demand_surcharge)
        fare = max(base_fare, fare.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

        return {
            "fare": float(fare),
            "base_fare": float(base_fare),
            "travel_class": cabin.title(),
            "class_multiplier": float(multiplier),
            "late_surcharge": float(late_surcharge),
            "demand_surcharge": float(demand_surcharge),
        }

    @staticmethod
    def _passenger_rate(date_of_birth: date, travel_date: date) -> tuple:
        """Return the fare type and rate for a passenger's age on the travel date."""
        if not isinstance(date_of_birth, date):
            raise ValueError("Each passenger must have a valid date of birth.")
        if date_of_birth > travel_date:
            raise ValueError("Date of birth cannot be after the travel date.")

        age = travel_date.year - date_of_birth.year
        if (travel_date.month, travel_date.day) < (date_of_birth.month, date_of_birth.day):
            age -= 1

        if age < 2:
            return "Infant", INFANT_RATE
        if age < 12:
            return "Child", CHILD_RATE
        return "Adult", ADULT_RATE

    @result_method
    def calculate_total(
            self,
            flight: Flight,
            passengers: List[Passenger],
            travel_class: Optional[str] = None,
            now: Optional[datetime] = None,
    ) -> dict:
        """Calculate the total booking price, with child and infant fares."""
        if not passengers:
            raise ValueError("At least one passenger is required.")

        adult_fare = self.calculate_fare(flight, travel_class, now)
        if not adult_fare["success"]:
            raise ValueError(adult_fare["error"])

        # Each fare is rounded before adding up, so the total matches the list
        total = Decimal(0)
        passenger_fares = []
        for passenger in passengers:
            fare_type, rate = self._passenger_rate(
                passenger.date_of_birth, flight.departure_time.date()
            )
            fare = (money(adult_fare["fare"]) * rate).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            total += fare
            passenger_fares.append({
                "passenger_id": passenger.passenger_id,
                "fare_type": fare_type,
                "fare": float(fare),
            })

        return {"total_price": float(total), "passenger_fares": passenger_fares}

    def apply_promo_code(self, total_price, promo_code):
        """Apply a promotional discount."""
        pass

    def calculate_loyalty_discount(self, total_price, points):
        """Calculate a discount using loyalty points."""
        pass