import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from frontend.cli import FlightJourneyCLI
from services.booking_service import BookingService


class TestViewBookings(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        directory = Path(self.temp.name)
        self.bookings_path = directory / "bookings.json"
        self.flights_path = directory / "flights.json"
        self.now = datetime(2026, 12, 29, 12)
        self.service = BookingService(self.bookings_path, self.flights_path)

        self.flights_path.write_text(json.dumps([
            self.flight("F1", "2026-12-30"),
            self.flight("F2", "2026-12-28"),
        ]))
        self.bookings_path.write_text(json.dumps([
            self.booking("B1", "U1", "F1", "Confirmed"),
            self.booking("B2", "U1", "F2", "Cancelled"),
            self.booking("B3", "U2", "F1", "Confirmed"),
        ]))

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def flight(flight_id, day):
        return {
            "flight_id": flight_id, "origin": "BHX", "destination": "DOH",
            "departure_time": day + "T10:00:00",
            "arrival_time": day + "T18:00:00",
            "price": 200, "seat_capacity": 100, "seats_available": 80,
        }

    @staticmethod
    def booking(reference, user_id, flight_id, status):
        return {
            "booking_reference": reference, "user_id": user_id,
            "flight_id": flight_id, "status": status,
            "passengers": [], "total_price": 200,
        }

    def test_groups_bookings_and_excludes_other_users(self):
        result = self.service.get_user_bookings("U1", self.now)
        self.assertTrue(result["success"])
        self.assertEqual([b["booking_reference"] for b in result["upcoming_bookings"]], ["B1"])
        self.assertEqual([b["booking_reference"] for b in result["past_bookings"]], ["B2"])

    def test_status_is_preserved(self):
        result = self.service.get_user_bookings("U1", self.now)
        self.assertEqual(result["upcoming_bookings"][0]["status"], "Confirmed")
        self.assertEqual(result["past_bookings"][0]["status"], "Cancelled")

    def test_no_bookings(self):
        result = self.service.get_user_bookings("U3", self.now)
        self.assertEqual(result["upcoming_bookings"], [])
        self.assertEqual(result["past_bookings"], [])
        self.assertEqual(result["message"], "You have no bookings.")

    def test_missing_store(self):
        self.bookings_path.unlink()
        self.assertEqual(self.service.get_user_bookings("U1", self.now)["message"],
                         "You have no bookings.")

    def test_cli_displays_groups_and_status(self):
        result = self.service.get_user_bookings("U1", self.now)
        output = io.StringIO()
        with patch("frontend.cli.BookingService") as service:
            service.return_value.get_user_bookings.return_value = result
            with redirect_stdout(output):
                FlightJourneyCLI().view_bookings("U1")
        for value in ("Upcoming bookings", "Past bookings", "Confirmed", "Cancelled", "B1", "B2"):
            self.assertIn(value, output.getvalue())
        self.assertNotIn("B3", output.getvalue())

    def test_cli_displays_no_bookings(self):
        result = self.service.get_user_bookings("U3", self.now)
        output = io.StringIO()
        with patch("frontend.cli.BookingService") as service:
            service.return_value.get_user_bookings.return_value = result
            with redirect_stdout(output):
                FlightJourneyCLI().view_bookings("U3")
        self.assertIn("You have no bookings.", output.getvalue())


if __name__ == "__main__":
    unittest.main()
