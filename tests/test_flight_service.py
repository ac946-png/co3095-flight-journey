import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta

from models.flight import Flight
from services.flight_service import FlightService


def flight_record(flight_id, origin="LHR", destination="JFK",
                  departure="2027-01-10T09:00:00", arrival="2027-01-10T17:00:00", **extra):
    record = {
        "flight_id": flight_id,
        "origin": origin,
        "destination": destination,
        "departure_time": departure,
        "arrival_time": arrival,
        "price": 300.0,
        "seat_capacity": 100,
        "seats_available": 50,
        "airline": "British Airways",
        "stops": 0,
    }
    record.update(extra)
    return record


def make_flight(flight_id, price=100.0, hour=9, minute=0, hours=2, airline="British Airways", stops=0):
    departure = datetime(2027, 1, 10, hour, minute)
    return Flight(
        flight_id=flight_id,
        origin="LHR",
        destination="JFK",
        departure_time=departure,
        arrival_time=departure + timedelta(hours=hours),
        price=price,
        seat_capacity=100,
        seats_available=50,
        airline=airline,
        stops=stops,
    )


def ids(flights):
    return [flight.flight_id for flight in flights]


class TestSearchFlights(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "flights.json")
        self.service = FlightService(store_path=self.store_path)
        self.now = datetime(2027, 1, 10, 8, 0)
        self.save([
            flight_record("OUT"),
            flight_record("BACK", "JFK", "LHR", "2027-01-15T09:00:00", "2027-01-15T16:00:00"),
            flight_record("OTHER-DAY", departure="2027-01-11T09:00:00", arrival="2027-01-11T17:00:00"),
            flight_record("OTHER-ROUTE", destination="CDG"),
            flight_record("FULL", seats_available=0),
            flight_record("DEPARTED", departure="2027-01-10T07:00:00"),
        ])

    def tearDown(self):
        self.temp_dir.cleanup()

    def save(self, data):
        with open(self.store_path, "w", encoding="utf-8") as file:
            json.dump(data, file)

    def search(self, origin="LHR", destination="JFK", departure="10-01-2027", return_date=None):
        return self.service.search_flights(origin, destination, departure, return_date, now=self.now)

    def test_one_way_returns_only_bookable_matches(self):
        result = self.search(" lhr ", "jfk")
        self.assertTrue(result["success"])
        self.assertEqual(ids(result["outbound_flights"]), ["OUT"])
        self.assertEqual(result["return_flights"], [])
        self.assertEqual(result["message"], "")
        self.assertEqual(result["outbound_flights"][0].duration, timedelta(hours=8))

    def test_return_search_finds_both_directions(self):
        result = self.search(return_date="15-01-2027")
        self.assertEqual(ids(result["outbound_flights"]), ["OUT"])
        self.assertEqual(ids(result["return_flights"]), ["BACK"])
        self.assertEqual(result["message"], "")

    def test_rejects_invalid_airport_codes(self):
        for code in ["", "LH", "LHRR", "L1R", "L R", None, 123]:
            with self.subTest(code=code):
                self.assertIn("Origin", self.search(origin=code)["error"])
                self.assertIn("Destination", self.search(destination=code)["error"])

    def test_rejects_same_origin_and_destination(self):
        self.assertIn("different", self.search("LHR", "lhr")["error"])

    def test_rejects_past_and_invalid_departure_dates(self):
        self.assertIn("past", self.search(departure="09-01-2027")["error"])
        for bad_date in ["", "10/01/2027", "2027-01-10", "30-02-2027", None]:
            with self.subTest(date=bad_date):
                self.assertIn("DD-MM-YYYY", self.search(departure=bad_date)["error"])

    def test_rejects_invalid_or_earlier_return_date(self):
        self.assertIn("DD-MM-YYYY", self.search(return_date="")["error"])
        self.assertIn("before", self.search(departure="12-01-2027", return_date="11-01-2027")["error"])

    def test_same_day_return_is_allowed(self):
        self.assertTrue(self.search(return_date="10-01-2027")["success"])

    def test_message_when_no_flights_match(self):
        result = self.search("LHR", "SYD")
        self.assertTrue(result["success"])
        self.assertEqual(result["outbound_flights"], [])
        self.assertEqual(result["message"], "No flights found from LHR to SYD on 10-01-2027.")

    def test_message_names_only_the_direction_without_flights(self):
        result = self.search(return_date="16-01-2027")
        self.assertEqual(ids(result["outbound_flights"]), ["OUT"])
        self.assertEqual(result["message"], "No flights found from JFK to LHR on 16-01-2027.")

    def test_missing_store_gives_no_flights_message(self):
        os.remove(self.store_path)
        result = self.search()
        self.assertTrue(result["success"])
        self.assertIn("No flights found", result["message"])

    def test_rejects_corrupt_store(self):
        bad_stores = [
            {"flights": []},
            ["not a flight"],
            [{"flight_id": "X"}],
            [flight_record("X", departure="tomorrow")],
            [flight_record("X", departure="2027-01-10T09:00:00+00:00")],
        ]
        for data in bad_stores:
            with self.subTest(data=data):
                self.save(data)
                self.assertFalse(self.search()["success"])

        with open(self.store_path, "w", encoding="utf-8") as file:
            file.write("{not valid json")
        self.assertIn("invalid JSON", self.search()["error"])


class TestFilterFlights(unittest.TestCase):
    def setUp(self):
        self.service = FlightService()
        self.flights = [
            make_flight("A", price=100, hour=6, stops=0, airline="British Airways"),
            make_flight("B", price=200, hour=12, stops=1, airline="Delta"),
            make_flight("C", price=300, hour=18, stops=2, airline="Delta"),
        ]

    def test_each_filter_with_inclusive_limits(self):
        cases = [
            ({"min_price": 200}, ["B", "C"]),
            ({"max_price": 200}, ["A", "B"]),
            ({"min_price": 200, "max_price": 200}, ["B"]),
            ({"max_stops": 0}, ["A"]),
            ({"max_stops": 1}, ["A", "B"]),
            ({"airline": " delta "}, ["B", "C"]),
            ({"earliest_departure": "12:00"}, ["B", "C"]),
            ({"latest_departure": "12:00"}, ["A", "B"]),
        ]
        for filters, expected in cases:
            with self.subTest(filters=filters):
                result = self.service.filter_flights(self.flights, **filters)
                self.assertTrue(result["success"])
                self.assertEqual(ids(result["flights"]), expected)

    def test_filters_can_be_combined(self):
        result = self.service.filter_flights(
            self.flights, min_price=150, max_price=350, max_stops=1,
            airline="Delta", earliest_departure="10:00", latest_departure="20:00",
        )
        self.assertEqual(ids(result["flights"]), ["B"])

    def test_clearing_filters_restores_all_results(self):
        self.assertEqual(
            ids(self.service.filter_flights(self.flights, max_price=100)["flights"]), ["A"]
        )
        self.assertEqual(ids(self.service.filter_flights(self.flights)["flights"]), ["A", "B", "C"])

    def test_message_when_nothing_matches(self):
        result = self.service.filter_flights(self.flights, airline="Ryanair")
        self.assertTrue(result["success"])
        self.assertEqual(result["flights"], [])
        self.assertIn("No flights match", result["message"])

    def test_rejects_invalid_filters(self):
        bad_filters = [
            {"min_price": 300, "max_price": 200},
            {"min_price": -1},
            {"max_price": -0.01},
            {"min_price": "100"},
            {"max_price": float("nan")},
            {"max_price": True},
            {"max_stops": -1},
            {"max_stops": 1.5},
            {"airline": "  "},
            {"earliest_departure": "25:00"},
            {"latest_departure": "9am"},
            {"earliest_departure": "18:00", "latest_departure": "06:00"},
        ]
        for filters in bad_filters:
            with self.subTest(filters=filters):
                result = self.service.filter_flights(self.flights, **filters)
                self.assertFalse(result["success"])
                self.assertTrue(result["error"])


class TestSortFlights(unittest.TestCase):
    def setUp(self):
        self.service = FlightService()
        # LATE and EARLY tie on both price and duration
        self.flights = [
            make_flight("LATE", price=200, hour=15, hours=3),
            make_flight("CHEAP", price=100, hour=12, hours=5),
            make_flight("EARLY", price=200, hour=7, hours=3),
            make_flight("DEAR", price=300, hour=10, hours=1),
        ]

    def test_sorts_in_both_directions_with_ties_by_departure(self):
        cases = [
            ("price", False, ["CHEAP", "EARLY", "LATE", "DEAR"]),
            ("price", True, ["DEAR", "EARLY", "LATE", "CHEAP"]),
            ("duration", False, ["DEAR", "EARLY", "LATE", "CHEAP"]),
            ("duration", True, ["CHEAP", "EARLY", "LATE", "DEAR"]),
            ("departure_time", False, ["EARLY", "DEAR", "CHEAP", "LATE"]),
            ("departure_time", True, ["LATE", "CHEAP", "DEAR", "EARLY"]),
        ]
        for sort_by, descending, expected in cases:
            with self.subTest(sort_by=sort_by, descending=descending):
                result = self.service.sort_flights(self.flights, sort_by, descending)
                self.assertTrue(result["success"])
                self.assertEqual(ids(result["flights"]), expected)

    def test_does_not_change_the_given_list(self):
        self.service.sort_flights(self.flights, "price")
        self.assertEqual(ids(self.flights), ["LATE", "CHEAP", "EARLY", "DEAR"])

    def test_empty_results_can_be_sorted(self):
        self.assertEqual(self.service.sort_flights([], "price")["flights"], [])

    def test_rejects_invalid_sort_keys(self):
        for sort_by in ["", "airline", None, 1]:
            with self.subTest(sort_by=sort_by):
                self.assertFalse(self.service.sort_flights(self.flights, sort_by)["success"])


if __name__ == "__main__":
    unittest.main()
