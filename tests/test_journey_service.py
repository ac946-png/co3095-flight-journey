import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from models.user import User
from services.booking_service import BookingService
from services.flight_service import FlightService
from services.journey_service import JourneyService


NOW = datetime(2027, 1, 10, 10)


def flight(fid="F1", hours=240, capacity=100, available=90, **extra):
    record = {
        "flight_id": fid, "origin": "BHX", "destination": "DOH",
        "departure_time": (NOW + timedelta(hours=hours)).isoformat(),
        "arrival_time": (NOW + timedelta(hours=hours + 7)).isoformat(),
        "price": 200, "seat_capacity": capacity, "seats_available": available,
        "is_international": True, "gate": "A5", "travel_class": "Economy",
    }
    record.update(extra)
    return record


def booking(ref="B1", fid="F1", fare="flexible", user="U1", status="Confirmed", **extra):
    record = {
        "booking_reference": ref, "flight_id": fid, "user_id": user,
        "fare_type": fare, "status": status, "total_price": 200,
        "passengers": [{"first_name": "Test", "last_name": "Passenger",
                        "passport_number": "TEST123", "seat": "10A"}],
    }
    record.update(extra)
    return record


class TestJourneyService(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        directory = Path(self.temp.name)
        self.bookings_path = directory / "bookings.json"
        self.flights_path = directory / "flights.json"
        self.service = JourneyService(self.bookings_path, self.flights_path)
        self.admin = User("A1", "Test", "Admin", "admin@example.test", "", role="admin")
        self.customer = User("U1", "Test", "Customer", "user@example.test", "")
        self.seed([booking()], [flight()])

    def tearDown(self):
        self.temp.cleanup()

    def seed(self, bookings, flights):
        self.bookings_path.write_text(json.dumps(bookings), encoding="utf-8")
        self.flights_path.write_text(json.dumps(flights), encoding="utf-8")

    def saved(self):
        return (json.loads(self.bookings_path.read_text()), json.loads(self.flights_path.read_text()))

    # #18
    def test_refund_rules_and_boundaries(self):
        for fare, hours, refund in [
            ("flexible", 25, 200), ("flexible", 24, 0),
            ("standard", 169, 100), ("standard", 168, 0),
            ("basic", 240, 0),
        ]:
            with self.subTest(fare=fare, hours=hours):
                self.seed([booking(fare=fare)], [flight(hours=hours)])
                result = self.service.cancel_booking("B1", "U1", NOW)
                self.assertTrue(result["success"], result)
                self.assertEqual(result["refund"], refund)
                bookings, flights = self.saved()
                self.assertEqual(bookings[0]["status"], "Cancelled")
                self.assertEqual(flights[0]["seats_available"], 91)

    def test_cancel_rejects_wrong_user_and_repeat(self):
        self.assertFalse(self.service.cancel_booking("B1", "U2", NOW)["success"])
        self.assertTrue(self.service.cancel_booking("B1", "U1", NOW)["success"])
        self.assertFalse(self.service.cancel_booking("B1", "U1", NOW)["success"])
        self.assertEqual(self.saved()[1][0]["seats_available"], 91)

    def test_cancel_past_flight_rejected(self):
        self.seed([booking()], [flight(hours=-1)])
        self.assertFalse(self.service.cancel_booking("B1", "U1", NOW)["success"])
        self.assertEqual(self.saved()[0][0]["status"], "Confirmed")

    # #19
    def test_change_route_fare_fee_and_seats(self):
        self.seed([booking(fare="standard")], [flight(), flight("F2", price=260)])
        result = self.service.change_flight("B1", "U1", "F2", NOW)
        self.assertTrue(result["success"], result)
        self.assertEqual(result["change_fee"], 50)
        self.assertEqual(result["fare_difference"], 60)
        self.assertEqual(result["amount_due"], 110)
        bookings, flights = self.saved()
        self.assertEqual(bookings[0]["flight_id"], "F2")
        self.assertEqual(bookings[0]["total_price"], 310)
        self.assertEqual([f["seats_available"] for f in flights], [91, 89])
        self.assertNotIn("seat", bookings[0]["passengers"][0])

    def test_change_fees_and_cheaper_flight(self):
        for fare, fee in [("basic", 100), ("standard", 50), ("flexible", 0)]:
            self.seed([booking(fare=fare)], [flight(), flight("F2", price=100)])
            result = self.service.change_flight("B1", "U1", "F2", NOW)
            self.assertEqual(result["amount_due"], fee)

    def test_change_invalid_route_cutoff_and_capacity(self):
        for old, new in [
            (flight(), flight("F2", destination="JFK")),
            (flight(hours=2), flight("F2")),
            (flight(), flight("F2", available=0)),
            (flight(), flight("F2", status="Cancelled")),
        ]:
            with self.subTest(old=old, new=new):
                self.seed([booking()], [old, new])
                initial = self.saved()
                self.assertFalse(self.service.change_flight("B1", "U1", "F2", NOW)["success"])
                self.assertEqual(self.saved(), initial)

    # #39
    def test_international_and_domestic_checkin_windows(self):
        for international, hours, expected in [
            (True, 25, False), (True, 24, True), (True, 2, False),
            (True, 2.1, True), (True, 1.9, False),
            (False, 1.1, True), (False, 1, False), (False, 0.9, False),
        ]:
            with self.subTest(international=international, hours=hours):
                self.seed([booking()], [flight(hours=hours, is_international=international)])
                result = self.service.check_in("B1", "U1", NOW)
                self.assertEqual(result["success"], expected, result)
                self.assertEqual(self.saved()[0][0].get("checked_in", False), expected)

    def test_checkin_requires_confirmed_and_passport(self):
        without = booking(passengers=[{"first_name": "A", "last_name": "B"}])
        self.seed([without], [flight(hours=12)])
        self.assertFalse(self.service.check_in("B1", "U1", NOW)["success"])
        self.seed([without], [flight(hours=12, is_international=False)])
        self.assertTrue(self.service.check_in("B1", "U1", NOW)["success"])
        self.seed([booking(status="Pending")], [flight(hours=12)])
        self.assertFalse(self.service.check_in("B1", "U1", NOW)["success"])

    def test_checkin_rejects_cancelled_and_wrong_user(self):
        self.seed([booking()], [flight(hours=12, status="Cancelled")])
        self.assertFalse(self.service.check_in("B1", "U1", NOW)["success"])
        self.seed([booking()], [flight(hours=12)])
        self.assertFalse(self.service.check_in("B1", "U2", NOW)["success"])

    # #40
    def test_boarding_pass_checkin_gate_seat_group(self):
        self.seed([booking()], [flight(hours=12, travel_class="Business")])
        self.assertFalse(self.service.boarding_pass("B1", "U1")["success"])
        self.assertTrue(self.service.check_in("B1", "U1", NOW)["success"])
        ticket = self.service.boarding_pass("B1", "U1")["boarding_passes"][0]
        self.assertEqual((ticket["gate"], ticket["seat"], ticket["boarding_group"]), ("A5", "10A", 2))

    def test_boarding_groups(self):
        for cabin, group in [("First", 1), ("Business", 2), ("Premium Economy", 3), ("Economy", 4)]:
            self.seed([booking(checked_in=True)], [flight(travel_class=cabin)])
            self.assertEqual(self.service.boarding_pass("B1", "U1")["boarding_passes"][0]["boarding_group"], group)

    def test_boarding_pass_requires_gate_and_seat(self):
        self.seed([booking(checked_in=True)], [flight(gate="")])
        self.assertFalse(self.service.boarding_pass("B1", "U1")["success"])
        self.seed([booking(checked_in=True, passengers=[{"first_name": "A", "last_name": "B"}])], [flight()])
        self.assertFalse(self.service.boarding_pass("B1", "U1")["success"])

    # #41
    def test_status_and_compensation_boundary(self):
        for minutes, flag in [(180, False), (181, True)]:
            self.assertTrue(self.service.update_flight_status(self.admin, "F1", "Delayed", minutes, NOW)["success"])
            result = self.service.flight_status("F1", NOW)
            self.assertEqual(result["status"], "Delayed")
            self.assertEqual(result["compensation_flag"], flag)
        self.assertEqual(self.service.flight_status("F1", NOW + timedelta(days=20))["status"], "Departed")

    def test_cancelled_flight_flags_only_affected_bookings(self):
        self.seed([booking(), booking("B2", "F2"), booking("B3", status="Cancelled")],
                  [flight(), flight("F2")])
        result = self.service.update_flight_status(self.admin, "F1", "Cancelled", now=NOW)
        self.assertEqual(result["flagged_bookings"], ["B1"])
        self.assertEqual(self.service.flight_status("F1", NOW)["status"], "Cancelled")
        self.assertTrue(self.saved()[0][0]["flight_cancelled"])
        self.assertNotIn("flight_cancelled", self.saved()[0][1])
        self.assertFalse(self.service.update_flight_status(self.customer, "F1", "Scheduled")["success"])

    # #54
    def test_admin_add_edit_remove_and_permissions(self):
        self.assertFalse(self.service.add_flight(self.customer, flight("F2"))["success"])
        result = self.service.add_flight(self.admin, flight("F2"))
        self.assertEqual(result["flight"]["seats_available"], 100)
        self.assertTrue(self.service.edit_flight(self.admin, "F2", seat_capacity=120)["success"])
        self.assertEqual(self.saved()[1][1]["seats_available"], 120)
        self.assertTrue(self.service.remove_flight(self.admin, "F2")["success"])
        self.assertFalse(self.service.remove_flight(self.admin, "F1")["success"])

    def test_admin_validation(self):
        for invalid in [flight("F2", origin="X"), flight("F2", destination="BHX"),
                        flight("F2", arrival_time=NOW.isoformat()), flight("F2", capacity=0)]:
            self.assertFalse(self.service.add_flight(self.admin, invalid)["success"])
        self.assertFalse(self.service.add_flight(self.admin, flight())["success"])
        self.assertFalse(self.service.edit_flight(self.admin, "F1", seat_capacity=1)["success"])
        self.assertFalse(self.service.edit_flight(self.admin, "F1", destination="JFK")["success"])

    # #55
    def test_overbooking_limit_and_waitlist_fifo(self):
        self.seed([], [flight(capacity=100, available=0)])
        for number in range(1, 8):
            result = self.service.reserve_or_waitlist(booking(f"B{number}"), NOW)
            self.assertEqual(result["booking"]["status"], "Pending" if number <= 5 else "Waitlisted")
        bookings, flights = self.saved()
        self.assertEqual(flights[0]["seats_available"], -5)
        self.assertFalse(self.service.reserve_or_waitlist(booking("B1"), NOW)["success"])
        for number in range(1, 6):
            self.assertTrue(self.service.cancel_booking(f"B{number}", "U1", NOW)["success"])
        self.assertEqual(self.saved()[0][5]["status"], "Waitlisted")
        bookings, flights = self.saved()
        flights[0]["seats_available"] = 1
        self.seed(bookings, flights)
        self.assertEqual(self.service.promote_waitlist("F1", NOW)["promoted"], ["B6"])
        self.assertEqual(self.saved()[0][6]["status"], "Waitlisted")

    def test_cancellation_promotes_next_person_and_preserves_party(self):
        first = booking("B2", status="Waitlisted", passengers=[{}, {}])
        second = booking("B3", status="Waitlisted")
        self.seed([booking(), first, second], [flight(available=0)])
        self.assertEqual(self.service.cancel_booking("B1", "U1", NOW)["promoted"], [])
        bookings, flights = self.saved()
        flights[0]["seats_available"] = 2
        self.seed(bookings, flights)
        self.assertEqual(self.service.promote_waitlist("F1", NOW)["promoted"], ["B2"])
        self.assertEqual(self.saved()[0][2]["status"], "Waitlisted")

    # #56
    def test_reports_by_flight_route_and_date(self):
        self.seed([booking(), booking("B2", "F2", total_price=300),
                   booking("B3", status="Waitlisted"), booking("B4", status="Pending"),
                   booking("B5", status="Cancelled", was_paid=True, refund_amount=100)],
                  [flight(hours=24, capacity=10), flight("F2", hours=48, capacity=20)])
        flights = self.service.revenue_report(self.admin)["reports"]
        self.assertEqual(flights[0]["revenue"], 300)
        self.assertEqual(flights[0]["load_factor"], 20)
        self.assertEqual(flights[1]["load_factor"], 5)
        route = self.service.revenue_report(self.admin, "route")["reports"][0]
        self.assertEqual(route["revenue"], 600)
        self.assertEqual(route["load_factor"], 10)
        filtered = self.service.revenue_report(self.admin, "flight", "2027-01-12", "2027-01-12")
        self.assertEqual([r["key"] for r in filtered["reports"]], ["F2"])
        self.assertFalse(self.service.revenue_report(self.customer)["success"])
        self.assertFalse(self.service.revenue_report(self.admin, "route", "2027-01-12", "2027-01-11")["success"])

    def test_existing_services_can_call_new_methods(self):
        booking_service = BookingService(self.bookings_path, self.flights_path)
        flight_service = FlightService(self.flights_path, self.bookings_path)
        self.assertTrue(booking_service.cancel_booking("B1", "U1", NOW)["success"])
        self.assertTrue(flight_service.flight_status("F1", NOW)["success"])
        self.assertEqual(flight_service._load_flights()[0].gate, "A5")


if __name__ == "__main__":
    unittest.main()
