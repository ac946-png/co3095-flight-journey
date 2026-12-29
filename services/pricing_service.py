from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from models.flight import Flight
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

    def calculate_total(self, flight, passengers):
        """Calculate the total booking price."""
        pass

    def apply_promo_code(self, total_price, promo_code):
        """Apply a promotional discount."""
        pass

    def calculate_loyalty_discount(self, total_price, points):
        """Calculate a discount using loyalty points."""
        pass