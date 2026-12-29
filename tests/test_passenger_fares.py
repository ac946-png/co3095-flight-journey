import unittest
from datetime import date, datetime, timedelta

from models.flight import Flight
from models.passenger import Passenger
from services.pricing_service import PricingService

NOW = datetime(2027, 1, 1, 12, 0)
DEPARTURE = datetime(2027, 6, 15, 9, 0)


def make_flight(price=100.0, departure=DEPARTURE):
    return Flight("F1", "LHR", "JFK", departure, departure + timedelta(hours=8), price, 100, 100)


def make_passenger(date_of_birth, passenger_id="P1"):
    return Passenger(passenger_id, "Sam", "Smith", date_of_birth, "123456789")


class TestPassengerFares(unittest.TestCase):
    def setUp(self):
        self.pricing = PricingService()

    def total(self, *births, flight=None, travel_class=None, now=NOW):
        passengers = [make_passenger(born, f"P{i}") for i, born in enumerate(births, 1)]
        return self.pricing.calculate_total(flight or make_flight(), passengers, travel_class, now)

    def test_age_boundaries_on_the_travel_date(self):
        cases = [
            (date(2027, 6, 15), "Infant", 10),   # born on the travel date
            (date(2025, 6, 16), "Infant", 10),   # turns 2 the day after
            (date(2025, 6, 15), "Child", 75),    # turns 2 on the day
            (date(2015, 6, 16), "Child", 75),    # turns 12 the day after
            (date(2015, 6, 15), "Adult", 100),   # turns 12 on the day
            (date(1980, 1, 1), "Adult", 100),
        ]
        for born, fare_type, fare in cases:
            with self.subTest(born=born):
                result = self.total(born)
                self.assertEqual(result["passenger_fares"][0]["fare_type"], fare_type)
                self.assertEqual(result["total_price"], fare)

    def test_age_uses_travel_date_not_booking_date(self):
        # Aged 11 when booking on 1 January, but 12 by the flight in June
        self.assertEqual(self.total(date(2015, 3, 1))["passenger_fares"][0]["fare_type"], "Adult")

    def test_leap_day_birthday(self):
        born = date(2024, 2, 29)
        before = make_flight(departure=datetime(2026, 2, 28, 9, 0))
        after = make_flight(departure=datetime(2026, 3, 1, 9, 0))
        booked = datetime(2026, 1, 1)
        self.assertEqual(self.total(born, flight=before, now=booked)["total_price"], 10)
        self.assertEqual(self.total(born, flight=after, now=booked)["total_price"], 75)

    def test_family_total_is_summed(self):
        result = self.total(date(1985, 1, 1), date(1986, 1, 1), date(2020, 1, 1), date(2026, 9, 1))
        self.assertTrue(result["success"])
        self.assertEqual(result["total_price"], 285)
        self.assertEqual([p["passenger_id"] for p in result["passenger_fares"]], ["P1", "P2", "P3", "P4"])

    def test_child_fare_uses_the_dynamic_fare(self):
        # 100 x 2.5 business x 1.5 last-minute = 375, and a child pays 75%
        result = self.total(date(2020, 1, 1), travel_class="Business", now=DEPARTURE - timedelta(days=1))
        self.assertEqual(result["total_price"], 281.25)

    def test_total_matches_the_rounded_fares(self):
        result = self.total(date(2026, 9, 1), date(2026, 9, 1), flight=make_flight(price=99.95))
        self.assertEqual([p["fare"] for p in result["passenger_fares"]], [10.0, 10.0])
        self.assertEqual(result["total_price"], 20.0)

    def test_rejects_invalid_passengers(self):
        self.assertFalse(self.total()["success"])
        for born in [date(2027, 6, 16), "2020-01-01", None]:
            with self.subTest(born=born):
                self.assertIn("birth", self.total(born)["error"])

    def test_rejects_a_flight_that_cannot_be_priced(self):
        self.assertIn("no longer available", self.total(date(1985, 1, 1), now=DEPARTURE)["error"])
        self.assertIn("cabin", self.total(date(1985, 1, 1), travel_class="Cargo")["error"])


if __name__ == "__main__":
    unittest.main()
