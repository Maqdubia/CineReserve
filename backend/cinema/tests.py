"""
CineReserve test suite.

Run with:  python manage.py test cinema -v 2
(MySQL must be running; Django creates and destroys the `test_cinereserve` database.)
"""
import threading
from datetime import datetime, timedelta
from decimal import Decimal

from django.db import IntegrityError, close_old_connections, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.test import APIClient, APITestCase

from .models import Booking, BookingSeat, Movie, Seat, User
from .services import calculate_price

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
_movie_counter = {"n": 0}


def create_movie(title="Test Movie", hours_from_now=24, **overrides):
    _movie_counter["n"] += 1
    n = _movie_counter["n"]
    defaults = {
        "title": title,
        "slug": slugify(f"{title}-{n}"),
        "tagline": "A test screening.",
        "description": "A movie created by the test suite.",
        "genre": "Drama",
        "language": "English",
        "duration_minutes": 120,
        "certificate": "U",
        "rating": Decimal("8.0"),
        "showtime": timezone.now() + timedelta(hours=hours_from_now),
        "screen": "Screen 1",
        "poster": "default",
    }
    defaults.update(overrides)
    return Movie.objects.create(**defaults)


def create_user(name="Test User", email=None, phone=""):
    email = email or f"user{User.objects.count() + 1}@example.com"
    return User.objects.create(full_name=name, email=email, phone=phone)


class BookingAPIMixin:
    """Shared convenience methods for API tests."""

    def book(self, user, movie, seats, key=None, extra=None):
        payload = {
            "user_id": user.id,
            "movie_id": movie.id,
            "seat_ids": [seat.id for seat in seats],
        }
        if extra:
            payload.update(extra)
        headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
        return self.client.post("/api/bookings/", payload, format="json", **headers)

    def seats_of(self, movie):
        return list(movie.seats.all())

    def seat(self, movie, number):
        return movie.seats.get(seat_number=number)

    def seat_map(self, movie):
        response = self.client.get(f"/api/movies/{movie.id}/seats/")
        return {seat["seat_number"]: seat["status"] for seat in response.data["seats"]}


# ---------------------------------------------------------------------------
# Model / pricing unit tests
# ---------------------------------------------------------------------------
class ModelTests(APITestCase):
    def test_new_movie_automatically_gets_exactly_20_unique_seats(self):
        movie = create_movie()
        seats = list(movie.seats.values_list("seat_number", flat=True))
        self.assertEqual(len(seats), 20)
        self.assertEqual(len(set(seats)), 20)
        self.assertEqual(seats[:3], ["A1", "A2", "A3"])
        self.assertEqual(seats[-1], "B10")

    def test_duplicate_seat_number_in_same_movie_is_rejected_by_database(self):
        movie = create_movie()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Seat.objects.create(movie=movie, seat_number="A1", row="A", number=1)

    def test_same_seat_number_is_allowed_in_a_different_movie(self):
        movie_one = create_movie("Movie One")
        movie_two = create_movie("Movie Two")
        self.assertNotEqual(self.seat_number_id(movie_one, "A1"), self.seat_number_id(movie_two, "A1"))

    @staticmethod
    def seat_number_id(movie, seat_number):
        return movie.seats.get(seat_number=seat_number).id

    def test_user_email_is_unique(self):
        create_user(email="same@example.com")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                create_user(email="same@example.com")

    def test_price_calculation_rules(self):
        self.assertEqual(calculate_price(1)["total_amount"], Decimal("150.00"))
        self.assertEqual(calculate_price(3)["total_amount"], Decimal("450.00"))
        self.assertEqual(calculate_price(3)["discount_amount"], Decimal("0.00"))

        four = calculate_price(4)
        self.assertEqual(four["subtotal"], Decimal("600.00"))
        self.assertEqual(four["discount_amount"], Decimal("90.00"))
        self.assertEqual(four["total_amount"], Decimal("510.00"))

        five = calculate_price(5)
        self.assertEqual(five["discount_amount"], Decimal("112.50"))
        self.assertEqual(five["total_amount"], Decimal("637.50"))

        six = calculate_price(6)
        self.assertEqual(six["subtotal"], Decimal("900.00"))
        self.assertEqual(six["discount_amount"], Decimal("135.00"))
        self.assertEqual(six["total_amount"], Decimal("765.00"))


# ---------------------------------------------------------------------------
# Movies & seats API
# ---------------------------------------------------------------------------
class MovieAPITests(BookingAPIMixin, APITestCase):
    def setUp(self):
        self.future_movie = create_movie("Upcoming Hit", hours_from_now=24)
        self.past_movie = create_movie("Past Show", hours_from_now=-2)

    def test_list_movies_returns_live_availability_and_pricing(self):
        response = self.client.get("/api/movies/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

        by_id = {movie["id"]: movie for movie in response.data}
        upcoming = by_id[self.future_movie.id]
        self.assertEqual(upcoming["total_seats"], 20)
        self.assertEqual(upcoming["available_seats"], 20)
        self.assertEqual(upcoming["booked_seats"], 0)
        self.assertEqual(upcoming["price_per_seat"], "150.00")
        self.assertTrue(upcoming["is_booking_open"])
        self.assertIn("showtime", upcoming)
        self.assertIn("screen", upcoming)

        past = by_id[self.past_movie.id]
        self.assertFalse(past["is_booking_open"])

    def test_movie_list_availability_reflects_bookings(self):
        user = create_user()
        seats = self.seats_of(self.future_movie)[:3]
        self.assertEqual(self.book(user, self.future_movie, seats).status_code, 201)

        response = self.client.get("/api/movies/")
        upcoming = {m["id"]: m for m in response.data}[self.future_movie.id]
        self.assertEqual(upcoming["booked_seats"], 3)
        self.assertEqual(upcoming["available_seats"], 17)
        self.assertEqual(upcoming["total_seats"], 20)

    def test_movie_detail_and_not_found_cases(self):
        response = self.client.get(f"/api/movies/{self.future_movie.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Upcoming Hit")

        missing = self.client.get("/api/movies/999999/")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.data["error"]["code"], "MOVIE_NOT_FOUND")

        malformed = self.client.get("/api/movies/not-a-number/")
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(malformed.data["error"]["code"], "INVALID_ID")

    def test_inactive_movie_is_hidden(self):
        hidden = create_movie("Hidden Movie", is_active=False)
        self.assertEqual(self.client.get(f"/api/movies/{hidden.id}/seats/").status_code, 404)
        listed_ids = [movie["id"] for movie in self.client.get("/api/movies/").data]
        self.assertNotIn(hidden.id, listed_ids)

    def test_seat_map_lists_20_seats_with_pricing_metadata(self):
        response = self.client.get(f"/api/movies/{self.future_movie.id}/seats/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["seats"]), 20)
        self.assertEqual(
            [seat["seat_number"] for seat in response.data["seats"]],
            [f"{row}{n}" for row in ("A", "B") for n in range(1, 11)],
        )
        self.assertTrue(all(seat["status"] == "available" for seat in response.data["seats"]))
        self.assertEqual(response.data["summary"], {"total": 20, "available": 20, "booked": 0})
        self.assertEqual(response.data["pricing"]["price_per_seat"], "150.00")
        self.assertEqual(response.data["pricing"]["discount_percent"], 15)
        self.assertEqual(response.data["pricing"]["discount_min_seats"], 4)
        self.assertEqual(response.data["pricing"]["max_seats_per_booking"], 6)
        self.assertEqual(response.data["movie"]["title"], "Upcoming Hit")

    def test_seat_map_marks_booked_seats_and_ignores_cancelled_bookings(self):
        user = create_user()
        seats = self.seats_of(self.future_movie)[:2]
        booking = self.book(user, self.future_movie, seats).data

        seat_map = self.seat_map(self.future_movie)
        self.assertEqual(seat_map["A1"], "booked")
        self.assertEqual(seat_map["A2"], "booked")
        self.assertEqual(seat_map["A3"], "available")

        self.client.post(f"/api/bookings/{booking['id']}/cancel/")
        seat_map = self.seat_map(self.future_movie)
        self.assertEqual(seat_map["A1"], "available")
        self.assertEqual(seat_map["A2"], "available")


# ---------------------------------------------------------------------------
# Booking creation, pricing, validation
# ---------------------------------------------------------------------------
class BookingCreateTests(BookingAPIMixin, APITestCase):
    def setUp(self):
        self.user = create_user("Aarav Sharma", email="aarav@example.com", phone="9876543210")
        self.other_user = create_user("Diya Patel", email="diya@example.com")
        self.movie = create_movie("Upcoming Hit", hours_from_now=24)
        self.other_movie = create_movie("Another Hit", hours_from_now=30)
        self.past_movie = create_movie("Past Show", hours_from_now=-2)
        self.seats = self.seats_of(self.movie)

    # --- happy paths ------------------------------------------------------
    def test_successful_booking_of_two_seats(self):
        response = self.book(self.user, self.movie, self.seats[:2], key="key-two-seats")
        self.assertEqual(response.status_code, 201)
        data = response.data

        self.assertEqual(data["status"], "CONFIRMED")
        self.assertTrue(data["booking_reference"].startswith("CR-"))
        self.assertEqual(data["user"]["id"], self.user.id)
        self.assertEqual(data["user"]["full_name"], "Aarav Sharma")
        self.assertEqual(data["movie"]["title"], "Upcoming Hit")
        self.assertEqual(data["seat_count"], 2)
        self.assertEqual(data["seat_numbers"], ["A1", "A2"])
        self.assertEqual([s["seat_number"] for s in data["seats"]], ["A1", "A2"])
        self.assertEqual(data["seats"][0]["unit_price"], "150.00")
        self.assertEqual(data["subtotal"], "300.00")
        self.assertEqual(data["discount_percent"], 0)
        self.assertEqual(data["discount_amount"], "0.00")
        self.assertEqual(data["total_amount"], "300.00")
        self.assertEqual(data["currency"], "INR")
        self.assertIsNone(data["cancelled_at"])
        self.assertEqual(
            response["Location"], f"/api/bookings/{data['id']}/"
        )

        # Seat map and list reflect the booking immediately.
        seat_map = self.seat_map(self.movie)
        self.assertEqual(seat_map["A1"], "booked")
        self.assertEqual(seat_map["A2"], "booked")
        self.assertEqual(seat_map["A3"], "available")

        # GET booking by id returns the same booking.
        fetched = self.client.get(f"/api/bookings/{data['id']}/")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.data["booking_reference"], data["booking_reference"])

        # Booking history for the user includes it.
        history = self.client.get(f"/api/users/{self.user.id}/bookings/")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.data), 1)
        self.assertEqual(history.data[0]["id"], data["id"])

        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(BookingSeat.objects.filter(active_seat__isnull=False).count(), 2)

    def test_four_seats_get_15_percent_discount(self):
        response = self.book(self.user, self.movie, self.seats[:4])
        self.assertEqual(response.status_code, 201)
        data = response.data
        self.assertEqual(data["seat_count"], 4)
        self.assertEqual(data["subtotal"], "600.00")
        self.assertEqual(data["discount_percent"], 15)
        self.assertEqual(data["discount_amount"], "90.00")
        self.assertEqual(data["total_amount"], "510.00")

    def test_three_seats_do_not_get_discount(self):
        response = self.book(self.user, self.movie, self.seats[:3])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["subtotal"], "450.00")
        self.assertEqual(response.data["discount_amount"], "0.00")
        self.assertEqual(response.data["total_amount"], "450.00")

    def test_five_seats_get_discount_with_paise(self):
        response = self.book(self.user, self.movie, self.seats[:5])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["subtotal"], "750.00")
        self.assertEqual(response.data["discount_amount"], "112.50")
        self.assertEqual(response.data["total_amount"], "637.50")

    def test_six_seats_is_allowed_and_discounted(self):
        response = self.book(self.user, self.movie, self.seats[:6])
        self.assertEqual(response.status_code, 201)
        data = response.data
        self.assertEqual(data["seat_count"], 6)
        self.assertEqual(data["subtotal"], "900.00")
        self.assertEqual(data["discount_percent"], 15)
        self.assertEqual(data["discount_amount"], "135.00")
        self.assertEqual(data["total_amount"], "765.00")
        self.assertEqual(len(data["seats"]), 6)

    def test_remaining_14_seats_can_be_booked_in_separate_valid_bookings(self):
        # 20 seats = 6 + 6 + 6 + 2. Proves no hardcoded availability data.
        for start in (0, 6, 12):
            response = self.book(self.user, self.movie, self.seats[start:start + 6])
            self.assertEqual(response.status_code, 201)
        response = self.book(self.user, self.movie, self.seats[18:20])
        self.assertEqual(response.status_code, 201)

        summary = self.client.get(f"/api/movies/{self.movie.id}/seats/").data["summary"]
        self.assertEqual(summary, {"total": 20, "available": 0, "booked": 20})

        extra = self.book(self.user, self.movie, self.seats[:1])
        self.assertEqual(extra.status_code, 409)
        self.assertEqual(extra.data["error"]["code"], "SEAT_ALREADY_BOOKED")

    def test_client_cannot_override_server_side_price_or_status(self):
        response = self.book(
            self.user,
            self.movie,
            self.seats[:2],
            extra={"total_amount": "1.00", "status": "CANCELLED", "seat_count": 1, "subtotal": "1.00"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["total_amount"], "300.00")
        self.assertEqual(response.data["subtotal"], "300.00")
        self.assertEqual(response.data["status"], "CONFIRMED")
        self.assertEqual(response.data["seat_count"], 2)

    # --- seat count / payload validation ----------------------------------
    def test_seven_seats_is_rejected(self):
        response = self.book(self.user, self.movie, self.seats[:7])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "TOO_MANY_SEATS")
        self.assertIn("maximum of 6 seats", response.data["error"]["message"])
        self.assertEqual(Booking.objects.count(), 0)
        summary = self.client.get(f"/api/movies/{self.movie.id}/seats/").data["summary"]
        self.assertEqual(summary["available"], 20)

    def test_zero_seats_is_rejected(self):
        response = self.client.post(
            "/api/bookings/",
            {"user_id": self.user.id, "movie_id": self.movie.id, "seat_ids": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "TOO_FEW_SEATS")

    def test_duplicate_seat_ids_in_one_request_are_rejected(self):
        seat_id = self.seats[0].id
        response = self.client.post(
            "/api/bookings/",
            {"user_id": self.user.id, "movie_id": self.movie.id, "seat_ids": [seat_id, seat_id]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "DUPLICATE_SEATS")
        self.assertEqual(Booking.objects.count(), 0)

    def test_missing_and_malformed_fields_return_400(self):
        cases = [
            ({}, "REQUIRED"),
            ({"user_id": self.user.id, "movie_id": self.movie.id}, "REQUIRED"),
            ({"user_id": "abc", "movie_id": self.movie.id, "seat_ids": [self.seats[0].id]}, "INVALID"),
            ({"user_id": 0, "movie_id": self.movie.id, "seat_ids": [self.seats[0].id]}, "MIN_VALUE"),
            ({"user_id": self.user.id, "movie_id": self.movie.id, "seat_ids": ["abc"]}, "INVALID"),
            ({"user_id": self.user.id, "movie_id": self.movie.id, "seat_ids": "A1"}, "NOT_A_LIST"),
        ]
        for payload, expected_code in cases:
            with self.subTest(payload=payload):
                response = self.client.post("/api/bookings/", payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"]["code"], expected_code)
        self.assertEqual(Booking.objects.count(), 0)

    def test_unknown_user_or_movie_returns_404(self):
        no_user = self.client.post(
            "/api/bookings/",
            {"user_id": 999999, "movie_id": self.movie.id, "seat_ids": [self.seats[0].id]},
            format="json",
        )
        self.assertEqual(no_user.status_code, 404)
        self.assertEqual(no_user.data["error"]["code"], "USER_NOT_FOUND")

        no_movie = self.client.post(
            "/api/bookings/",
            {"user_id": self.user.id, "movie_id": 999999, "seat_ids": [self.seats[0].id]},
            format="json",
        )
        self.assertEqual(no_movie.status_code, 404)
        self.assertEqual(no_movie.data["error"]["code"], "MOVIE_NOT_FOUND")

    def test_seat_from_another_movie_is_rejected(self):
        foreign_seat = self.other_movie.seats.first()
        response = self.book(self.user, self.movie, [self.seats[0], foreign_seat])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_SEATS")
        self.assertEqual(response.data["error"]["details"]["invalid_seat_ids"], [foreign_seat.id])
        self.assertEqual(Booking.objects.count(), 0)

    # --- conflict handling -------------------------------------------------
    def test_already_reserved_seats_are_rejected_without_partial_booking(self):
        first = self.book(self.user, self.movie, self.seats[:2])
        self.assertEqual(first.status_code, 201)

        # other_user tries A2 (taken) + A3 (free)
        conflict = self.book(self.other_user, self.movie, [self.seats[1], self.seats[2]])
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["error"]["code"], "SEAT_ALREADY_BOOKED")
        self.assertEqual(conflict.data["error"]["details"]["unavailable_seats"], ["A2"])
        self.assertIn("A2", conflict.data["error"]["message"])

        # No partial booking: A3 is still free, and only the first booking exists.
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(self.seat_map(self.movie)["A3"], "available")
        self.assertEqual(
            BookingSeat.objects.filter(active_seat__isnull=False).count(), 2
        )

    def test_booking_for_movie_that_has_started_is_rejected(self):
        past_seat = self.past_movie.seats.first()
        response = self.book(self.user, self.past_movie, [past_seat])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"]["code"], "SHOW_ALREADY_STARTED")
        self.assertIn("already started", response.data["error"]["message"].lower())
        self.assertEqual(Booking.objects.count(), 0)

    # --- idempotency --------------------------------------------------------
    def test_duplicate_submission_with_same_idempotency_key_returns_original_booking(self):
        first = self.book(self.user, self.movie, self.seats[:2], key="idem-key-001")
        self.assertEqual(first.status_code, 201)

        replay = self.book(self.user, self.movie, self.seats[:2], key="idem-key-001")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay["X-Idempotent-Replay"], "true")
        self.assertEqual(replay.data["id"], first.data["id"])
        self.assertEqual(replay.data["booking_reference"], first.data["booking_reference"])
        self.assertEqual(replay.data["total_amount"], "300.00")

        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(BookingSeat.objects.filter(active_seat__isnull=False).count(), 2)

    def test_idempotency_key_works_from_request_body(self):
        payload = {
            "user_id": self.user.id,
            "movie_id": self.movie.id,
            "seat_ids": [self.seats[0].id],
            "idempotency_key": "body-key-001",
        }
        first = self.client.post("/api/bookings/", payload, format="json")
        second = self.client.post("/api/bookings/", payload, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Booking.objects.count(), 1)

    def test_idempotency_key_reused_for_different_request_returns_409(self):
        first = self.book(self.user, self.movie, self.seats[:1], key="idem-key-mismatch")
        self.assertEqual(first.status_code, 201)

        different_seat = self.book(self.user, self.movie, self.seats[1:2], key="idem-key-mismatch")
        self.assertEqual(different_seat.status_code, 409)
        self.assertEqual(different_seat.data["error"]["code"], "IDEMPOTENCY_KEY_REUSED")

        different_user = self.book(self.other_user, self.movie, self.seats[:1], key="idem-key-mismatch")
        self.assertEqual(different_user.status_code, 409)
        self.assertEqual(different_user.data["error"]["code"], "IDEMPOTENCY_KEY_REUSED")

        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(self.seat_map(self.movie)["A2"], "available")

    def test_overlong_idempotency_key_is_rejected(self):
        response = self.book(self.user, self.movie, self.seats[:1], key="x" * 150)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_IDEMPOTENCY_KEY")


# ---------------------------------------------------------------------------
# Cancellation, history and error responses
# ---------------------------------------------------------------------------
class CancellationTests(BookingAPIMixin, APITestCase):
    def setUp(self):
        self.user = create_user("Aarav Sharma", email="aarav@example.com")
        self.other_user = create_user("Diya Patel", email="diya@example.com")
        self.movie = create_movie("Upcoming Hit", hours_from_now=24)
        self.seats = self.seats_of(self.movie)

    def test_cancel_booking_releases_seats_and_keeps_history(self):
        created = self.book(self.user, self.movie, self.seats[:4]).data
        self.assertEqual(created["total_amount"], "510.00")

        cancelled = self.client.post(f"/api/bookings/{created['id']}/cancel/")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data["status"], "CANCELLED")
        self.assertIsNotNone(cancelled.data["cancelled_at"])
        self.assertEqual(cancelled.data["total_amount"], "510.00")
        self.assertEqual(cancelled.data["seat_numbers"], ["A1", "A2", "A3", "A4"])

        # Seats are released immediately.
        seat_map = self.seat_map(self.movie)
        for label in ("A1", "A2", "A3", "A4"):
            self.assertEqual(seat_map[label], "available")
        summary = self.client.get(f"/api/movies/{self.movie.id}/seats/").data["summary"]
        self.assertEqual(summary, {"total": 20, "available": 20, "booked": 0})

        # History is accurate: the cancelled booking is still listed with CANCELLED status.
        history = self.client.get(f"/api/users/{self.user.id}/bookings/").data
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["id"], created["id"])
        self.assertEqual(history[0]["status"], "CANCELLED")
        self.assertIsNotNone(history[0]["cancelled_at"])

        # The BookingSeat rows are kept, but no longer active.
        lines = BookingSeat.objects.filter(booking_id=created["id"])
        self.assertEqual(lines.count(), 4)
        self.assertFalse(lines.filter(active_seat__isnull=False).exists())

        # Another user can now reserve the released seats.
        rebook = self.book(self.other_user, self.movie, self.seats[:4])
        self.assertEqual(rebook.status_code, 201)
        self.assertNotEqual(rebook.data["id"], created["id"])
        self.assertEqual(rebook.data["total_amount"], "510.00")
        self.assertEqual(self.seat_map(self.movie)["A1"], "booked")

        # Each user's history shows only their own booking.
        self.assertEqual(self.client.get(f"/api/users/{self.user.id}/bookings/").data[0]["status"], "CANCELLED")
        other_history = self.client.get(f"/api/users/{self.other_user.id}/bookings/").data
        self.assertEqual([b["status"] for b in other_history], ["CONFIRMED"])

    def test_repeated_cancellation_is_rejected(self):
        created = self.book(self.user, self.movie, self.seats[:2]).data
        first = self.client.post(f"/api/bookings/{created['id']}/cancel/")
        self.assertEqual(first.status_code, 200)
        first_cancelled_at = first.data["cancelled_at"]

        second = self.client.post(f"/api/bookings/{created['id']}/cancel/")
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.data["error"]["code"], "BOOKING_ALREADY_CANCELLED")
        self.assertIn("already cancelled", second.data["error"]["message"].lower())

        booking = Booking.objects.get(pk=created["id"])
        self.assertEqual(booking.status, "CANCELLED")
        # The original cancellation timestamp is not overwritten.
        self.assertEqual(booking.cancelled_at, datetime.fromisoformat(first_cancelled_at))

    def test_invalid_booking_ids(self):
        missing = self.client.get("/api/bookings/999999/")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.data["error"]["code"], "BOOKING_NOT_FOUND")

        malformed = self.client.get("/api/bookings/abc/")
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(malformed.data["error"]["code"], "INVALID_ID")

        zero = self.client.get("/api/bookings/0/")
        self.assertEqual(zero.status_code, 400)

        missing_cancel = self.client.post("/api/bookings/999999/cancel/")
        self.assertEqual(missing_cancel.status_code, 404)
        self.assertEqual(missing_cancel.data["error"]["code"], "BOOKING_NOT_FOUND")

        malformed_cancel = self.client.post("/api/bookings/abc/cancel/")
        self.assertEqual(malformed_cancel.status_code, 400)
        self.assertEqual(malformed_cancel.data["error"]["code"], "INVALID_ID")

    def test_booking_history_is_newest_first_and_includes_all_statuses(self):
        first = self.book(self.user, self.movie, self.seats[:1]).data
        second = self.book(self.user, self.movie, self.seats[1:2]).data
        self.client.post(f"/api/bookings/{first['id']}/cancel/")

        history = self.client.get(f"/api/users/{self.user.id}/bookings/").data
        self.assertEqual([b["id"] for b in history], [second["id"], first["id"]])
        self.assertEqual([b["status"] for b in history], ["CONFIRMED", "CANCELLED"])


class UserAndErrorResponseTests(APITestCase):
    def test_user_create_list_and_duplicate_email(self):
        created = self.client.post(
            "/api/users/",
            {"full_name": "  Nisha Rao ", "email": "Nisha@Example.com", "phone": "9876500000"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["full_name"], "Nisha Rao")
        self.assertEqual(created.data["email"], "nisha@example.com")
        self.assertEqual(created["Location"], f"/api/users/{created.data['id']}/")

        duplicate = self.client.post(
            "/api/users/",
            {"full_name": "Another Nisha", "email": "nisha@example.com"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(duplicate.data["error"]["code"], "EMAIL_ALREADY_EXISTS")

        listed = self.client.get("/api/users/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)

        detail = self.client.get(f"/api/users/{created.data['id']}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["full_name"], "Nisha Rao")

    def test_user_validation_errors(self):
        bad_email = self.client.post("/api/users/", {"full_name": "Test", "email": "not-an-email"}, format="json")
        self.assertEqual(bad_email.status_code, 400)
        self.assertEqual(bad_email.data["error"]["code"], "INVALID")

        short_name = self.client.post("/api/users/", {"full_name": "A", "email": "a@example.com"}, format="json")
        self.assertEqual(short_name.status_code, 400)
        self.assertEqual(short_name.data["error"]["code"], "INVALID_FULL_NAME")

        bad_phone = self.client.post(
            "/api/users/", {"full_name": "Valid Name", "email": "v@example.com", "phone": "abc"}, format="json"
        )
        self.assertEqual(bad_phone.status_code, 400)
        self.assertEqual(bad_phone.data["error"]["code"], "INVALID_PHONE")
        self.assertEqual(User.objects.count(), 0)

    def test_user_bookings_errors_and_empty_history(self):
        user = create_user()
        empty = self.client.get(f"/api/users/{user.id}/bookings/")
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.data, [])

        missing = self.client.get("/api/users/999999/bookings/")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.data["error"]["code"], "USER_NOT_FOUND")

        malformed = self.client.get("/api/users/abc/bookings/")
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(malformed.data["error"]["code"], "INVALID_ID")

    def test_unknown_endpoint_returns_json_404(self):
        response = self.client.get("/api/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["error"]["code"], "NOT_FOUND")

    def test_wrong_http_method_returns_json_405(self):
        response = self.client.delete("/api/movies/")
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response.data["error"]["code"], "METHOD_NOT_ALLOWED")
        self.assertIn("DELETE", response.data["error"]["message"])

    def test_malformed_json_returns_400(self):
        response = self.client.post("/api/bookings/", data="{not valid json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_JSON")


# ---------------------------------------------------------------------------
# Database-level safety net for seat reservations
# ---------------------------------------------------------------------------
class BookingSeatConstraintTests(TransactionTestCase):
    def test_database_blocks_two_active_reservations_for_the_same_seat(self):
        movie = create_movie()
        seat = movie.seats.get(seat_number="A1")
        user_one = create_user(email="one@example.com")
        user_two = create_user(email="two@example.com")

        booking_one = Booking.objects.create(
            user=user_one, movie=movie, seat_count=1, subtotal=150, discount_amount=0, total_amount=150
        )
        booking_two = Booking.objects.create(
            user=user_two, movie=movie, seat_count=1, subtotal=150, discount_amount=0, total_amount=150
        )
        BookingSeat.objects.create(
            booking=booking_one, movie=movie, seat=seat, active_seat=seat, unit_price=150
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BookingSeat.objects.create(
                    booking=booking_two, movie=movie, seat=seat, active_seat=seat, unit_price=150
                )

        # Once the first reservation is released (NULL), the seat can be reserved again.
        BookingSeat.objects.filter(booking=booking_one).update(active_seat=None)
        BookingSeat.objects.create(
            booking=booking_two, movie=movie, seat=seat, active_seat=seat, unit_price=150
        )
        self.assertEqual(BookingSeat.objects.filter(active_seat=seat).count(), 1)


# ---------------------------------------------------------------------------
# Concurrency tests (real threads, real MySQL row locks)
# ---------------------------------------------------------------------------
class ConcurrencyTests(BookingAPIMixin, TransactionTestCase):
    def setUp(self):
        self.movie = create_movie("Concurrency Show", hours_from_now=24)
        self.seats = self.seats_of(self.movie)
        self.user_one = create_user("User One", email="one@example.com")
        self.user_two = create_user("User Two", email="two@example.com")

    def run_concurrently(self, callables):
        """Runs callables in parallel threads released together by a barrier."""
        barrier = threading.Barrier(len(callables))
        results = [None] * len(callables)

        def worker(index, fn):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                results[index] = fn()
            except Exception as exc:  # surfaced by the assertions below
                results[index] = exc
            finally:
                connection.close()

        threads = [
            threading.Thread(target=worker, args=(index, fn))
            for index, fn in enumerate(callables)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        return results

    def test_only_one_of_two_concurrent_users_wins_the_same_seat(self):
        seat = self.seats[0]

        def attempt(user, key):
            def call():
                client = APIClient()
                return client.post(
                    "/api/bookings/",
                    {"user_id": user.id, "movie_id": self.movie.id, "seat_ids": [seat.id]},
                    format="json",
                    HTTP_IDEMPOTENCY_KEY=key,
                )
            return call

        results = self.run_concurrently(
            [attempt(self.user_one, "race-user-one"), attempt(self.user_two, "race-user-two")]
        )
        for result in results:
            self.assertNotIsInstance(result, Exception)

        statuses = sorted(response.status_code for response in results)
        self.assertEqual(statuses, [201, 409])

        winner = next(r for r in results if r.status_code == 201)
        loser = next(r for r in results if r.status_code == 409)
        self.assertEqual(loser.data["error"]["code"], "SEAT_ALREADY_BOOKED")
        self.assertEqual(loser.data["error"]["details"]["unavailable_seats"], ["A1"])

        # Exactly one booking and one active reservation exist for A1.
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(Booking.objects.get().id, winner.data["id"])
        self.assertEqual(BookingSeat.objects.filter(active_seat=seat).count(), 1)
        self.assertEqual(BookingSeat.objects.get(active_seat=seat).booking.user_id, winner.data["user"]["id"])

    def test_concurrent_bookings_for_different_seats_all_succeed(self):
        def attempt(index):
            def call():
                client = APIClient()
                return client.post(
                    "/api/bookings/",
                    {
                        "user_id": self.user_one.id,
                        "movie_id": self.movie.id,
                        "seat_ids": [self.seats[index].id],
                    },
                    format="json",
                    HTTP_IDEMPOTENCY_KEY=f"different-seat-{index}",
                )
            return call

        results = self.run_concurrently([attempt(i) for i in range(5)])
        for result in results:
            self.assertNotIsInstance(result, Exception)
            self.assertEqual(result.status_code, 201)
        self.assertEqual(Booking.objects.count(), 5)
        self.assertEqual(BookingSeat.objects.filter(active_seat__isnull=False).count(), 5)

    def test_concurrent_duplicate_submissions_create_only_one_booking(self):
        seat = self.seats[0]

        def duplicate_submission():
            client = APIClient()
            return client.post(
                "/api/bookings/",
                {"user_id": self.user_one.id, "movie_id": self.movie.id, "seat_ids": [seat.id]},
                format="json",
                HTTP_IDEMPOTENCY_KEY="same-key-concurrent",
            )

        results = self.run_concurrently([duplicate_submission, duplicate_submission])
        for result in results:
            self.assertNotIsInstance(result, Exception)

        statuses = sorted(response.status_code for response in results)
        self.assertEqual(statuses, [200, 201])
        self.assertEqual(results[0].data["id"], results[1].data["id"])
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(BookingSeat.objects.filter(active_seat=seat).count(), 1)

    def test_two_concurrent_duplicate_submissions_for_different_seats_conflict(self):
        # Same idempotency key, different payloads, sent at the same moment:
        # the UNIQUE(idempotency_key) constraint lets only one through and the
        # other receives 409 IDEMPOTENCY_KEY_REUSED.
        def submit(seat, key="shared-key"):
            def call():
                client = APIClient()
                return client.post(
                    "/api/bookings/",
                    {"user_id": self.user_one.id, "movie_id": self.movie.id, "seat_ids": [seat.id]},
                    format="json",
                    HTTP_IDEMPOTENCY_KEY=key,
                )
            return call

        results = self.run_concurrently([submit(self.seats[0]), submit(self.seats[1])])
        for result in results:
            self.assertNotIsInstance(result, Exception)
        self.assertEqual(sorted(r.status_code for r in results), [201, 409])
        loser = next(r for r in results if r.status_code == 409)
        self.assertEqual(loser.data["error"]["code"], "IDEMPOTENCY_KEY_REUSED")
        self.assertEqual(Booking.objects.count(), 1)

    def test_concurrent_cancellations_only_succeed_once(self):
        created = self.book(self.user_one, self.movie, self.seats[:2]).data

        def cancel():
            client = APIClient()
            return client.post(f"/api/bookings/{created['id']}/cancel/")

        results = self.run_concurrently([cancel, cancel])
        for result in results:
            self.assertNotIsInstance(result, Exception)

        statuses = sorted(response.status_code for response in results)
        self.assertEqual(statuses, [200, 409])
        loser = next(r for r in results if r.status_code == 409)
        self.assertEqual(loser.data["error"]["code"], "BOOKING_ALREADY_CANCELLED")

        booking = Booking.objects.get(pk=created["id"])
        self.assertEqual(booking.status, "CANCELLED")
        self.assertFalse(BookingSeat.objects.filter(booking=booking, active_seat__isnull=False).exists())

    def test_cancel_then_immediate_rebook_of_same_seat_succeeds(self):
        created = self.book(self.user_one, self.movie, [self.seats[0]]).data
        self.assertEqual(self.client.post(f"/api/bookings/{created['id']}/cancel/").status_code, 200)
        rebook = self.book(self.user_two, self.movie, [self.seats[0]])
        self.assertEqual(rebook.status_code, 201)
        self.assertNotEqual(rebook.data["id"], created["id"])
        self.assertEqual(rebook.data["user"]["id"], self.user_two.id)
