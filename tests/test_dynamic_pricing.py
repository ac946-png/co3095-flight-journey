import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from models.flight import Flight
from services.pricing_service import CLASS_MULTIPLIERS, PricingService

NOW = datetime(2027, 1, 1, 12, 0)


def make_flight(price=100.0, time_left=timedelta(days=30), seats=100, capacity=100, **extra):
    departure = NOW + time_left
    return Flight("F1", "LHR", "JFK", departure, departure + timedelta(hours=8),
                  price, capacity, seats, **extra)


class TestDynamicPricing(unittest.TestCase):
    def setUp(self):
        self.pricing = PricingService()

    def fare(self, travel_class=None, **flight):
        result = self.pricing.calculate_fare(make_flight(**flight), travel_class, now=NOW)
        self.assertTrue(result["success"], result)
        return result["fare"]

    def test_cabin_class_multipliers(self):
        cases = [("Economy", 100), ("Premium Economy", 150), (" premium ", 150),
                 ("BUSINESS", 250), ("First", 400)]
        for cabin, expected in cases:
            with self.subTest(cabin=cabin):
                self.assertEqual(self.fare(cabin), expected)

    def test_uses_the_flights_own_cabin_by_default(self):
        self.assertEqual(self.fare(travel_class=None), 100)
        result = self.pricing.calculate_fare(make_flight(travel_class="Business"), now=NOW)
        self.assertEqual(result["fare"], 250)
        self.assertEqual(result["travel_class"], "Business")

    def test_late_booking_surcharge_boundaries(self):
        second = timedelta(seconds=1)
        cases = [
            (timedelta(days=14), 100),
            (timedelta(days=14) - second, 120),
            (timedelta(days=3), 120),
            (timedelta(days=3) - second, 150),
            (second, 150),
        ]
        for time_left, expected in cases:
            with self.subTest(time_left=time_left):
                self.assertEqual(self.fare(time_left=time_left), expected)

    def test_demand_surcharge_boundaries(self):
        for seats, expected in [(100, 100), (20, 100), (19, 125), (0, 125), (-2, 125)]:
            with self.subTest(seats=seats):
                self.assertEqual(self.fare(seats=seats), expected)

    def test_all_factors_combine_with_a_breakdown(self):
        result = self.pricing.calculate_fare(
            make_flight(time_left=timedelta(days=2), seats=10), "Business", now=NOW
        )
        self.assertEqual(result, {
            "success": True,
            "fare": 468.75,  # 100 x 2.5 x 1.5 x 1.25
            "base_fare": 100.0,
            "travel_class": "Business",
            "class_multiplier": 2.5,
            "late_surcharge": 0.5,
            "demand_surcharge": 0.25,
        })

    def test_rounds_to_the_nearest_penny(self):
        self.assertEqual(self.fare("Premium", price=33.35), 50.03)  # 50.025

    def test_price_is_never_below_the_base_fare(self):
        with patch.dict(CLASS_MULTIPLIERS, {"economy": Decimal("0.5")}):
            self.assertEqual(self.fare("Economy"), 100)

    def test_rejects_flights_that_cannot_be_booked(self):
        for flight in [
            make_flight(time_left=timedelta(0)),
            make_flight(time_left=timedelta(days=-1)),
            make_flight(status="Cancelled"),
            make_flight(status="Departed"),
        ]:
            with self.subTest(flight=flight):
                self.assertFalse(self.pricing.calculate_fare(flight, now=NOW)["success"])

    def test_rejects_invalid_values(self):
        for cabin in ["", "Cargo", 5]:
            with self.subTest(cabin=cabin):
                result = self.pricing.calculate_fare(make_flight(), cabin, now=NOW)
                self.assertIn("cabin", result["error"])
        for bad in [{"price": -1}, {"price": float("nan")}, {"price": "100"}, {"capacity": 0}]:
            with self.subTest(bad=bad):
                self.assertFalse(self.pricing.calculate_fare(make_flight(**bad), now=NOW)["success"])


if __name__ == "__main__":
    unittest.main()
