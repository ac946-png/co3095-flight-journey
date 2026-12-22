import unittest
from datetime import date, datetime

from models.booking import Booking
from models.flight import Flight
from models.passenger import Passenger
from services.passport_service import PassportService


class TestPassportService(unittest.TestCase):
    def setUp(self):
        self.service = PassportService()
        self.passenger = Passenger(
            passenger_id="P-001",
            first_name="Alice",
            last_name="Smith",
            date_of_birth=date(2005, 6, 15),
            passport_number="123456789",
        )
        self.flight = Flight(
            flight_id="FL-100",
            origin="LHR",
            destination="FCO",
            departure_time=datetime(2026, 12, 22, 10, 30),
            arrival_time=datetime(2026, 12, 22, 14, 0),
            price=180.0,
            seat_capacity=150,
            seats_available=42,
        )
        self.booking = Booking(
            booking_reference="BK-001",
            user_id="USR-0001",
            flight_id="FL-100",
            passengers=[self.passenger],
            total_price=180.0,
        )

    def test_valid_passport_passes_all_checks(self):
        result = self.service.validate_passport(
            passport_number=" 123456789 ",
            nationality="uk",
            expiry_date="22-06-2027",
            passport_name="  ALICE   SMITH ",
            booking_name="Alice Smith",
            travel_date="22-12-2026",
            is_international=True,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["passport"]["nationality"], "GB")
        self.assertEqual(result["passport"]["passport_number"], "123456789")
        self.assertEqual(result["passport"]["expiry_date"], "22-06-2027")

    def test_valid_passport_formats_by_nationality(self):
        cases = [
            ("GB", "123456789"),
            ("UK", " 123456789 "),
            ("GBR", "987654321"),
            ("United Kingdom", "123456789"),
            ("British", "123456789"),
            ("US", "123456789"),
            ("USA", "A12345678"),
            ("IT", "ya1234567"),
            ("FR", "12AB34567"),
            ("DE", "C01X00T47"),
            ("ES", "AAA123456"),
            ("CA", "AB123456"),
            ("AU", "N1234567"),
            ("AU", "PA1234567"),
            ("IN", "A1234567"),
            ("JP", "TR1234567"),
            ("PL", "AA1234567"),
            ("RO", "12345678"),
            ("RO", "012345678"),
        ]
        for nationality, number in cases:
            with self.subTest(nationality=nationality, number=number):
                result = self.service.validate_passport_number(number, nationality)
                self.assertTrue(result["success"])

    def test_rejects_invalid_passport_formats_for_nationality(self):
        cases = [
            ("GB", ""),
            ("GB", "12345678"),
            ("GB", "1234567890"),
            ("GB", "A12345678"),
            ("GB", "123 456 789"),
            ("US", "AB1234567"),
            ("US", "12345678"),
            ("IT", "Y12345678"),
            ("IT", "YA123456"),
            ("IT", "123456789"),
            ("FR", "AB1234567"),
            ("FR", "12A345678"),
            ("DE", "A01X00T47"),
            ("DE", "C01I00T47"),
            ("DE", "C01X00T4"),
            ("ES", "AA123456"),
            ("ES", "AAA1234567"),
            ("CA", "A123456"),
            ("CA", "AB1234567"),
            ("AU", "12345678"),
            ("AU", "PAA123456"),
            ("IN", "AB123456"),
            ("IN", "12345678"),
            ("JP", "T1234567"),
            ("JP", "TR123456"),
            ("PL", "123456789"),
            ("PL", "AB123456"),
            ("RO", "1234567"),
            ("RO", "1234567890"),
            ("RO", "A12345678"),
        ]
        for nationality, number in cases:
            with self.subTest(nationality=nationality, number=number):
                result = self.service.validate_passport_number(number, nationality)
                self.assertFalse(result["success"])

    def test_rejects_unsupported_or_blank_nationality(self):
        for nationality in ["ZZ", "", "   ", "Atlantis"]:
            with self.subTest(nationality=nationality):
                result = self.service.validate_passport_number("123456789", nationality)
                self.assertFalse(result["success"])

    def test_international_flight_requires_6_full_months(self):
        # If it is one day short of 6 months it fails, if it is the exact 6 month mark passes
        too_soon = self.service.validate_expiry("21-06-2027", "22-12-2026", is_international=True)
        exact = self.service.validate_expiry("22-06-2027", "22-12-2026", is_international=True)

        self.assertFalse(too_soon["success"])
        self.assertIn("6 months", too_soon["error"])
        self.assertTrue(exact["success"])

    def test_international_expiry_month_end_and_leap_year(self):
        # 31-08-2026 + 6 months = 28-02-2027
        self.assertFalse(self.service.validate_expiry("27-02-2027", "31-08-2026")["success"])
        self.assertTrue(self.service.validate_expiry("28-02-2027", "31-08-2026")["success"])

        # 31-08-2027 + 6 months = 29-02-2028 (leap year)
        self.assertFalse(self.service.validate_expiry("28-02-2028", "31-08-2027")["success"])
        self.assertTrue(self.service.validate_expiry("29-02-2028", "31-08-2027")["success"])

    def test_domestic_flight_allows_under_6_months_if_not_expired(self):
        same_day = self.service.validate_expiry("22-12-2026", "22-12-2026", is_international=False)
        short_validity = self.service.validate_expiry("01-01-2027", "22-12-2026", is_international=False)

        self.assertTrue(same_day["success"])
        self.assertTrue(short_validity["success"])

    def test_rejects_expired_passport_for_domestic_and_international(self):
        for is_international in (False, True):
            with self.subTest(is_international=is_international):
                result = self.service.validate_expiry(
                    "21-12-2026",
                    "22-12-2026",
                    is_international=is_international,
                )
                self.assertFalse(result["success"])
                self.assertIn("expired", result["error"].lower())

    def test_rejects_invalid_date_formats(self):
        bad_dates = ["2027-06-22", "22/06/2027", "31-02-2027", "", "not-a-date"]
        for bad_date in bad_dates:
            with self.subTest(date=bad_date):
                self.assertFalse(self.service.validate_expiry(bad_date, "22-12-2026")["success"])
                self.assertFalse(self.service.validate_expiry("22-06-2027", bad_date)["success"])

    def test_accepts_date_and_datetime_objects(self):
        result = self.service.validate_expiry(
            date(2027, 6, 22),
            datetime(2026, 12, 22, 14, 30),
            is_international=True,
        )
        self.assertTrue(result["success"])

    def test_rejects_non_bool_international_flag(self):
        result = self.service.validate_expiry("22-06-2027", "22-12-2026", is_international="yes")
        self.assertFalse(result["success"])

    def test_name_match_is_case_and_whitespace_insensitive(self):
        result = self.service.validate_name_match("  ALICE   SMITH ", "Alice Smith")
        self.assertTrue(result["success"])

    def test_rejects_mismatched_or_blank_names(self):
        cases = [
            ("Alicia Smith", "Alice Smith"),
            ("Smith Alice", "Alice Smith"),
            ("   ", "Alice Smith"),
            ("Alice Smith", ""),
        ]
        for passport_name, booking_name in cases:
            with self.subTest(passport_name=passport_name, booking_name=booking_name):
                result = self.service.validate_name_match(passport_name, booking_name)
                self.assertFalse(result["success"])

    def test_validate_booking_passenger_succeeds(self):
        result = self.service.validate_booking_passenger(
            booking=self.booking,
            flight=self.flight,
            passenger_id="P-001",
            passport_name="Alice Smith",
            nationality="British",
            expiry_date="22-06-2027",
            is_international=True,
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["passport"]["travel_date"], "22-12-2026")

    def test_validate_booking_passenger_rejects_wrong_flight(self):
        other_flight = Flight(
            flight_id="FL-999",
            origin="LHR",
            destination="CDG",
            departure_time=datetime(2026, 12, 22, 10, 30),
            arrival_time=datetime(2026, 12, 22, 12, 0),
            price=120.0,
            seat_capacity=150,
            seats_available=20,
        )
        result = self.service.validate_booking_passenger(
            booking=self.booking,
            flight=other_flight,
            passenger_id="P-001",
            passport_name="Alice Smith",
            nationality="GB",
            expiry_date="22-06-2027",
        )
        self.assertFalse(result["success"])

    def test_validate_booking_passenger_rejects_missing_passenger(self):
        result = self.service.validate_booking_passenger(
            booking=self.booking,
            flight=self.flight,
            passenger_id="P-999",
            passport_name="Alice Smith",
            nationality="GB",
            expiry_date="22-06-2027",
        )
        self.assertFalse(result["success"])

    def test_validate_booking_passenger_rejects_name_mismatch_and_short_expiry(self):
        wrong_name = self.service.validate_booking_passenger(
            booking=self.booking,
            flight=self.flight,
            passenger_id="P-001",
            passport_name="Alicia Smith",
            nationality="GB",
            expiry_date="22-06-2027",
        )
        short_expiry = self.service.validate_booking_passenger(
            booking=self.booking,
            flight=self.flight,
            passenger_id="P-001",
            passport_name="Alice Smith",
            nationality="GB",
            expiry_date="21-06-2027",
            is_international=True,
        )
        self.assertFalse(wrong_name["success"])
        self.assertFalse(short_expiry["success"])


if __name__ == "__main__":
    unittest.main()