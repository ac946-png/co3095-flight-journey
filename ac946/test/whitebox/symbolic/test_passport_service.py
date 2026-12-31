# Story #30 (passport_service) - symbolic execution path tests

import unittest
from datetime import date
from types import SimpleNamespace

from services.passport_service import PassportService


class TestPassportServiceSymbolic(unittest.TestCase):
    def setUp(self):
        self.service = PassportService()

    # Symbolic (Path 1) - unsupported nationality
    def test_path_p1_unsupported_nationality(self):
        result = self.service.validate_passport_number("123456789", "ZZ")
        self.assertFalse(result["success"])
        self.assertIn("unsupported nationality", result["error"].lower())

    # Symbolic (Path 2) - valid nationality, blank passport number
    def test_path_p2_blank_passport_number(self):
        result = self.service.validate_passport_number("", "GB")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passport number is required.")

    # Symbolic (Path 3) - valid nationality, passport number fails format regex
    def test_path_p3_invalid_passport_format(self):
        result = self.service.validate_passport_number("12345", "GB")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Invalid passport number format for GB.")

    # Symbolic (Path 4) - valid nationality and matching passport number
    def test_path_p4_valid_passport_number(self):
        result = self.service.validate_passport_number("123456789", "GB")
        self.assertTrue(result["success"])
        self.assertEqual(result["nationality"], "GB")

    # Symbolic (Path 5) - is_international flag isn't a bool
    def test_path_p5_non_bool_international_flag(self):
        result = self.service.validate_expiry("15-12-2026", "15-06-2026", "true")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "International flight flag must be True or False.")

    # Symbolic (Path 6) - expiry date can't be parsed
    def test_path_p6_invalid_expiry_date(self):
        result = self.service.validate_expiry("30-02-2027", "15-06-2026", True)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Expiry date must be a valid date in DD-MM-YYYY format.",
        )

    # Symbolic (Path 7) - valid expiry date, travel date can't be parsed
    def test_path_p7_invalid_travel_date(self):
        result = self.service.validate_expiry("15-12-2026", "31-04-2026", True)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Travel date must be a valid date in DD-MM-YYYY format.",
        )

    # Symbolic (Path 8) - expiry date is before travel date
    def test_path_p8_expired_on_travel_date(self):
        result = self.service.validate_expiry("14-06-2026", "15-06-2026", False)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passport is expired on the travel date.")

    # Symbolic (Path 9) - international flight with less than 6 months left
    def test_path_p9_international_under_six_months(self):
        result = self.service.validate_expiry("14-12-2026", "15-06-2026", True)
        self.assertFalse(result["success"])
        self.assertIn("6 months", result["error"].lower())

    # Symbolic (Path 10) - international flight with at least 6 months left
    def test_path_p10_international_valid(self):
        result = self.service.validate_expiry("15-12-2026", "15-06-2026", True)
        self.assertTrue(result["success"])

    # Symbolic (Path 11) - domestic flight valid on travel date
    def test_path_p11_domestic_valid(self):
        result = self.service.validate_expiry("15-06-2026", "15-06-2026", False)
        self.assertTrue(result["success"])

    # Symbolic (Path 12) - blank passport name or booking name
    def test_path_p12_blank_name(self):
        result = self.service.validate_name_match("", "Alice Smith")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passport name and booking name are required.")

    # Symbolic (Path 13) - both names given but don't match
    def test_path_p13_name_mismatch(self):
        result = self.service.validate_name_match("Alice Smith", "Alice Jones")
        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Passport name does not match the name on the booking.",
        )

    # Symbolic (Path 14) - normalized names match
    def test_path_p14_name_match(self):
        result = self.service.validate_name_match("Alice Smith", "alice smith")
        self.assertTrue(result["success"])

    # Symbolic (Path 15) - validate_passport stops at invalid passport number
    def test_path_p15_full_fails_number(self):
        result = self.service.validate_passport(
            "123", "GB", "15-12-2026", "Alice Smith", "Alice Smith", "15-06-2026", True
        )
        self.assertFalse(result["success"])
        self.assertIn("invalid passport number format", result["error"].lower())

    # Symbolic (Path 16) - validate_passport stops at invalid expiry
    def test_path_p16_full_fails_expiry(self):
        result = self.service.validate_passport(
            "123456789", "GB", "14-12-2026", "Alice Smith", "Alice Smith", "15-06-2026", True
        )
        self.assertFalse(result["success"])
        self.assertIn("6 months", result["error"].lower())

    # Symbolic (Path 17) - validate_passport stops at name mismatch
    def test_path_p17_full_fails_name(self):
        result = self.service.validate_passport(
            "123456789", "GB", "15-12-2026", "Alice Smith", "Bob Brown", "15-06-2026", True
        )
        self.assertFalse(result["success"])
        self.assertIn("does not match", result["error"].lower())

    # Symbolic (Path 18) - validate_passport passes all three checks
    def test_path_p18_full_success(self):
        result = self.service.validate_passport(
            "123456789", "GB", "15-12-2026", "Alice Smith", "Alice Smith", "15-06-2026", True
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["passport"]["passport_number"], "123456789")

    # Symbolic (Path 19) - booking flight_id doesn't match flight
    def test_path_p19_booking_flight_mismatch(self):
        booking = SimpleNamespace(flight_id="FL-100", passengers=[])
        flight = SimpleNamespace(flight_id="FL-200", departure_time=date(2026, 6, 15))
        result = self.service.validate_booking_passenger(
            booking, flight, "P001", "Alice Smith", "GB", "15-12-2026", True
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Flight does not match the booking.")

    # Symbolic (Path 20) - flight matches, passenger_id not found
    def test_path_p20_booking_passenger_not_found(self):
        booking = SimpleNamespace(flight_id="FL-100", passengers=[])
        flight = SimpleNamespace(flight_id="FL-100", departure_time=date(2026, 6, 15))
        result = self.service.validate_booking_passenger(
            booking, flight, "P999", "Alice Smith", "GB", "15-12-2026", True
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Passenger not found on this booking.")

    # Symbolic (Path 21) - flight and passenger match and passport validates
    def test_path_p21_booking_passenger_success(self):
        pax = SimpleNamespace(
            passenger_id="P001", first_name="Alice", last_name="Smith", passport_number="123456789"
        )
        booking = SimpleNamespace(flight_id="FL-100", passengers=[pax])
        flight = SimpleNamespace(flight_id="FL-100", departure_time=date(2026, 6, 15))
        result = self.service.validate_booking_passenger(
            booking, flight, "P001", "Alice Smith", "GB", "15-12-2026", True
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["passport"]["name"], "Alice Smith")


if __name__ == "__main__":
    unittest.main()