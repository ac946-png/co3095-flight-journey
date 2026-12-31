# Story #30 (passport_service) - concolic tests (start with C0, then flip one check at a time)

import unittest
from datetime import date
from types import SimpleNamespace

from services.passport_service import PassportService


class TestPassportServiceConcolic(unittest.TestCase):
    def setUp(self):
        self.service = PassportService()

    def _run_seed(self, **overrides):
        params = {
            "passport_number": "123456789",
            "nationality": "GB",
            "expiry_date": "15-12-2026",
            "passport_name": "Alice Smith",
            "booking_name": "Alice Smith",
            "travel_date": "15-06-2026",
            "is_international": True,
        }
        params.update(overrides)
        return self.service.validate_passport(**params)

    def _run_booking_seed(self, flight_id="FL-100", passenger_id="P001"):
        pax = SimpleNamespace(
            passenger_id="P001", first_name="Alice", last_name="Smith", passport_number="123456789"
        )
        booking = SimpleNamespace(flight_id="FL-100", passengers=[pax])
        flight = SimpleNamespace(flight_id=flight_id, departure_time=date(2026, 6, 15))
        return self.service.validate_booking_passenger(
            booking, flight, passenger_id, "Alice Smith", "GB", "15-12-2026", True
        )

    # Concolic C0 - starting valid input, international GB passport passes
    def test_c0_concrete_seed_valid_international(self):
        result = self._run_seed()
        self.assertTrue(result["success"])
        self.assertEqual(result["passport"]["nationality"], "GB")

    # Concolic C1 - flips is_international to False so 1-day validity passes
    def test_c1_flip_international_to_domestic(self):
        result = self._run_seed(expiry_date="16-06-2026", is_international=False)
        self.assertTrue(result["success"])

    # Concolic C2 - changes booking_name to flip the name match check
    def test_c2_flip_name_match_check(self):
        result = self._run_seed(booking_name="Alice Jones")
        self.assertFalse(result["success"])
        self.assertIn("does not match", result["error"].lower())

    # Concolic C3 - blanks passport_name to flip the required name check
    def test_c3_flip_name_required_check(self):
        result = self._run_seed(passport_name="")
        self.assertFalse(result["success"])
        self.assertIn("required", result["error"].lower())

    # Concolic C4 - moves expiry 1 day back to flip the 6-month check
    def test_c4_flip_six_month_expiry_check(self):
        result = self._run_seed(expiry_date="14-12-2026")
        self.assertFalse(result["success"])
        self.assertIn("6 months", result["error"].lower())

    # Concolic C5 - moves expiry 1 day before travel to hit the expired check
    def test_c5_flip_expired_check(self):
        result = self._run_seed(expiry_date="14-06-2026")
        self.assertFalse(result["success"])
        self.assertIn("expired", result["error"].lower())

    # Concolic C6 - passes fake travel date to flip travel date parsing
    def test_c6_flip_travel_date_parse_check(self):
        result = self._run_seed(travel_date="31-04-2026")
        self.assertFalse(result["success"])
        self.assertIn("travel date", result["error"].lower())

    # Concolic C7 - passes fake expiry date to flip expiry date parsing
    def test_c7_flip_expiry_date_parse_check(self):
        result = self._run_seed(expiry_date="30-02-2027")
        self.assertFalse(result["success"])
        self.assertIn("expiry date", result["error"].lower())

    # Concolic C8 - sets is_international to a string to flip the bool check
    def test_c8_flip_international_bool_check(self):
        result = self._run_seed(is_international="true")
        self.assertFalse(result["success"])
        self.assertIn("true or false", result["error"].lower())

    # Concolic C9 - shortens passport number to flip the regex check
    def test_c9_flip_passport_format_check(self):
        result = self._run_seed(passport_number="12345")
        self.assertFalse(result["success"])
        self.assertIn("invalid passport number format", result["error"].lower())

    # Concolic C10 - blanks passport number to flip the required check
    def test_c10_flip_passport_required_check(self):
        result = self._run_seed(passport_number="")
        self.assertFalse(result["success"])
        self.assertIn("required", result["error"].lower())

    # Concolic C11 - changes nationality to ZZ to flip the country check
    def test_c11_flip_nationality_check(self):
        result = self._run_seed(nationality="ZZ")
        self.assertFalse(result["success"])
        self.assertIn("unsupported nationality", result["error"].lower())

    # Concolic C12 - starting valid input for validate_booking_passenger
    def test_c12_booking_concrete_seed_success(self):
        result = self._run_booking_seed()
        self.assertTrue(result["success"])

    # Concolic C13 - changes passenger_id to flip the passenger lookup check
    def test_c13_booking_flip_passenger_found_check(self):
        result = self._run_booking_seed(passenger_id="P999")
        self.assertFalse(result["success"])
        self.assertIn("not found", result["error"].lower())

    # Concolic C14 - changes flight_id to flip the flight match check
    def test_c14_booking_flip_flight_match_check(self):
        result = self._run_booking_seed(flight_id="FL-999")
        self.assertFalse(result["success"])
        self.assertIn("flight does not match", result["error"].lower())


if __name__ == "__main__":
    unittest.main()