
import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from frontend.cli import FlightJourneyCLI


class TestCreateBookingCLI(unittest.TestCase):

    def setUp(self):
        self.user = {
            "user_id": "U1",
            "first_name": "Ryan",
            "last_name": "Nyanzi",
            "email": "ryan@example.com",
            "role": "customer",
        }

        self.flight = SimpleNamespace(
            flight_id="F1",
            origin="LHR",
            destination="JFK",
            departure_time=datetime(2027, 2, 10, 15, 0),
            arrival_time=datetime(2027, 2, 10, 23, 0),
            price=200.00,
            seats_available=50,
            travel_class="Economy",
        )

        self.flight_result = {
            "success": True,
            "outbound_flights": [self.flight],
            "return_flights": [],
            "message": "",
        }

    def test_logged_out_user_cannot_create_booking(self):
        cli = FlightJourneyCLI()
        output = io.StringIO()

        with patch("frontend.cli.FlightService") as service:
            with redirect_stdout(output):
                result = cli.create_booking()

        self.assertFalse(result)
        self.assertIn("logged in", output.getvalue().lower())
        service.assert_not_called()

    def test_user_without_permission_cannot_create_booking(self):
        cli = FlightJourneyCLI(current_user=self.user)
        output = io.StringIO()

        with patch.object(cli, "_check_permission", return_value=False):
            with patch("frontend.cli.FlightService") as service:
                with redirect_stdout(output):
                    result = cli.create_booking()

        self.assertFalse(result)
        service.assert_not_called()

    def test_no_available_flights(self):
        cli = FlightJourneyCLI(current_user=self.user)
        output = io.StringIO()

        no_flights = {
            "success": True,
            "outbound_flights": [],
            "return_flights": [],
            "message": "No flights found.",
        }

        with patch.object(cli, "_check_permission", return_value=True):
            with patch("frontend.cli.FlightService") as service:
                service.return_value.search_flights.return_value = no_flights

                with patch("builtins.input", side_effect=[
                    "LHR", "JFK", "10-02-2027"
                ]):
                    with redirect_stdout(output):
                        result = cli.create_booking()

        self.assertFalse(result)
        self.assertIn("No flights found.", output.getvalue())

    def test_invalid_flight_selection(self):
        cli = FlightJourneyCLI(current_user=self.user)
        output = io.StringIO()

        with patch.object(cli, "_check_permission", return_value=True):
            with patch("frontend.cli.FlightService") as service:
                service.return_value.search_flights.return_value = self.flight_result

                with patch("builtins.input", side_effect=[
                    "LHR", "JFK", "10-02-2027", "INVALID"
                ]):
                    with redirect_stdout(output):
                        result = cli.create_booking()

        self.assertFalse(result)
        self.assertIn("Invalid flight selection.", output.getvalue())

    def test_successful_booking_displays_confirmation(self):
        cli = FlightJourneyCLI(current_user=self.user)
        output = io.StringIO()

        booking = {
            "booking_reference": "ABC234",
            "flight_id": "F1",
            "passengers": [
                {
                    "passenger_id": "P1",
                    "first_name": "Ryan",
                    "last_name": "Nyanzi",
                    "nationality": "GB",
                    "passenger_type": "Adult",
                }
            ],
            "total_price": 200.00,
            "status": "Pending",
        }

        booking_result = {
            "success": True,
            "booking": booking,
        }

        with patch.object(cli, "_check_permission", return_value=True):
            with patch("frontend.cli.FlightService") as flight_service:
                flight_service.return_value.search_flights.return_value = self.flight_result

                with patch("frontend.cli.BookingService") as booking_service:
                    booking_service.return_value.create_booking.return_value = booking_result

                    with patch("builtins.input", side_effect=[
                        "LHR",
                        "JFK",
                        "10-02-2027",
                        "F1",
                        "1",
                        "Ryan",
                        "Nyanzi",
                        "01-01-2000",
                        "British",
                        "123456789",
                    ]):
                        with redirect_stdout(output):
                            result = cli.create_booking()

        self.assertTrue(result["success"])

        booking_service.return_value.create_booking.assert_called_once()

        call_args = booking_service.return_value.create_booking.call_args.args

        self.assertEqual(call_args[0], "U1")
        self.assertEqual(call_args[1], "F1")
        self.assertEqual(len(call_args[2]), 1)
        self.assertEqual(call_args[2][0].nationality, "British")
        self.assertEqual(call_args[2][0].passport_number, "123456789")

        self.assertIn("Booking created successfully!", output.getvalue())
        self.assertIn("ABC234", output.getvalue())
        self.assertIn("Pending", output.getvalue())


if __name__ == "__main__":
    unittest.main()
