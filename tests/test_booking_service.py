
import json
import os
import tempfile
import unittest
from datetime import date, datetime
from unittest.mock import patch

from models.passenger import Passenger
from services.booking_service import BookingService


class TestCreateBooking(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.bookings_path = os.path.join(
            self.temp_dir.name, "bookings.json"
        )
        self.flights_path = os.path.join(
            self.temp_dir.name, "flights.json"
        )

        self.now = datetime(2026, 12, 31, 12, 0, 0)

        self.flight = {
            "flight_id": "F1",
            "origin": "BHX",
            "destination": "DOH",
            "departure_time": "2027-01-10T10:00:00",
            "arrival_time": "2027-01-10T18:00:00",
            "price": 200,
            "seat_capacity": 10,
            "seats_available": 5,
            "travel_class": "Economy",
            "status": "Scheduled",
            "delay_minutes": 0
        }

        self.save_json(self.flights_path, [self.flight])
        self.save_json(self.bookings_path, [])

        self.service = BookingService(
            store_path=self.bookings_path,
            flights_path=self.flights_path
        )

        self.passenger = Passenger(
            passenger_id="P1",
            first_name="Test",
            last_name="User",
            date_of_birth=date(1995, 1, 1),
            passport_number="123456789",
            nationality="GB"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    @staticmethod
    def save_json(path, data):
        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

    @staticmethod
    def read_json(path):
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)

    def test_create_booking_successfully(self):
        result = self.service.create_booking(
            "U1", "F1", [self.passenger], now=self.now
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["booking"]["status"], "Pending")

        reference = result["booking"]["booking_reference"]
        self.assertEqual(len(reference), 6)
        self.assertRegex(reference, r"^[A-HJ-NP-Z2-9]{6}$")

        self.assertEqual(result["booking"]["user_id"], "U1")
        self.assertEqual(result["booking"]["flight_id"], "F1")

        passenger_record = result["booking"]["passengers"][0]
        self.assertEqual(passenger_record["nationality"], "GB")
        self.assertEqual(passenger_record["passport_number"], "123456789")
        self.assertEqual(passenger_record["passenger_type"], "Adult")

        bookings = self.read_json(self.bookings_path)
        flights = self.read_json(self.flights_path)

        self.assertEqual(len(bookings), 1)
        self.assertEqual(bookings[0]["status"], "Pending")
        self.assertEqual(flights[0]["seats_available"], 4)

    def test_reserves_correct_number_of_seats(self):
        second_passenger = Passenger(
            passenger_id="P2",
            first_name="Another",
            last_name="User",
            date_of_birth=date(1990, 5, 10),
            passport_number="987654321",
            nationality="GB"
        )

        result = self.service.create_booking(
            "U1",
            "F1",
            [self.passenger, second_passenger],
            now=self.now
        )

        self.assertTrue(result["success"])

        flights = self.read_json(self.flights_path)
        self.assertEqual(flights[0]["seats_available"], 3)

    def test_rejects_booking_when_not_enough_seats(self):
        passengers = [
            Passenger(
                passenger_id=f"P{i}",
                first_name="Test",
                last_name="User",
                date_of_birth=date(1995, 1, 1),
                passport_number=f"{i:09d}",
                nationality="GB"
            )
            for i in range(1, 7)
        ]

        result = self.service.create_booking(
            "U1", "F1", passengers, now=self.now
        )

        self.assertFalse(result["success"])
        self.assertIn("Not enough seats", result["error"])

        flights = self.read_json(self.flights_path)
        bookings = self.read_json(self.bookings_path)

        self.assertEqual(flights[0]["seats_available"], 5)
        self.assertEqual(bookings, [])

    def test_rejects_more_than_nine_passengers(self):
        passengers = [
            Passenger(
                passenger_id=f"P{i}",
                first_name="Test",
                last_name="User",
                date_of_birth=date(1995, 1, 1),
                passport_number=f"{i:09d}",
                nationality="GB"
            )
            for i in range(1, 11)
        ]

        result = self.service.create_booking(
            "U1", "F1", passengers, now=self.now
        )

        self.assertFalse(result["success"])
        self.assertIn("maximum of 9", result["error"])

    def test_rejects_booking_for_departed_flight(self):
        self.flight["departure_time"] = "2026-12-30T10:00:00"
        self.save_json(self.flights_path, [self.flight])

        result = self.service.create_booking(
            "U1", "F1", [self.passenger], now=self.now
        )

        self.assertFalse(result["success"])
        self.assertEqual(self.read_json(self.bookings_path), [])

    def test_rejects_booking_for_cancelled_flight(self):
        self.flight["status"] = "Cancelled"
        self.save_json(self.flights_path, [self.flight])

        result = self.service.create_booking(
            "U1", "F1", [self.passenger], now=self.now
        )

        self.assertFalse(result["success"])
        self.assertEqual(self.read_json(self.bookings_path), [])

    def test_rejects_blank_user_id(self):
        result = self.service.create_booking(
            "", "F1", [self.passenger], now=self.now
        )

        self.assertFalse(result["success"])
        self.assertEqual(self.read_json(self.bookings_path), [])

    def test_rejects_empty_passenger_list(self):
        result = self.service.create_booking(
            "U1", "F1", [], now=self.now
        )

        self.assertFalse(result["success"])
        self.assertEqual(self.read_json(self.bookings_path), [])

    def test_rejects_invalid_passenger_object(self):
        result = self.service.create_booking(
            "U1", "F1", ["not a passenger"], now=self.now
        )

        self.assertFalse(result["success"])
        self.assertEqual(self.read_json(self.bookings_path), [])

    def test_regenerates_booking_reference_when_duplicate_exists(self):
        self.save_json(
            self.bookings_path,
            [{"booking_reference": "AAAAAA"}]
        )

        generated_characters = list("AAAAAABBBBBB")

        with patch(
            "services.booking_service.secrets.choice",
            side_effect=generated_characters
        ):
            result = self.service.create_booking(
                "U1", "F1", [self.passenger], now=self.now
            )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["booking"]["booking_reference"],
            "BBBBBB"
        )


if __name__ == "__main__":
    unittest.main()
