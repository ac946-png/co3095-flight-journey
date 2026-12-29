import json
import os
import tempfile
import unittest
from datetime import date, datetime

from models.booking import Booking
from models.flight import Flight
from models.loyalty import LoyaltyAccount
from models.passenger import Passenger
from services.loyalty_service import LoyaltyService


class TestLoyaltyAccount(unittest.TestCase):
    def test_calculate_tier_thresholds(self):
        cases = [
            (0, "Bronze"),
            (999, "Bronze"),
            (1000, "Silver"),
            (4999, "Silver"),
            (5000, "Gold"),
            (12000, "Gold"),
        ]
        for points, expected_tier in cases:
            with self.subTest(points=points):
                account = LoyaltyAccount("LOY-0001", "USR-0001", points=points)
                self.assertEqual(account.calculate_tier(), expected_tier)

    def test_account_add_points_updates_tier_and_rejects_invalid_values(self):
        account = LoyaltyAccount("LOY-0001", "USR-0001")
        account.add_points(1000)
        self.assertEqual(account.points, 1000)
        self.assertEqual(account.tier, "Silver")

        account.add_points(4000)
        self.assertEqual(account.points, 5000)
        self.assertEqual(account.tier, "Gold")

        for bad_points in [-1, 10.5, "100", True, False]:
            with self.subTest(points=bad_points):
                with self.assertRaises(ValueError):
                    account.add_points(bad_points)

    def test_account_redeem_points_enforces_minimum_balance_and_updates_tier(self):
        below_min = LoyaltyAccount("LOY-0001", "USR-0001", points=499)
        self.assertFalse(below_min.redeem_points(100))
        self.assertEqual(below_min.points, 499)

        account = LoyaltyAccount("LOY-0002", "USR-0002", points=1200, tier="Silver")
        for bad_points in [0, -5, 10.5, "100", True, False, 1201]:
            with self.subTest(points=bad_points):
                self.assertFalse(account.redeem_points(bad_points))
        self.assertEqual(account.points, 1200)
        self.assertEqual(account.tier, "Silver")

        self.assertTrue(account.redeem_points(300))
        self.assertEqual(account.points, 900)
        self.assertEqual(account.tier, "Bronze")

        exact_min = LoyaltyAccount("LOY-0003", "USR-0003", points=500)
        self.assertTrue(exact_min.redeem_points(500))
        self.assertEqual(exact_min.points, 0)


class TestLoyaltyService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_saved(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _make_booking_and_flight(self, travel_class="Premium Economy", status="Confirmed", flight_id="FL-100"):
        passenger = Passenger(
            passenger_id="P-001",
            first_name="Alice",
            last_name="Smith",
            date_of_birth=date(2005, 6, 15),
            passport_number="123456789",
        )
        flight = Flight(
            flight_id=flight_id,
            origin="LHR",
            destination="FCO",
            departure_time=datetime(2027, 1, 20, 10, 0),
            arrival_time=datetime(2027, 1, 20, 13, 30),
            price=250.0,
            seat_capacity=150,
            seats_available=40,
            travel_class=travel_class,
        )
        booking = Booking(
            booking_reference="BK-001",
            user_id="USR-0001",
            flight_id="FL-100",
            passengers=[passenger],
            total_price=250.0,
            status=status,
        )
        return booking, flight

    def test_create_account_saves_bronze_account_to_json(self):
        result = self.service.create_account("  USR-0001 ")

        self.assertTrue(result["success"])
        self.assertEqual(result["account"]["account_id"], "LOY-0001")
        self.assertEqual(result["account"]["user_id"], "USR-0001")
        self.assertEqual(result["account"]["points"], 0)
        self.assertEqual(result["account"]["tier"], "Bronze")
        self.assertNotIn("awarded_bookings", result["account"])

        saved = self._load_saved()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["account_id"], "LOY-0001")

    def test_create_account_rejects_duplicate_and_blank_user_id(self):
        self.assertTrue(self.service.create_account("USR-0001")["success"])
        self.assertFalse(self.service.create_account("USR-0001")["success"])
        self.assertFalse(self.service.create_account("")["success"])
        self.assertFalse(self.service.create_account("   ")["success"])

    def test_get_account_returns_saved_account_and_rejects_missing_or_blank(self):
        self.service.create_account("USR-0001")

        found = self.service.get_account("  USR-0001 ")
        self.assertTrue(found["success"])
        self.assertEqual(found["account"]["user_id"], "USR-0001")
        self.assertNotIn("awarded_bookings", found["account"])

        self.assertFalse(self.service.get_account("USR-9999")["success"])
        self.assertFalse(self.service.get_account("   ")["success"])

    def test_add_points_upgrades_tier_and_persists(self):
        self.service.create_account("USR-0001")

        below_silver = self.service.add_points("USR-0001", 999)
        self.assertTrue(below_silver["success"])
        self.assertFalse(below_silver["tier_upgraded"])
        self.assertEqual(below_silver["account"]["tier"], "Bronze")

        to_silver = self.service.add_points("USR-0001", 1)
        self.assertTrue(to_silver["success"])
        self.assertTrue(to_silver["tier_upgraded"])
        self.assertEqual(to_silver["previous_tier"], "Bronze")
        self.assertEqual(to_silver["account"]["tier"], "Silver")

        to_gold = self.service.add_points("USR-0001", 4000)
        self.assertTrue(to_gold["success"])
        self.assertTrue(to_gold["tier_upgraded"])
        self.assertEqual(to_gold["previous_tier"], "Silver")
        self.assertEqual(to_gold["account"]["points"], 5000)
        self.assertEqual(to_gold["account"]["tier"], "Gold")

        saved = self._load_saved()[0]
        self.assertEqual(saved["points"], 5000)
        self.assertEqual(saved["tier"], "Gold")

    def test_add_points_rejects_invalid_points_and_unknown_user(self):
        self.service.create_account("USR-0001")

        for bad_points in [0, -10, 12.5, "100", True, False]:
            with self.subTest(points=bad_points):
                self.assertFalse(self.service.add_points("USR-0001", bad_points)["success"])

        self.assertFalse(self.service.add_points("USR-9999", 100)["success"])
        self.assertFalse(self.service.add_points("", 100)["success"])

    def test_calculate_points_for_all_fare_classes_and_tiers(self):
        expected = [
            ("Economy", "Bronze", 100),
            ("Economy", "Silver", 120),
            ("Economy", "Gold", 150),
            ("Premium Economy", "Bronze", 150),
            ("Premium Economy", "Silver", 180),
            ("Premium Economy", "Gold", 225),
            ("Business", "Bronze", 250),
            ("Business", "Silver", 300),
            ("Business", "Gold", 375),
            ("First", "Bronze", 400),
            ("First", "Silver", 480),
            ("First", "Gold", 600),
        ]
        for fare_class, tier, points in expected:
            with self.subTest(fare_class=fare_class, tier=tier):
                result = self.service.calculate_points(fare_class, tier)
                self.assertTrue(result["success"])
                self.assertEqual(result["points"], points)

    def test_calculate_points_is_case_and_whitespace_insensitive(self):
        result = self.service.calculate_points("  premium   economy ", " gold ")
        self.assertTrue(result["success"])
        self.assertEqual(result["points"], 225)
        self.assertEqual(result["fare_class"], "Premium Economy")
        self.assertEqual(result["tier"], "Gold")

    def test_calculate_points_rejects_invalid_fare_class_or_tier(self):
        self.assertFalse(self.service.calculate_points("Luxury", "Bronze")["success"])
        self.assertFalse(self.service.calculate_points("", "Bronze")["success"])
        self.assertFalse(self.service.calculate_points("Economy", "Platinum")["success"])

    def test_award_flight_points_uses_current_tier_then_upgrades(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 900)

        # Earns Bronze points (250) for this flight, then upgrades to Silver after passing 1000
        first = self.service.award_flight_points("USR-0001", "Business")
        self.assertTrue(first["success"])
        self.assertEqual(first["points_earned"], 250)
        self.assertEqual(first["previous_tier"], "Bronze")
        self.assertTrue(first["tier_upgraded"])
        self.assertEqual(first["account"]["points"], 1150)
        self.assertEqual(first["account"]["tier"], "Silver")

        # Now that the user is Silver, this flight earns (300) points
        second = self.service.award_flight_points("USR-0001", "Business")
        self.assertTrue(second["success"])
        self.assertEqual(second["points_earned"], 300)
        self.assertFalse(second["tier_upgraded"])
        self.assertEqual(second["account"]["points"], 1450)

        # Add enough  points to reach Gold (5000), then check that a First class flight earns 600 points.
        self.service.add_points("USR-0001", 3550)
        third = self.service.award_flight_points("USR-0001", "First")
        self.assertTrue(third["success"])
        self.assertEqual(third["points_earned"], 600)
        self.assertEqual(third["account"]["points"], 5600)
        self.assertEqual(third["account"]["tier"], "Gold")

    def test_award_flight_points_accepts_completed_status(self):
        self.service.create_account("USR-0001")
        result = self.service.award_flight_points("USR-0001", "Economy", status="completed")

        self.assertTrue(result["success"])
        self.assertEqual(result["points_earned"], 100)
        self.assertEqual(result["account"]["points"], 100)

    def test_cancelled_flights_earn_nothing(self):
        self.service.create_account("USR-0001")
        self.service.add_points("USR-0001", 1000)

        for status in ["Cancelled", " cancelled ", "canceled"]:
            with self.subTest(status=status):
                result = self.service.award_flight_points(
                    "USR-0001",
                    "First",
                    status=status,
                    booking_reference="BK-CXL",
                )
                self.assertTrue(result["success"])
                self.assertEqual(result["points_earned"], 0)
                self.assertFalse(result["tier_upgraded"])
                self.assertEqual(result["account"]["points"], 1000)
                self.assertEqual(result["account"]["tier"], "Silver")
                self.assertIn("cancelled", result["message"].lower())

        # Cancelling shouldn't block this booking from earning points if it's confirmed later
        confirmed = self.service.award_flight_points(
            "USR-0001",
            "Economy",
            status="Confirmed",
            booking_reference="BK-CXL",
        )
        self.assertTrue(confirmed["success"])
        self.assertEqual(confirmed["points_earned"], 120)

    def test_rejects_duplicate_booking_reference(self):
        self.service.create_account("USR-0001")

        first = self.service.award_flight_points(
            "USR-0001", "Economy", booking_reference="BK-100"
        )
        duplicate = self.service.award_flight_points(
            "USR-0001", "Economy", booking_reference=" BK-100 "
        )
        self.assertTrue(first["success"])
        self.assertFalse(duplicate["success"])
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 100)

    def test_rejects_invalid_status_fare_class_or_blank_booking_reference(self):
        self.service.create_account("USR-0001")

        self.assertFalse(
            self.service.award_flight_points("USR-0001", "Economy", status="Pending")["success"]
        )
        self.assertFalse(
            self.service.award_flight_points("USR-0001", "Economy", status="")["success"]
        )
        self.assertFalse(
            self.service.award_flight_points("USR-0001", "Cargo")["success"]
        )
        self.assertFalse(
            self.service.award_flight_points("USR-0001", "Economy", booking_reference="   ")["success"]
        )
        self.assertFalse(
            self.service.award_flight_points("USR-9999", "Economy")["success"]
        )

    def test_award_booking_points_with_booking_and_flight_models(self):
        self.service.create_account("USR-0001")
        booking, flight = self._make_booking_and_flight(
            travel_class="Premium Economy",
            status="Confirmed",
        )

        result = self.service.award_booking_points(booking, flight)
        self.assertTrue(result["success"])
        self.assertEqual(result["points_earned"], 150)
        self.assertEqual(result["account"]["points"], 150)

        duplicate = self.service.award_booking_points(booking, flight)
        self.assertFalse(duplicate["success"])
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 150)

    def test_award_booking_points_cancelled_and_mismatched_flight(self):
        self.service.create_account("USR-0001")
        cancelled_booking, flight = self._make_booking_and_flight(status="Cancelled")

        cancelled = self.service.award_booking_points(cancelled_booking, flight)
        self.assertTrue(cancelled["success"])
        self.assertEqual(cancelled["points_earned"], 0)
        self.assertEqual(cancelled["account"]["points"], 0)

        valid_booking, wrong_flight = self._make_booking_and_flight(flight_id="FL-999")
        mismatched = self.service.award_booking_points(valid_booking, wrong_flight)
        self.assertFalse(mismatched["success"])

    def test_methods_reject_corrupt_json_store(self):
        bad_payloads = [
            "{not valid json",
            "{}",
            '[{"account_id": "LOY-0001", "user_id": "USR-0001", "points": -5}]',
            '[{"account_id": "LOY-0001", "user_id": "USR-0001", "points": 100, "awarded_bookings": "bad"}]',
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                with open(self.store_path, "w", encoding="utf-8") as file:
                    file.write(payload)
                self.assertFalse(self.service.create_account("USR-0001")["success"])
                self.assertFalse(self.service.get_account("USR-0001")["success"])
                self.assertFalse(self.service.add_points("USR-0001", 50)["success"])
                self.assertFalse(self.service.award_flight_points("USR-0001", "Economy")["success"])


class TestLoyaltyServiceRedemption(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store_path = os.path.join(self.temp_dir.name, "loyalty.json")
        self.service = LoyaltyService(store_path=self.store_path)
        self.service.create_account("USR-0001")

    def tearDown(self):
        self.temp_dir.cleanup()

    def _load_saved(self):
        with open(self.store_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _make_booking(self, total_price=50.0, status="Confirmed", booking_reference="BK-001"):
        passenger = Passenger(
            passenger_id="P-001",
            first_name="Alice",
            last_name="Smith",
            date_of_birth=date(2005, 6, 15),
            passport_number="123456789",
        )
        return Booking(
            booking_reference=booking_reference,
            user_id="USR-0001",
            flight_id="FL-100",
            passengers=[passenger],
            total_price=total_price,
            status=status,
        )

    def test_redeem_points_succeeds_with_fare_and_saves_to_json(self):
        self.service.add_points("USR-0001", 1000)

        result = self.service.redeem_points(
            "  USR-0001 ",
            500,
            fare_amount=50.0,
            booking_reference=" BK-100 ",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["points_redeemed"], 500)
        self.assertEqual(result["discount_amount"], 5.0)
        self.assertEqual(result["final_fare"], 45.0)
        self.assertEqual(result["previous_tier"], "Silver")
        self.assertEqual(result["account"]["points"], 500)
        self.assertEqual(result["account"]["tier"], "Bronze")
        self.assertNotIn("redeemed_bookings", result["account"])

        saved = self._load_saved()[0]
        self.assertEqual(saved["points"], 500)
        self.assertEqual(saved["redeemed_bookings"]["BK-100"]["points"], 500)
        self.assertEqual(saved["redeemed_bookings"]["BK-100"]["discount_amount"], 5.0)
        self.assertFalse(saved["redeemed_bookings"]["BK-100"]["refunded"])

    def test_redeem_points_without_fare_amount(self):
        self.service.add_points("USR-0001", 600)

        result = self.service.redeem_points("USR-0001", 500)

        self.assertTrue(result["success"])
        self.assertEqual(result["points_redeemed"], 500)
        self.assertEqual(result["discount_amount"], 5.0)
        self.assertIsNone(result["final_fare"])
        self.assertEqual(result["account"]["points"], 100)

    def test_redeem_points_allows_discount_equal_to_full_fare(self):
        self.service.add_points("USR-0001", 2000)

        result = self.service.redeem_points("USR-0001", 1999, fare_amount=19.99)

        self.assertTrue(result["success"])
        self.assertEqual(result["discount_amount"], 19.99)
        self.assertEqual(result["final_fare"], 0.0)
        self.assertEqual(result["account"]["points"], 1)

    def test_redeem_points_rejects_discount_exceeding_fare(self):
        self.service.add_points("USR-0001", 2000)

        too_high = self.service.redeem_points("USR-0001", 2000, fare_amount=19.99)
        zero_fare = self.service.redeem_points("USR-0001", 500, fare_amount=0.0)

        self.assertFalse(too_high["success"])
        self.assertIn("exceed", too_high["error"].lower())
        self.assertFalse(zero_fare["success"])
        self.assertIn("exceed", zero_fare["error"].lower())
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 2000)

    def test_redeem_points_enforces_minimum_balance(self):
        self.service.add_points("USR-0001", 499)

        blocked = self.service.redeem_points("USR-0001", 100, fare_amount=20.0)
        self.assertFalse(blocked["success"])
        self.assertIn("minimum", blocked["error"].lower())
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 499)

        self.service.add_points("USR-0001", 1)
        allowed = self.service.redeem_points("USR-0001", 200, fare_amount=20.0)
        self.assertTrue(allowed["success"])
        self.assertEqual(allowed["account"]["points"], 300)

    def test_redeem_points_rejects_insufficient_balance_after_minimum(self):
        self.service.add_points("USR-0001", 600)

        result = self.service.redeem_points("USR-0001", 700, fare_amount=100.0)
        self.assertFalse(result["success"])
        self.assertIn("insufficient", result["error"].lower())
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 600)

    def test_redeem_points_rejects_invalid_inputs_and_unknown_user(self):
        self.service.add_points("USR-0001", 1000)

        self.assertFalse(self.service.redeem_points("", 500)["success"])
        self.assertFalse(self.service.redeem_points("   ", 500)["success"])
        self.assertFalse(self.service.redeem_points("USR-9999", 500)["success"])

        for bad_points in [0, -10, 12.5, "100", True, False]:
            with self.subTest(points=bad_points):
                self.assertFalse(self.service.redeem_points("USR-0001", bad_points)["success"])

        for bad_fare in [-1.0, "50", True, False, float("nan"), float("inf")]:
            with self.subTest(fare_amount=bad_fare):
                self.assertFalse(
                    self.service.redeem_points("USR-0001", 500, fare_amount=bad_fare)["success"]
                )

        self.assertFalse(
            self.service.redeem_points("USR-0001", 500, booking_reference="   ")["success"]
        )
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 1000)

    def test_redeem_points_rejects_duplicate_active_booking_reference(self):
        self.service.add_points("USR-0001", 1500)

        first = self.service.redeem_points(
            "USR-0001", 500, fare_amount=50.0, booking_reference="BK-100"
        )
        duplicate = self.service.redeem_points(
            "USR-0001", 500, fare_amount=50.0, booking_reference=" BK-100 "
        )

        self.assertTrue(first["success"])
        self.assertFalse(duplicate["success"])
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 1000)

    def test_redeem_booking_points_with_booking_model(self):
        self.service.add_points("USR-0001", 1000)

        cancelled = self._make_booking(total_price=50.0, status="Cancelled", booking_reference="BK-CXL")
        self.assertFalse(self.service.redeem_booking_points(cancelled, 500)["success"])

        booking = self._make_booking(total_price=50.0, status="Confirmed", booking_reference="BK-200")
        result = self.service.redeem_booking_points(booking, 500)
        self.assertTrue(result["success"])
        self.assertEqual(result["discount_amount"], 5.0)
        self.assertEqual(result["final_fare"], 45.0)
        self.assertEqual(result["account"]["points"], 500)

    def test_refund_points_restores_balance_and_tier(self):
        self.service.add_points("USR-0001", 1200)
        redeemed = self.service.redeem_points(
            "USR-0001", 500, fare_amount=50.0, booking_reference="BK-100"
        )
        self.assertTrue(redeemed["success"])
        self.assertEqual(redeemed["account"]["points"], 700)
        self.assertEqual(redeemed["account"]["tier"], "Bronze")

        refunded = self.service.refund_points("  USR-0001 ", " BK-100 ")
        self.assertTrue(refunded["success"])
        self.assertEqual(refunded["booking_reference"], "BK-100")
        self.assertEqual(refunded["points_refunded"], 500)
        self.assertEqual(refunded["previous_tier"], "Bronze")
        self.assertTrue(refunded["tier_upgraded"])
        self.assertEqual(refunded["account"]["points"], 1200)
        self.assertEqual(refunded["account"]["tier"], "Silver")

        saved = self._load_saved()[0]
        self.assertEqual(saved["points"], 1200)
        self.assertEqual(saved["tier"], "Silver")
        self.assertTrue(saved["redeemed_bookings"]["BK-100"]["refunded"])

    def test_refund_points_rejects_double_refund_missing_ref_and_blank_inputs(self):
        self.service.add_points("USR-0001", 1000)
        self.service.redeem_points("USR-0001", 500, fare_amount=50.0, booking_reference="BK-100")

        self.assertFalse(self.service.refund_points("", "BK-100")["success"])
        self.assertFalse(self.service.refund_points("USR-0001", "   ")["success"])
        self.assertFalse(self.service.refund_points("USR-9999", "BK-100")["success"])
        self.assertFalse(self.service.refund_points("USR-0001", "BK-999")["success"])

        self.assertTrue(self.service.refund_points("USR-0001", "BK-100")["success"])
        second_refund = self.service.refund_points("USR-0001", "BK-100")
        self.assertFalse(second_refund["success"])
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 1000)

    def test_refund_booking_points_only_allows_cancelled_bookings(self):
        self.service.add_points("USR-0001", 1000)
        booking = self._make_booking(total_price=50.0, status="Confirmed", booking_reference="BK-300")
        self.assertTrue(self.service.redeem_booking_points(booking, 500)["success"])

        not_cancelled = self.service.refund_booking_points(booking)
        self.assertFalse(not_cancelled["success"])
        self.assertEqual(self.service.get_account("USR-0001")["account"]["points"], 500)

        cancelled = self._make_booking(total_price=50.0, status="Cancelled", booking_reference="BK-300")
        refunded = self.service.refund_booking_points(cancelled)
        self.assertTrue(refunded["success"])
        self.assertEqual(refunded["points_refunded"], 500)
        self.assertEqual(refunded["account"]["points"], 1000)

        # Tests that the US spelling of "Canceled" also gets refunded (and that it can't be refunded twice)
        booking_two = self._make_booking(total_price=50.0, status="Confirmed", booking_reference="BK-301")
        self.assertTrue(self.service.redeem_booking_points(booking_two, 500)["success"])
        canceled_two = self._make_booking(total_price=50.0, status="Canceled", booking_reference="BK-301")
        self.assertTrue(self.service.refund_booking_points(canceled_two)["success"])
        self.assertFalse(self.service.refund_booking_points(canceled_two)["success"])

    def test_redemption_and_refund_reject_corrupt_json_store(self):
        bad_payloads = [
            "{not valid json",
            '[{"account_id": "LOY-0001", "user_id": "USR-0001", "points": 1000, "redeemed_bookings": "bad"}]',
            '[{"account_id": "LOY-0001", "user_id": "USR-0001", "points": 1000, "redeemed_bookings": {"BK-1": {"points": 0}}}]',
            '[{"account_id": "LOY-0001", "user_id": "USR-0001", "points": 1000, "redeemed_bookings": {"BK-1": {"points": 500, "refunded": "yes"}}}]',
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                with open(self.store_path, "w", encoding="utf-8") as file:
                    file.write(payload)
                self.assertFalse(self.service.redeem_points("USR-0001", 500)["success"])
                self.assertFalse(self.service.refund_points("USR-0001", "BK-1")["success"])


if __name__ == "__main__":
    unittest.main()