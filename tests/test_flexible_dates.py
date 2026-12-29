import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from unittest.mock import patch

from frontend.cli import FlightJourneyCLI
from services.flight_service import FlightService

NOW = datetime(2027, 1, 1, 12, 0)


def flight(flight_id, day, price, hour=15, **extra):
    departure = datetime(2027, 1, day, hour)
    return {
        "flight_id": flight_id, "origin": "LHR", "destination": "JFK",
        "departure_time": departure.isoformat(),
        "arrival_time": (departure + timedelta(hours=8)).isoformat(),
        "price": price, "seat_capacity": 100, "seats_available": 50, **extra,
    }


class TestFlexibleDates(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "flights.json")
        self.service = FlightService(self.path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def search(self, *flights, day="10-01-2027", origin="LHR", now=NOW):
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump(flights, file)
        return self.service.search_flexible_dates(origin, "JFK", day, now=now)

    def fares(self, *flights, **kwargs):
        return {day["date"][:2]: day["cheapest_fare"] for day in self.search(*flights, **kwargs)["days"]}

    def test_shows_cheapest_fare_for_each_day_and_marks_empty_days(self):
        result = self.search(
            flight("TOO-EARLY", 6, 1), flight("FIRST", 7, 300),
            flight("DEAR", 10, 250), flight("CHEAP", 10, 200),
            flight("LAST", 13, 150), flight("TOO-LATE", 14, 1),
            origin=" lhr ",
        )
        self.assertEqual([day["date"] for day in result["days"]],
                         [f"{day:02d}-01-2027" for day in range(7, 14)])
        self.assertEqual([day["cheapest_fare"] for day in result["days"]],
                         [300, None, None, 200, None, None, 150])
        self.assertEqual([day["available"] for day in result["days"]],
                         [True, False, False, True, False, False, True])
        self.assertEqual(result["days"][3]["flight"].flight_id, "CHEAP")
        self.assertEqual(result["message"], "")

    def test_equal_fares_go_to_the_earliest_flight(self):
        result = self.search(flight("LATE", 10, 200, hour=18), flight("EARLY", 10, 200, hour=7))
        self.assertEqual(result["days"][3]["flight"].flight_id, "EARLY")

    def test_skips_past_dates(self):
        self.assertEqual(list(self.fares(day="02-01-2027")), ["01", "02", "03", "04", "05"])
        self.assertEqual(list(self.fares(day="01-01-2027")), ["01", "02", "03", "04"])

    def test_ignores_flights_that_cannot_be_booked(self):
        fares = self.fares(
            flight("GONE", 1, 50, hour=9), flight("FULL", 2, 50, seats_available=0),
            flight("CANCELLED", 3, 50, status="Cancelled"), flight("OK", 4, 90),
            day="01-01-2027",
        )
        self.assertEqual(fares, {"01": None, "02": None, "03": None, "04": 90})

    def test_crosses_month_and_year_ends(self):
        result = self.search(day="01-01-2027", now=datetime(2026, 12, 1))
        self.assertEqual(result["days"][0]["date"], "29-12-2026")
        self.assertEqual(result["days"][-1]["date"], "04-01-2027")

    def test_message_when_every_day_is_empty(self):
        result = self.search()
        self.assertEqual(len(result["days"]), 7)
        self.assertEqual(result["message"],
                         "No flights found from LHR to JFK within 3 days of 10-01-2027.")

    def test_rejects_invalid_searches(self):
        self.assertIn("past", self.search(day="31-12-2026")["error"])
        self.assertIn("DD-MM-YYYY", self.search(day="2027-01-10")["error"])
        self.assertIn("different", self.search(origin="JFK")["error"])
        self.assertFalse(self.search({"flight_id": "broken"})["success"])

    def test_cli_shows_fares_and_marks_days_without_flights(self):
        result = self.search(flight("A", 1, 200), flight("B", 3, 99.5), day="01-01-2027")
        output = io.StringIO()
        with patch("frontend.cli.FlightService") as service, redirect_stdout(output):
            service.return_value.search_flexible_dates.return_value = result
            FlightJourneyCLI().search_flexible_dates("LHR", "JFK", "01-01-2027")
        self.assertEqual(output.getvalue().splitlines(), [
            "01-01-2027 | £200.00", "02-01-2027 | No flights",
            "03-01-2027 | £99.50", "04-01-2027 | No flights",
        ])


if __name__ == "__main__":
    unittest.main()
