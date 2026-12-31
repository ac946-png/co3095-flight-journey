# Story #30 (passport_service) - black-box specification tests

import unittest
from datetime import date, datetime
from types import SimpleNamespace

from services.passport_service import PassportService


class TestPassportServiceSpecification(unittest.TestCase):
    def setUp(self):
        self.service = PassportService()

    # Equivalence partitioning - valid passport numbers pass across all supported countries
    def test_ep_valid_passport_numbers_all_countries(self):
        cases = [
            ("123456789", "GB", "GB"),
            ("123456789", "  united   kingdom  ", "GB"),
            ("A12345678", "United States", "US"),
            ("123456789", "US", "US"),
            ("ab1234567", "italian", "IT"),
            ("12ab12345", "France", "FR"),
            ("C01X00T47", "DEU", "DE"),
            ("ABC123456", "es", "ES"),
            ("AB123456", "Canada", "CA"),
            ("A1234567", "AU", "AU"),
            ("AB1234567", "Australia", "AU"),
            ("Z1234567", "IND", "IN"),
            ("TK1234567", "Japan", "JP"),
            ("AB1234567", "POL", "PL"),
            ("12345678", "RO", "RO"),
            ("123456789", "Romania", "RO"),
        ]
        for number, nationality, expected_code in cases:
            with self.subTest(number=number, nationality=nationality):
                result = self.service.validate_passport_number(number, nationality)
                self.assertTrue(result["success"])
                self.assertEqual(result["nationality"], expected_code)
                self.assertEqual(result["passport_number"], number.strip().upper())

    # Equivalence partitioning - unsupported nationality, blank number and bad formats fail
    def test_ep_invalid_passport_number_inputs(self):
        for bad_nat in ["ZZ", "", "   ", None]:
            with self.subTest(nationality=bad_nat):
                result = self.service.validate_passport_number("123456789", bad_nat)
                self.assertFalse(result["success"])
                self.assertIn("unsupported nationality", result["error"].lower())

        for bad_num in ["", "   ", None]:
            with self.subTest(blank_number=bad_num):
                result = self.service.validate_passport_number(bad_num, "GB")
                self.assertFalse(result["success"])
                self.assertIn("required", result["error"].lower())

        bad_formats = [
            ("12345678", "GB"),    # too short
            ("1234567890", "GB"),  # too long
            ("AB1234567", "GB"),   # letters in GB format
            ("A12345678", "DE"),   # 'A' not allowed in DE format
            ("A1234567", "DE"),    # too short for DE
        ]
        for number, nationality in bad_formats:
            with self.subTest(number=number, nationality=nationality):
                result = self.service.validate_passport_number(number, nationality)
                self.assertFalse(result["success"])
                self.assertIn("invalid passport number format", result["error"].lower())

    # Boundary value - domestic expiry 1 day before (fail), on travel day (pass) and 1 day after (pass)
    def test_bva_domestic_expiry_boundary(self):
        cases = [
            ("14-06-2026", False),
            ("15-06-2026", True),
            ("16-06-2026", True),
        ]
        for expiry, expected in cases:
            with self.subTest(expiry=expiry):
                result = self.service.validate_expiry(expiry, "15-06-2026", is_international=False)
                self.assertEqual(result["success"], expected)

    # Boundary value - international 6-month rule 1 day short (fail), exact (pass) and 1 day over (pass)
    def test_bva_international_six_month_boundary(self):
        cases = [
            ("14-12-2026", False),
            ("15-12-2026", True),
            ("16-12-2026", True),
        ]
        for expiry, expected in cases:
            with self.subTest(expiry=expiry):
                result = self.service.validate_expiry(expiry, "15-06-2026", is_international=True)
                self.assertEqual(result["success"], expected)
                if not expected:
                    self.assertIn("15-12-2026", result["error"])

    # Boundary value - month-end clamping in both non-leap and leap February
    def test_bva_six_month_end_of_month_and_leap_year(self):
        self.assertFalse(
            self.service.validate_expiry("27-02-2027", "31-08-2026", True)["success"]
        )
        self.assertTrue(
            self.service.validate_expiry("28-02-2027", "31-08-2026", True)["success"]
        )
        self.assertFalse(
            self.service.validate_expiry("28-02-2028", "31-08-2027", True)["success"]
        )
        self.assertTrue(
            self.service.validate_expiry("29-02-2028", "31-08-2027", True)["success"]
        )

    # Equivalence partitioning - expiry check accepts date and datetime objects
    def test_ep_expiry_accepts_date_and_datetime_objects(self):
        result = self.service.validate_expiry(
            date(2027, 1, 1),
            datetime(2026, 6, 15, 14, 30),
            is_international=True,
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["expiry_date"], "01-01-2027")
        self.assertEqual(result["travel_date"], "15-06-2026")

    # Equivalence partitioning - invalid dates or non-bool international flag fail
    def test_ep_expiry_rejects_invalid_dates_and_flag(self):
        bad_flag = self.service.validate_expiry("01-01-2027", "15-06-2026", is_international="yes")
        self.assertFalse(bad_flag["success"])
        self.assertIn("true or false", bad_flag["error"].lower())

        for bad_date in ["30-02-2027", "2027-01-01", "", None]:
            with self.subTest(bad_expiry=bad_date):
                res = self.service.validate_expiry(bad_date, "15-06-2026")
                self.assertFalse(res["success"])
                self.assertIn("expiry date", res["error"].lower())

        for bad_date in ["31-04-2026", "01/06/2026", "", None]:
            with self.subTest(bad_travel=bad_date):
                res = self.service.validate_expiry("01-01-2027", bad_date)
                self.assertFalse(res["success"])
                self.assertIn("travel date", res["error"].lower())

    # Equivalence partitioning - name match ignores case and extra spaces, rejects blanks and mismatches
    def test_ep_name_match_valid_and_invalid(self):
        self.assertTrue(
            self.service.validate_name_match("  Alice   Marie  Smith ", "alice marie smith")["success"]
        )

        mismatch = self.service.validate_name_match("Alice Smith", "Alice Jones")
        self.assertFalse(mismatch["success"])
        self.assertIn("does not match", mismatch["error"].lower())

        for p_name, b_name in [("", "Alice"), ("Alice", "   "), (None, "Alice"), ("Alice", None)]:
            with self.subTest(passport_name=p_name, booking_name=b_name):
                res = self.service.validate_name_match(p_name, b_name)
                self.assertFalse(res["success"])
                self.assertIn("required", res["error"].lower())

    # Equivalence partitioning - full validate_passport combines all three checks
    def test_ep_validate_passport_full_flow(self):
        ok = self.service.validate_passport(
            " 123456789 ",
            "uk",
            "15-12-2026",
            "  Alice   Smith ",
            "alice smith",
            "15-06-2026",
            is_international=True,
        )
        self.assertTrue(ok["success"])
        self.assertEqual(ok["passport"]["passport_number"], "123456789")
        self.assertEqual(ok["passport"]["nationality"], "GB")
        self.assertEqual(ok["passport"]["name"], "Alice Smith")

        bad_num = self.service.validate_passport(
            "BAD", "GB", "15-12-2026", "Alice Smith", "Alice Smith", "15-06-2026"
        )
        self.assertFalse(bad_num["success"])
        self.assertIn("invalid passport number format", bad_num["error"].lower())

        bad_exp = self.service.validate_passport(
            "123456789", "GB", "01-01-2026", "Alice Smith", "Alice Smith", "15-06-2026"
        )
        self.assertFalse(bad_exp["success"])
        self.assertIn("expired", bad_exp["error"].lower())

        bad_name = self.service.validate_passport(
            "123456789", "GB", "15-12-2026", "Alice Smith", "Bob Brown", "15-06-2026"
        )
        self.assertFalse(bad_name["success"])
        self.assertIn("does not match", bad_name["error"].lower())

    # Equivalence partitioning - booking passenger validation checks flight ID, passenger lookup and passport
    def test_ep_validate_booking_passenger(self):
        passenger = SimpleNamespace(
            passenger_id="P001",
            first_name="Alice",
            last_name="Smith",
            passport_number="123456789",
        )
        booking = SimpleNamespace(flight_id="FL-100", passengers=[passenger])
        flight = SimpleNamespace(flight_id="FL-100", departure_time=datetime(2026, 6, 15, 9, 0))
        wrong_flight = SimpleNamespace(flight_id="FL-999", departure_time=datetime(2026, 6, 15, 9, 0))

        ok = self.service.validate_booking_passenger(
            booking, flight, " P001 ", "Alice Smith", "GB", "15-12-2026", True
        )
        self.assertTrue(ok["success"])
        self.assertEqual(ok["passport"]["name"], "Alice Smith")

        bad_flight = self.service.validate_booking_passenger(
            booking, wrong_flight, "P001", "Alice Smith", "GB", "15-12-2026", True
        )
        self.assertFalse(bad_flight["success"])
        self.assertIn("flight does not match", bad_flight["error"].lower())

        missing_pax = self.service.validate_booking_passenger(
            booking, flight, "P999", "Alice Smith", "GB", "15-12-2026", True
        )
        self.assertFalse(missing_pax["success"])
        self.assertIn("not found", missing_pax["error"].lower())

        bad_name = self.service.validate_booking_passenger(
            booking, flight, "P001", "Bob Smith", "GB", "15-12-2026", True
        )
        self.assertFalse(bad_name["success"])
        self.assertIn("does not match", bad_name["error"].lower())


if __name__ == "__main__":
    unittest.main()