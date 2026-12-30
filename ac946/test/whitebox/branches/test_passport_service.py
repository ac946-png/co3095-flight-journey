# Story #30 (passport_service) - white-box branch coverage tests

import unittest
from datetime import date, datetime
from types import SimpleNamespace

from services.passport_service import PassportService


class TestPassportServiceBranches(unittest.TestCase):
    def setUp(self):
        self.service = PassportService()

    # Branch coverage - hits non-str, blank, unknown and valid nationality checks
    def test_branch_normalize_nationality(self):
        self.assertIsNone(self.service._normalize_nationality(123))
        self.assertIsNone(self.service._normalize_nationality("   "))
        self.assertIsNone(self.service._normalize_nationality("ZZ"))
        self.assertEqual(self.service._normalize_nationality("  uk "), "GB")

    # Branch coverage - hits datetime, date, non-str, regex fail, ValueError and valid string
    def test_branch_parse_date(self):
        self.assertEqual(
            self.service._parse_date(datetime(2026, 6, 15, 10, 0)),
            date(2026, 6, 15),
        )
        self.assertEqual(self.service._parse_date(date(2026, 6, 15)), date(2026, 6, 15))
        self.assertIsNone(self.service._parse_date(20260615))
        self.assertIsNone(self.service._parse_date("2026-06-15"))
        self.assertIsNone(self.service._parse_date("30-02-2026"))
        self.assertEqual(self.service._parse_date(" 15-06-2026 "), date(2026, 6, 15))

    # Branch coverage - covers normal month roll, year wrap, non-leap Feb and leap Feb
    def test_branch_add_months(self):
        self.assertEqual(self.service._add_months(date(2026, 1, 15), 6), date(2026, 7, 15))
        self.assertEqual(self.service._add_months(date(2026, 8, 31), 6), date(2027, 2, 28))
        self.assertEqual(self.service._add_months(date(2027, 8, 31), 6), date(2028, 2, 29))

    # Branch coverage - hits non-str and normal string paths in _normalize_name
    def test_branch_normalize_name(self):
        self.assertEqual(self.service._normalize_name(123), "")
        self.assertEqual(self.service._normalize_name("  Alice   Smith "), "alice smith")

    # Branch coverage - hits every branch in validate_passport_number
    def test_branch_validate_passport_number(self):
        self.assertFalse(self.service.validate_passport_number("123456789", "ZZ")["success"])
        self.assertFalse(self.service.validate_passport_number(123456789, "GB")["success"])
        self.assertFalse(self.service.validate_passport_number("   ", "GB")["success"])
        self.assertFalse(self.service.validate_passport_number("12345", "GB")["success"])
        self.assertTrue(self.service.validate_passport_number("123456789", "GB")["success"])

    # Branch coverage - hits non-bool flag, bad dates, expired, <6m intl, >=6m intl and domestic
    def test_branch_validate_expiry(self):
        self.assertFalse(self.service.validate_expiry("15-12-2026", "15-06-2026", 1)["success"])
        self.assertFalse(self.service.validate_expiry("bad", "15-06-2026", True)["success"])
        self.assertFalse(self.service.validate_expiry("15-12-2026", "bad", True)["success"])
        self.assertFalse(self.service.validate_expiry("14-06-2026", "15-06-2026", False)["success"])
        self.assertFalse(self.service.validate_expiry("14-12-2026", "15-06-2026", True)["success"])
        self.assertTrue(self.service.validate_expiry("15-12-2026", "15-06-2026", True)["success"])
        self.assertTrue(self.service.validate_expiry("15-06-2026", "15-06-2026", False)["success"])

    # Branch coverage - hits missing names, mismatch and match
    def test_branch_validate_name_match(self):
        self.assertFalse(self.service.validate_name_match("", "Alice Smith")["success"])
        self.assertFalse(self.service.validate_name_match("Alice Smith", None)["success"])
        self.assertFalse(self.service.validate_name_match("Alice Smith", "Bob Brown")["success"])
        self.assertTrue(self.service.validate_name_match("Alice Smith", "alice smith")["success"])

    # Branch coverage - hits early returns at steps 1, 2, 3 and full success in validate_passport
    def test_branch_validate_passport(self):
        self.assertFalse(
            self.service.validate_passport(
                "123", "GB", "15-12-2026", "Alice Smith", "Alice Smith", "15-06-2026"
            )["success"]
        )
        self.assertFalse(
            self.service.validate_passport(
                "123456789", "GB", "01-01-2026", "Alice Smith", "Alice Smith", "15-06-2026"
            )["success"]
        )
        self.assertFalse(
            self.service.validate_passport(
                "123456789", "GB", "15-12-2026", "Alice Smith", "Bob Brown", "15-06-2026"
            )["success"]
        )
        self.assertTrue(
            self.service.validate_passport(
                "123456789", "GB", "15-12-2026", "Alice Smith", "Alice Smith", "15-06-2026"
            )["success"]
        )

    # Branch coverage - hits flight mismatch, non-str ID, skipped loop item, not found and match
    def test_branch_validate_booking_passenger(self):
        pax1 = SimpleNamespace(
            passenger_id="P001", first_name="Bob", last_name="Brown", passport_number="987654321"
        )
        pax2 = SimpleNamespace(
            passenger_id="P002", first_name="Alice", last_name="Smith", passport_number="123456789"
        )
        booking = SimpleNamespace(flight_id="FL-100", passengers=[pax1, pax2])
        flight = SimpleNamespace(flight_id="FL-100", departure_time=date(2026, 6, 15))
        other_flight = SimpleNamespace(flight_id="FL-200", departure_time=date(2026, 6, 15))

        self.assertFalse(
            self.service.validate_booking_passenger(
                booking, other_flight, "P002", "Alice Smith", "GB", "15-12-2026"
            )["success"]
        )
        self.assertFalse(
            self.service.validate_booking_passenger(
                booking, flight, 123, "Alice Smith", "GB", "15-12-2026"
            )["success"]
        )
        self.assertFalse(
            self.service.validate_booking_passenger(
                booking, flight, "P999", "Alice Smith", "GB", "15-12-2026"
            )["success"]
        )
        self.assertTrue(
            self.service.validate_booking_passenger(
                booking, flight, "P002", "Alice Smith", "GB", "15-12-2026"
            )["success"]
        )


if __name__ == "__main__":
    unittest.main()