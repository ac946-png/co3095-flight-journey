
from datetime import datetime
from typing import Optional, Union

from models.passenger import Passenger
from models.user import User
from services.booking_service import BookingService
from services.connection_service import ConnectionService
from services.flight_service import FlightService
from services.permission_service import PermissionService


class FlightJourneyCLI:
    """Text based interface for the Flight Journey application."""

    def __init__(
            self,
            current_user: Optional[Union[User, dict]] = None,
            permission_service: Optional[PermissionService] = None,
    ):
        self.running = True
        self.current_user = current_user
        self.permission_service = (
            permission_service if permission_service is not None else PermissionService()
        )

    def _current_user_id(self) -> str:
        """Returning the current user's ID, or an empty string if not logged in."""
        if isinstance(self.current_user, User):
            return self.current_user.user_id.strip()
        if isinstance(self.current_user, dict):
            value = self.current_user.get("user_id", "")
            return value.strip() if isinstance(value, str) else ""
        return ""

    def _check_admin(self) -> bool:
        """Verifying that the current user has the admin role."""
        result = self.permission_service.require_admin(self.current_user)
        if not result["success"]:
            print(result["error"])
            return False
        return True

    def _check_permission(self, permission: str) -> bool:
        """Verifying that the current user has the required permissions."""
        result = self.permission_service.check_permission(self.current_user, permission)
        if not result["success"]:
            print(result["error"])
            return False
        return True

    def display_main_menu(self):
        """Displaying the application's main menu."""
        print("\n=== Flight Journey ===")
        print("1. Register")
        print("2. Login")
        print("3. Search flights")
        print("4. Create booking")
        print("5. View bookings")
        print("6. Cancel booking")
        if self.permission_service.can_access_admin_menu(self.current_user):
            print("7. Admin menu")
        print("0. Exit")

    def handle_main_menu(self, choice: Optional[str] = None) -> bool:
        """Processing user's main menu selection."""
        selected = (
            input("Select an option: ").strip()
            if choice is None
            else str(choice).strip()
        )
        actions = {
            "1": self.register_user,
            "2": self.login_user,
            "3": self.search_flights,
            "4": self.create_booking,
            "0": self.exit_application,
        }

        if selected in actions:
            actions[selected]()
            return True

        if selected == "5":
            user_id = self._current_user_id()
            if not user_id:
                print("You must be logged in to view bookings.")
                return False
            self.view_bookings(user_id)
            return True

        if selected == "6":
            user_id = self._current_user_id()
            if not user_id:
                print("You must be logged in to cancel a booking.")
                return False
            if choice is None:
                booking_reference = input("Enter booking reference: ").strip()
                self.cancel_booking(booking_reference, user_id)
            return True

        if selected == "7":
            if not self.display_admin_menu():
                return False
            if choice is None:
                return self.handle_admin_menu()
            return True

        print("Invalid menu option.")
        return False

    def display_admin_menu(self) -> bool:
        """Displaying the admin menu only to users with the admin role."""
        if not self._check_admin():
            return False

        print("\n=== Admin Menu ===")
        print("1. Manage flights")
        print("2. Manage users")
        print("3. Manage promo codes")
        print("4. View all bookings")
        print("5. Revenue reports")
        print("0. Back to main menu")
        return True

    def handle_admin_menu(self, choice: Optional[str] = None) -> bool:
        """Checking the user's role and processing an admin menu selection."""
        if not self._check_admin():
            return False

        selected = (
            input("Select an admin option: ").strip()
            if choice is None
            else str(choice).strip()
        )
        if selected == "0":
            return True

        access = self.permission_service.check_admin_menu_option(
            self.current_user, selected
        )
        if not access["success"]:
            print(access["error"])
            return False

        actions = {
            "1": self.manage_flights,
            "2": self.manage_users,
            "3": self.manage_promos,
            "4": self.view_all_bookings,
            "5": self.view_revenue_report,
        }
        return actions[selected]()

    def manage_flights(self) -> bool:
        """Displaying flight management interface after checking admin role."""
        if not self._check_admin() or not self._check_permission("manage_flights"):
            return False
        print("Flight management menu.")
        return True

    def manage_users(self) -> bool:
        """Displaying user management interface after checking admin role."""
        if not self._check_admin() or not self._check_permission("manage_users"):
            return False
        print("User management menu.")
        return True

    def manage_promos(self) -> bool:
        """Displaying promo code management interface after checking admin role."""
        if not self._check_admin() or not self._check_permission("manage_promos"):
            return False
        print("Promo code management menu.")
        return True

    def view_all_bookings(self) -> bool:
        """Displaying all bookings after checking admin role."""
        if not self._check_admin() or not self._check_permission("view_all_bookings"):
            return False
        print("All bookings view.")
        return True

    def view_revenue_report(self) -> bool:
        """Displaying revenue reports after checking admin role."""
        if not self._check_admin() or not self._check_permission("view_reports"):
            return False
        print("Revenue reports menu.")
        return True

    def register_user(self):
        """Displaying user's registration interface."""
        pass

    def login_user(self):
        """Displaying login interface."""
        pass

    def search_flights(self):
        """Display flight search interface."""
        pass

    def search_journeys(self, origin, destination, departure_date):
        """Display direct flights, or one stop journeys when there are none."""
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
        """Allow a logged-in user to book a selected direct flight."""

        # 1. Check login and booking permission
        if not self._check_permission("create_booking"):
            return False

        user_id = self._current_user_id()
        if not user_id:
            print("You must be logged in to create a booking.")
            return False

        # 2. Collect flight search details
        print("\n=== Create Booking ===")
        origin = input("Origin airport code: ").strip().upper()
        destination = input("Destination airport code: ").strip().upper()
        departure_date = input("Departure date (DD-MM-YYYY): ").strip()

        # 3. Search for available flights
        result = FlightService().search_flights(
            origin,
            destination,
            departure_date
        )

        if not result["success"]:
            print(result["error"])
            return False

        if result["message"]:
            print(result["message"])

        flights = result["outbound_flights"]

        if not flights:
            return False

        # 4. Display available direct flights
        print("\nAvailable flights:")
        for flight in flights:
            print(
                f"{flight.flight_id} | "
                f"{flight.origin} to {flight.destination} | "
                f"{flight.departure_time.strftime('%d-%m-%Y %H:%M')} | "
                f"£{flight.price:.2f} | "
                f"Seats available: {flight.seats_available}"
            )

        # 5. Select a flight
        flight_id = input(
            "\nEnter the flight ID you want to book: "
        ).strip()

        selected_flight = next(
            (
                flight for flight in flights
                if flight.flight_id.lower() == flight_id.lower()
            ),
            None
        )

        if selected_flight is None:
            print("Invalid flight selection.")
            return False

        # 6. Collect passenger details
        try:
            passenger_count = int(
                input("Number of passengers: ").strip()
            )
        except ValueError:
            print("Please enter a valid number of passengers.")
            return False

        if passenger_count < 1:
            print("At least one passenger is required.")
            return False

        if passenger_count > 9:
            print("A maximum of 9 passengers is allowed per booking.")
            return False

        if passenger_count > selected_flight.seats_available:
            print("Not enough seats available for this booking.")
            return False

        passengers = []

        for number in range(1, passenger_count + 1):
            print(f"\nPassenger {number}")

            first_name = input("First name: ").strip()
            last_name = input("Last name: ").strip()
            dob_input = input("Date of birth (DD-MM-YYYY): ").strip()
            nationality = input(
                "Nationality (e.g. British, American, Italian): "
            ).strip()
            passport_number = input("Passport number: ").strip()

            try:
                dob = datetime.strptime(
                    dob_input, "%d-%m-%Y"
                ).date()
            except ValueError:
                print("Invalid date of birth.")
                return False

            passenger = Passenger(
                passenger_id=f"P{number}",
                first_name=first_name,
                last_name=last_name,
                date_of_birth=dob,
                passport_number=passport_number,
                nationality=nationality,
            )

            passengers.append(passenger)

        # 7. Create the booking
        booking_result = BookingService().create_booking(
            user_id,
            selected_flight.flight_id,
            passengers
        )

        if not booking_result["success"]:
            print(booking_result["error"])
            return False

        # 8. Display booking confirmation
        booking = booking_result["booking"]

        print("\nBooking created successfully!")
        print(f"Booking reference: {booking['booking_reference']}")
        print(f"Flight: {booking['flight_id']}")
        print(f"Passengers: {len(booking['passengers'])}")
        print(f"Total price: £{booking['total_price']:.2f}")
        print(f"Status: {booking['status']}")

        print("\nPassenger details:")
        for passenger in booking["passengers"]:
            print(
                f"{passenger['first_name']} {passenger['last_name']} | "
                f"{passenger['passenger_type']} | "
                f"{passenger['nationality']}"
            )

        return booking_result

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
        access = self.permission_service.check_permission(actor, "view_reports")
        if not access["success"]:
            print(access["error"])
            return access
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
        while self.running:
            self.display_main_menu()
            self.handle_main_menu()