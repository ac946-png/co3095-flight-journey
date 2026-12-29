import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from unittest.mock import patch

from frontend.cli import FlightJourneyCLI
from services.connection_service import ConnectionService

NOW = datetime(2027, 1, 1, 12, 0)
LANDING = datetime(2027, 1, 10, 12, 0)  # when the first flight reaches AMS


def flight(flight_id, origin, destination, departure, hours=2, price=100.0, **extra):
    return {
        "flight_id": flight_id, "origin": origin, "destination": destination,
        "departure_time": departure.isoformat(),
        "arrival_time": (departure + timedelta(hours=hours)).isoformat(),
        "price": price, "seat_capacity": 100, "seats_available": 50,
        "is_international": False, **extra,
    }


def first_leg(flight_id="A", **extra):
    return flight(flight_id, "LHR", "AMS", LANDING - timedelta(hours=2), **extra)


def second_leg(layover, flight_id="B", origin="AMS", **extra):
    return flight(flight_id, origin, "JFK", LANDING + timedelta(minutes=layover), hours=8, **extra)


class TestConnectionService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "flights.json")
        self.service = ConnectionService(self.path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def search(self, *flights, origin="LHR", destination="JFK", day="10-01-2027", now=NOW):
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump(flights, file)
        return self.service.search_journeys(origin, destination, day, now=now)

    def routes(self, *flights, **kwargs):
        result = self.search(*flights, **kwargs)
        self.assertTrue(result["success"], result)
        return [[f.flight_id for f in j["flights"]] for j in result["connections"]]

    def test_one_stop_journey_shows_price_and_time(self):
        result = self.search(first_leg(price=99.99), second_leg(120, price=250.02), origin=" lhr ")
        journey = result["connections"][0]
        self.assertEqual(journey["connection_airport"], "AMS")
        self.assertEqual(journey["layover"], timedelta(hours=2))
        self.assertEqual(journey["total_price"], 350.01)
        self.assertEqual(journey["total_time"], timedelta(hours=12))
        self.assertEqual(result["message"], "")

    def test_domestic_layover_boundaries(self):
        for minutes, allowed in [(59, False), (60, True), (24 * 60, True), (24 * 60 + 1, False), (-30, False)]:
            with self.subTest(minutes=minutes):
                self.assertEqual(self.routes(first_leg(), second_leg(minutes)), [["A", "B"]] if allowed else [])

    def test_international_layover_applies_if_either_flight_is_international(self):
        for first, second in [(True, False), (False, True), (True, True), (None, False)]:
            with self.subTest(first=first, second=second):
                legs = lambda minutes: (first_leg(is_international=first),
                                        second_leg(minutes, is_international=second))
                self.assertEqual(self.routes(*legs(89)), [])
                self.assertEqual(self.routes(*legs(90)), [["A", "B"]])

    def test_connection_must_be_at_the_same_airport(self):
        self.assertEqual(self.routes(first_leg(), second_leg(120, origin="CDG")), [])

    def test_direct_flight_is_preferred(self):
        direct = flight("D", "LHR", "JFK", LANDING)
        result = self.search(first_leg(), second_leg(120), direct)
        self.assertEqual([f.flight_id for f in result["direct_flights"]], ["D"])
        self.assertEqual(result["connections"], [])

    def test_connections_are_shown_if_the_direct_flight_is_unavailable(self):
        for extra in [{"status": "Cancelled"}, {"seats_available": 0}]:
            with self.subTest(extra=extra):
                direct = flight("D", "LHR", "JFK", LANDING, **extra)
                self.assertEqual(self.routes(first_leg(), second_leg(120), direct), [["A", "B"]])

    def test_unavailable_flights_are_not_used(self):
        for extra in [{"status": "Cancelled"}, {"status": "Departed"}, {"seats_available": 0}]:
            with self.subTest(extra=extra):
                self.assertEqual(self.routes(first_leg(**extra), second_leg(120)), [])
                self.assertEqual(self.routes(first_leg(), second_leg(120, **extra)), [])
        self.assertEqual(self.routes(first_leg(), second_leg(120), now=LANDING - timedelta(hours=1)), [])

    def test_delays_are_included(self):
        self.assertEqual(self.routes(first_leg(delay_minutes=61), second_leg(120)), [])
        result = self.search(first_leg(), second_leg(120, delay_minutes=30))
        self.assertEqual(result["connections"][0]["layover"], timedelta(minutes=150))
        self.assertEqual(result["connections"][0]["total_time"], timedelta(hours=12, minutes=30))

    def test_first_flight_must_leave_on_the_chosen_date(self):
        self.assertEqual(self.routes(first_leg(), second_leg(120), day="09-01-2027"), [])
        # The second flight may leave the next day
        self.assertEqual(self.routes(first_leg(), second_leg(18 * 60)), [["A", "B"]])

    def test_quickest_then_cheapest_first(self):
        self.assertEqual(
            self.routes(first_leg(), second_leg(300, "SLOW"), second_leg(120, "DEAR", price=300),
                        second_leg(120, "CHEAP")),
            [["A", "CHEAP"], ["A", "DEAR"], ["A", "SLOW"]],
        )

    def test_message_when_there_are_no_journeys(self):
        self.assertIn("No flights found from LHR to JFK", self.search()["message"])

    def test_rejects_invalid_searches(self):
        self.assertFalse(self.search(origin="JFK")["success"])
        self.assertFalse(self.search(destination="J1")["success"])
        self.assertIn("past", self.search(day="31-12-2026")["error"])
        self.assertFalse(self.search({"flight_id": "broken"})["success"])

    def test_cli_shows_price_and_total_time(self):
        self.search(first_leg(), second_leg(125))
        result = self.service.search_journeys("LHR", "JFK", "10-01-2027", now=NOW)
        output = io.StringIO()
        with patch("frontend.cli.ConnectionService") as service, redirect_stdout(output):
            service.return_value.search_journeys.return_value = result
            FlightJourneyCLI().search_journeys("LHR", "JFK", "10-01-2027")
        self.assertEqual(
            output.getvalue().strip(),
            "A + B | Via AMS (layover 2h 05m) | £200.00 | Total time: 12h 05m",
        )


if __name__ == "__main__":
    unittest.main()
