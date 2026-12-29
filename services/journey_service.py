"""Booking and flight management using the group's JSON data stores."""
import json
import math
import os
import re
import tempfile
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
from dataclasses import fields
from models.flight import Flight


CHANGE_FEES = {"flexible": 0, "standard": 50, "basic": 100}
BOARDING_GROUPS = {"first": 1, "business": 2, "premium economy": 3, "economy": 4}
RESERVED = {"Pending", "Confirmed", "Checked in"}
PAID = {"Confirmed", "Checked in"}


def result_method(method):
    """Return errors in the same format as the other services."""
    @wraps(method)
    def wrapped(*args, **kwargs):
        try:
            return {"success": True, **method(*args, **kwargs)}
        except (ValueError, TypeError, KeyError, OSError, ArithmeticError) as error:
            return {"success": False, "error": str(error)}
    return wrapped


def money(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("Price must be a non-negative number.")
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def time_value(value):
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(value)
    if result.tzinfo is not None:
        raise ValueError("Use the same timezone-free clock as the flight store.")
    return result


def clock(now):
    return time_value(now) if now is not None else datetime.now()


def passenger_count(booking):
    passengers = booking["passengers"]
    if not isinstance(passengers, list) or not passengers:
        raise ValueError("Booking must have at least one passenger.")
    return len(passengers)


class JourneyService:
    """Manage booking changes, check-in, flight operations and reports."""

    def __init__(self, bookings_path="data/bookings.json", flights_path="data/flights.json"):
        self.bookings_path = bookings_path
        self.flights_path = flights_path

    @staticmethod
    def _read(path):
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as file:
            records = json.load(file)
        if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
            raise ValueError("Invalid JSON store.")
        return records

    @staticmethod
    def _write(path, records):
        parent = os.path.dirname(path) or "."
        os.makedirs(parent, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=parent, delete=False) as file:
            temporary = file.name
            try:
                json.dump(records, file, indent=2, allow_nan=False)
            except Exception:
                os.unlink(temporary)
                raise
        try:
            os.replace(temporary, path)
        except OSError:
            os.unlink(temporary)
            raise

    def _save(self, bookings, flights, original_bookings):
        """Write both stores; roll back bookings if the flight write fails."""
        self._write(self.bookings_path, bookings)
        try:
            self._write(self.flights_path, flights)
        except OSError:
            self._write(self.bookings_path, original_bookings)
            raise

    @staticmethod
    def _find(records, key, value):
        for record in records:
            if record.get(key) == value:
                return record
        raise ValueError(f"{key.replace('_', ' ').capitalize()} not found.")

    def _booking(self, bookings, reference, user_id):
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("User ID is required.")
        booking = self._find(bookings, "booking_reference", reference)
        if booking.get("user_id") != user_id:
            raise ValueError("Booking not found for this user.")
        return booking

    def _flight(self, flights, flight_id):
        return self._find(flights, "flight_id", flight_id)

    @staticmethod
    def _departure(flight):
        return time_value(flight["departure_time"]) + timedelta(minutes=flight.get("delay_minutes", 0))

    @classmethod
    def _status(cls, flight, now):
        if flight.get("status") == "Cancelled":
            return "Cancelled"
        if flight.get("status") == "Departed" or now >= cls._departure(flight):
            return "Departed"
        if flight.get("delay_minutes", 0) > 0 or flight.get("status") == "Delayed":
            return "Delayed"
        return "Scheduled"

    @staticmethod
    def _admin(actor):
        if getattr(actor, "role", None) != "admin":
            raise ValueError("Admin access is required.")

    @staticmethod
    def _fare(booking):
        fare = booking.get("fare_type", "basic")
        if not isinstance(fare, str) or fare.lower() not in CHANGE_FEES:
            raise ValueError("Invalid fare type.")
        return fare.lower()

    @staticmethod
    def _release(flight, count):
        flight["seats_available"] = min(flight["seat_capacity"], flight["seats_available"] + count)

    @staticmethod
    def _promote(bookings, flight, now):
        """Promote in FIFO order, without skipping a party that will not fit."""
        if JourneyService._status(flight, now) in {"Cancelled", "Departed"}:
            return []
        promoted = []
        for booking in bookings:
            if booking.get("flight_id") != flight["flight_id"] or booking.get("status") != "Waitlisted":
                continue
            count = passenger_count(booking)
            if flight["seats_available"] < count:
                break
            flight["seats_available"] -= count
            booking["status"] = "Pending"
            promoted.append(booking["booking_reference"])
        return promoted

    # Sprint 1, issue #18
    @result_method
    def cancel_booking(self, booking_reference, user_id, now=None):
        now = clock(now)
        bookings = self._read(self.bookings_path)
        original = self._read(self.bookings_path)
        flights = self._read(self.flights_path)
        booking = self._booking(bookings, booking_reference, user_id)
        flight = self._flight(flights, booking["flight_id"])
        if booking["status"] not in RESERVED:
            raise ValueError("Only an active booking can be cancelled.")
        remaining = time_value(flight["departure_time"]) - now
        if remaining <= timedelta(0):
            raise ValueError("The flight has already departed.")
        fare = self._fare(booking)
        total = money(booking["total_price"])
        paid = booking["status"] in PAID
        rate = Decimal(0)
        if paid and fare == "flexible" and remaining > timedelta(hours=24):
            rate = Decimal(1)
        elif paid and fare == "standard" and remaining > timedelta(days=7):
            rate = Decimal("0.5")
        refund = (total * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        self._release(flight, passenger_count(booking))
        booking.update(status="Cancelled", refund_amount=float(refund), was_paid=paid, checked_in=False)
        promoted = self._promote(bookings, flight, now)
        self._save(bookings, flights, original)
        return {"booking": booking, "refund": float(refund), "promoted": promoted}

    # Sprint 1, issue #19
    @result_method
    def change_flight(self, booking_reference, user_id, new_flight_id, now=None):
        now = clock(now)
        bookings = self._read(self.bookings_path)
        original = self._read(self.bookings_path)
        flights = self._read(self.flights_path)
        booking = self._booking(bookings, booking_reference, user_id)
        old = self._flight(flights, booking["flight_id"])
        new = self._flight(flights, new_flight_id)
        if booking["status"] not in {"Pending", "Confirmed"} or booking.get("checked_in"):
            raise ValueError("Only active bookings that have not checked in can be changed.")
        if old["flight_id"] == new["flight_id"]:
            raise ValueError("Choose a different flight.")
        if time_value(old["departure_time"]) - now <= timedelta(hours=2):
            raise ValueError("Flight changes close 2 hours before departure.")
        if self._status(new, now) in {"Cancelled", "Departed"} or time_value(new["departure_time"]) - now <= timedelta(hours=2):
            raise ValueError("The new flight is not available for changes.")
        if (old["origin"], old["destination"]) != (new["origin"], new["destination"]):
            raise ValueError("The new flight must be on the same route.")
        count = passenger_count(booking)
        if new["seats_available"] < count:
            raise ValueError("The new flight does not have enough seats.")
        fee = money(CHANGE_FEES[self._fare(booking)] * count)
        difference = max(Decimal(0), (money(new["price"]) - money(old["price"])) * count)
        cost = fee + difference
        total = money(booking["total_price"]) + cost
        new["seats_available"] -= count
        self._release(old, count)
        booking.update(flight_id=new_flight_id, total_price=float(total), checked_in=False)
        booking.pop("seats", None)
        for passenger in booking["passengers"]:
            if isinstance(passenger, dict):
                passenger.pop("seat", None)
        promoted = self._promote(bookings, old, now)
        self._save(bookings, flights, original)
        return {"booking": booking, "change_fee": float(fee), "fare_difference": float(difference),
                "amount_due": float(cost), "promoted": promoted}

    # Sprint 2, issue #39
    @result_method
    def check_in(self, booking_reference, user_id, now=None):
        now = clock(now)
        bookings = self._read(self.bookings_path)
        booking = self._booking(bookings, booking_reference, user_id)
        flight = self._flight(self._read(self.flights_path), booking["flight_id"])
        if booking["status"] != "Confirmed" or booking.get("checked_in"):
            raise ValueError("Only confirmed bookings can check in.")
        if self._status(flight, now) in {"Cancelled", "Departed"}:
            raise ValueError("The flight is not available for check-in.")
        international = flight.get("is_international")
        if not isinstance(international, bool):
            raise ValueError("The flight must specify whether it is international.")
        remaining = time_value(flight["departure_time"]) - now
        closing = timedelta(hours=2 if international else 1)
        if not closing < remaining <= timedelta(hours=24):
            raise ValueError("Check-in is outside the allowed window.")
        passenger_count(booking)
        if international and any(not isinstance(p, dict) or not isinstance(p.get("passport_number"), str)
                                 or not p["passport_number"].strip() for p in booking["passengers"]):
            raise ValueError("A passport is required for every passenger on international flights.")
        booking.update(checked_in=True, checked_in_at=now.isoformat())
        self._write(self.bookings_path, bookings)
        return {"booking": booking}

    # Sprint 2, issue #40
    @result_method
    def boarding_pass(self, booking_reference, user_id):
        booking = self._booking(self._read(self.bookings_path), booking_reference, user_id)
        flight = self._flight(self._read(self.flights_path), booking["flight_id"])
        if not booking.get("checked_in") or booking["status"] not in PAID or flight.get("status") == "Cancelled":
            raise ValueError("A boarding pass is available only after check-in on an active flight.")
        cabin = flight.get("travel_class", "Economy")
        group = BOARDING_GROUPS.get(cabin.lower())
        if group is None:
            raise ValueError("Unknown cabin class.")
        gate = flight.get("gate")
        if not gate:
            raise ValueError("The departure gate has not been assigned.")
        passenger_count(booking)
        passes = []
        for passenger in booking["passengers"]:
            seat = passenger.get("seat") if isinstance(passenger, dict) else None
            if not seat:
                raise ValueError("Each passenger must have an assigned seat.")
            passes.append({"booking_reference": booking_reference, "flight_id": flight["flight_id"],
                           "passenger": f"{passenger['first_name']} {passenger['last_name']}",
                           "gate": gate, "seat": seat, "boarding_group": group})
        return {"boarding_passes": passes}

    # Sprint 2, issue #41
    @result_method
    def flight_status(self, flight_id, now=None):
        flight = self._flight(self._read(self.flights_path), flight_id)
        delay = flight.get("delay_minutes", 0)
        return {"flight_id": flight_id, "status": self._status(flight, clock(now)),
                "delay_minutes": delay, "compensation_flag": delay > 180}

    @result_method
    def update_flight_status(self, actor, flight_id, status, delay_minutes=0, now=None):
        self._admin(actor)
        if status not in {"Scheduled", "Delayed", "Cancelled", "Departed"}:
            raise ValueError("Invalid flight status.")
        if isinstance(delay_minutes, bool) or not isinstance(delay_minutes, int) or delay_minutes < 0:
            raise ValueError("Delay must be a non-negative number of minutes.")
        if status == "Delayed" and delay_minutes == 0:
            raise ValueError("A delayed flight must specify a delay.")
        if status == "Scheduled" and delay_minutes:
            raise ValueError("Scheduled flights cannot have a recorded delay.")
        bookings = self._read(self.bookings_path)
        original = self._read(self.bookings_path)
        flights = self._read(self.flights_path)
        flight = self._flight(flights, flight_id)
        flight.update(status=status, delay_minutes=delay_minutes)
        flagged = []
        for booking in bookings:
            if booking.get("flight_id") == flight_id and booking["status"] != "Cancelled":
                booking["flight_cancelled"] = status == "Cancelled"
                if status == "Cancelled":
                    flagged.append(booking["booking_reference"])
        self._save(bookings, flights, original)
        return {"flight": flight, "flagged_bookings": flagged, "compensation_flag": delay_minutes > 180}

    # Sprint 3, issue #54
    @staticmethod
    def _validate_flight(flight):
        for field in ("flight_id", "origin", "destination"):
            value = flight[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} is required.")
        for field in ("origin", "destination"):
            if not re.fullmatch(r"[A-Z]{3}", flight[field]):
                raise ValueError("Airports must use three-letter uppercase codes.")
        if flight["origin"] == flight["destination"]:
            raise ValueError("Origin and destination must be different.")
        departure = time_value(flight["departure_time"])
        arrival = time_value(flight["arrival_time"])
        if arrival <= departure:
            raise ValueError("Arrival must be after departure.")
        flight["departure_time"] = departure.isoformat()
        flight["arrival_time"] = arrival.isoformat()
        capacity = flight["seat_capacity"]
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity <= 0:
            raise ValueError("Capacity must be a positive whole number.")
        money(flight["price"])
        if "is_international" in flight and flight["is_international"] is not None and not isinstance(flight["is_international"], bool):
            raise ValueError("International flag must be true or false.")

    @result_method
    def add_flight(self, actor, flight):
        self._admin(actor)
        flights = self._read(self.flights_path)
        new = dict(flight)
        if not new.keys() <= {field.name for field in fields(Flight)}:
            raise ValueError("Unknown flight fields.")
        self._validate_flight(new)
        if any(f.get("flight_id") == new["flight_id"] for f in flights):
            raise ValueError("Flight ID already exists.")
        new.update(seats_available=new["seat_capacity"], status="Scheduled", delay_minutes=0)
        flights.append(new)
        self._write(self.flights_path, flights)
        return {"flight": new}

    @result_method
    def edit_flight(self, actor, flight_id, **changes):
        self._admin(actor)
        allowed = {"origin", "destination", "departure_time", "arrival_time", "price",
                   "seat_capacity", "travel_class", "airline", "stops", "is_international", "gate"}
        if not changes or not changes.keys() <= allowed:
            raise ValueError("Invalid flight fields.")
        flights = self._read(self.flights_path)
        bookings = self._read(self.bookings_path)
        flight = self._flight(flights, flight_id)
        booked = flight["seat_capacity"] - flight["seats_available"]
        updated = {**flight, **changes}
        self._validate_flight(updated)
        if booked > updated["seat_capacity"] + updated["seat_capacity"] // 20:
            raise ValueError("New capacity is below the reserved seats.")
        if booked and any(updated[k] != flight[k] for k in ("origin", "destination")):
            raise ValueError("Cannot change the route when seats are reserved.")
        updated["seats_available"] = updated["seat_capacity"] - booked
        flight.update(updated)
        original = self._read(self.bookings_path)
        promoted = self._promote(bookings, flight, clock(None))
        self._save(bookings, flights, original)
        return {"flight": flight, "promoted": promoted}

    @result_method
    def remove_flight(self, actor, flight_id):
        self._admin(actor)
        flights = self._read(self.flights_path)
        booking = self._read(self.bookings_path)
        flight = self._flight(flights, flight_id)
        if any(b.get("flight_id") == flight_id for b in booking):
            raise ValueError("Flights with bookings cannot be removed.")
        flights.remove(flight)
        self._write(self.flights_path, flights)
        return {"flight_id": flight_id}

    # Sprint 3, issue #55
    @result_method
    def reserve_or_waitlist(self, booking, now=None):
        """Allocation hook for booking creation. Call once with a new record."""
        now = clock(now)
        bookings = self._read(self.bookings_path)
        original = self._read(self.bookings_path)
        flights = self._read(self.flights_path)
        new = dict(booking)
        reference = new["booking_reference"]
        if not isinstance(reference, str) or not reference.strip() or not new.get("user_id"):
            raise ValueError("Booking reference and user ID are required.")
        if any(b.get("booking_reference") == reference for b in bookings):
            raise ValueError("Booking reference already exists.")
        flight = self._flight(flights, new["flight_id"])
        if self._status(flight, now) in {"Cancelled", "Departed"}:
            raise ValueError("The flight is not available.")
        count = passenger_count(new)
        if count > flight["seat_capacity"]:
            raise ValueError("Passenger party exceeds flight capacity.")
        money(new["total_price"])
        waiting = any(b.get("flight_id") == flight["flight_id"] and b.get("status") == "Waitlisted" for b in bookings)
        limit = flight["seat_capacity"] // 20
        if not waiting and flight["seats_available"] + limit >= count:
            flight["seats_available"] -= count
            new["status"] = "Pending"
        else:
            new["status"] = "Waitlisted"
        new["checked_in"] = False
        bookings.append(new)
        self._save(bookings, flights, original)
        return {"booking": new}

    @result_method
    def promote_waitlist(self, flight_id, now=None):
        bookings = self._read(self.bookings_path)
        original = self._read(self.bookings_path)
        flights = self._read(self.flights_path)
        flight = self._flight(flights, flight_id)
        promoted = self._promote(bookings, flight, clock(now))
        self._save(bookings, flights, original)
        return {"promoted": promoted}

    # Sprint 3, issue #56
    @result_method
    def revenue_report(self, actor, group_by="flight", start_date=None, end_date=None):
        self._admin(actor)
        if group_by not in {"flight", "route"}:
            raise ValueError("Group by flight or route.")
        start = datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else None
        end = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else None
        if start and end and start > end:
            raise ValueError("Start date cannot be after end date.")
        bookings = self._read(self.bookings_path)
        flights = self._read(self.flights_path)
        groups = {}
        for flight in flights:
            day = time_value(flight["departure_time"]).date()
            if (start and day < start) or (end and day > end):
                continue
            key = flight["flight_id"] if group_by == "flight" else f"{flight['origin']}-{flight['destination']}"
            group = groups.setdefault(key, {"key": key, "revenue": Decimal(0), "seats_booked": 0, "capacity": 0})
            group["capacity"] += flight["seat_capacity"]
            for booking in bookings:
                if booking.get("flight_id") != flight["flight_id"]:
                    continue
                status = booking["status"]
                if status in RESERVED and flight.get("status") != "Cancelled":
                    group["seats_booked"] += passenger_count(booking)
                if status in PAID:
                    group["revenue"] += money(booking["total_price"])
                elif status == "Cancelled" and booking.get("was_paid"):
                    group["revenue"] += max(Decimal(0), money(booking["total_price"]) - money(booking.get("refund_amount", 0)))
        for group in groups.values():
            group["revenue"] = float(group["revenue"])
            group["load_factor"] = round(group["seats_booked"] / group["capacity"] * 100, 2)
        return {"reports": list(groups.values())}
