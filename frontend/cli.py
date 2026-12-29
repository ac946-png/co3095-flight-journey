from services.booking_service import BookingService
from services.connection_service import ConnectionService
from services.flight_service import FlightService


class FlightJourneyCLI:
    """Text-based interface for the Flight Journey application."""

    def __init__(self):
        self.running = True

    def display_main_menu(self):
        """Display the main application menu."""
        pass

    def handle_main_menu(self):
        """Process user's main menu selection."""
        pass

    def register_user(self):
        """Display user's registration interface."""
        pass

    def login_user(self):
        """Display login interface."""
        pass

    def search_flights(self):
        """Display flight search interface."""
        pass

    def search_journeys(self, origin, destination, departure_date):
        """Display direct flights, or one-stop journeys when there are none."""
        result = ConnectionService().search_journeys(origin, destination, departure_date)
        if not result["success"]:
            print(result["error"])
            return result

        if result["message"]:
            print(result["message"])
        for flight in result["direct_flights"]:
            print(f'{flight.flight_id} | Direct | £{flight.price:.2f} | '
                  f'Total time: {self._format_duration(flight.duration)}')
        for journey in result["connections"]:
            first, second = journey["flights"]
            print(f'{first.flight_id} + {second.flight_id} | '
                  f'Via {journey["connection_airport"]} '
                  f'(layover {self._format_duration(journey["layover"])}) | '
                  f'£{journey["total_price"]:.2f} | '
                  f'Total time: {self._format_duration(journey["total_time"])}')
        return result

    @staticmethod
    def _format_duration(duration):
        """Format a duration in hours and minutes, e.g. 9h 05m."""
        minutes = int(duration.total_seconds()) // 60
        return f"{minutes // 60}h {minutes % 60:02d}m"

    def create_booking(self):
        """Display booking interface."""
        pass

    def search_flexible_dates(self, origin, destination, departure_date):
        """Display the cheapest fare for each day around a date."""
        result = FlightService().search_flexible_dates(origin, destination, departure_date)
        if not result["success"]:
            print(result["error"])
            return result

        if result["message"]:
            print(result["message"])
        for day in result["days"]:
            fare = f'£{day["cheapest_fare"]:.2f}' if day["available"] else "No flights"
            print(f'{day["date"]} | {fare}')
        return result

    def view_bookings(self, user_id):
        """Display bookings for the logged-in user."""
        result = BookingService().get_user_bookings(user_id)

        if not result["success"]:
            print(result["error"])
            return

        if result["message"]:
            print(result["message"])
            return

        for title, key in (
            ("Upcoming bookings", "upcoming_bookings"),
            ("Past bookings", "past_bookings"),
        ):
            print(title)
            for booking in result[key]:
                print(
                    f'{booking["booking_reference"]} | '
                    f'Flight: {booking["flight_id"]} | '
                    f'Status: {booking["status"]}'
                )

    def cancel_booking(self, booking_reference, user_id):
        result = BookingService().cancel_booking(booking_reference, user_id)
        if result["success"]:
            print(f'Booking cancelled. Refund: £{result["refund"]:.2f}')
        else:
            print(result["error"])
        return result

    def change_flight(self, booking_reference, user_id, new_flight_id):
        result = BookingService().change_flight(booking_reference, user_id, new_flight_id)
        if result["success"]:
            print(f'Flight changed. Amount due: £{result["amount_due"]:.2f}')
        else:
            print(result["error"])
        return result

    def check_in(self, booking_reference, user_id):
        result = BookingService().check_in(booking_reference, user_id)
        print("Check-in successful." if result["success"] else result["error"])
        return result

    def boarding_pass(self, booking_reference, user_id):
        result = BookingService().boarding_pass(booking_reference, user_id)
        if result["success"]:
            for ticket in result["boarding_passes"]:
                print(f'{ticket["passenger"]} | Flight {ticket["flight_id"]} | '
                      f'Gate {ticket["gate"]} | Seat {ticket["seat"]} | Group {ticket["boarding_group"]}')
        else:
            print(result["error"])
        return result

    def flight_status(self, flight_id):
        result = FlightService().flight_status(flight_id)
        if result["success"]:
            print(f'{flight_id}: {result["status"]} ({result["delay_minutes"]} minutes delay)')
            if result["compensation_flag"]:
                print("Flagged for compensation review.")
        else:
            print(result["error"])
        return result

    def revenue_report(self, actor, group_by="flight", start_date=None, end_date=None):
        result = FlightService().revenue_report(actor, group_by, start_date, end_date)
        if result["success"]:
            for report in result["reports"]:
                print(f'{report["key"]}: £{report["revenue"]:.2f} | Load factor {report["load_factor"]:.2f}%')
        else:
            print(result["error"])
        return result

    def exit_application(self):
        """Exit application."""
        self.running = False

    def run(self):
        """Start application."""
        pass
