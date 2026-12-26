"""
Business logic for CineReserve.

Everything that touches money, seat availability or booking state lives here so
the rules are enforced in ONE place, no matter which client calls the API.
"""
import hashlib
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.utils import timezone

from .constants import (
    CURRENCY,
    DISCOUNT_RATE,
    DISCOUNT_THRESHOLD,
    MAX_SEATS_PER_BOOKING,
    MIN_SEATS_PER_BOOKING,
    SEAT_PRICE,
)
from .exceptions import BookingError
from .models import Booking, BookingSeat, Movie, Seat, User

TWO_PLACES = Decimal("0.01")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def parse_positive_int(raw_value, resource_label: str) -> int:
    """Accepts only positive integer ids; anything else (e.g. 'abc', '0', '-3') -> 400."""
    text = str(raw_value).strip()
    if not text.isdigit() or int(text) <= 0:
        raise BookingError(
            400,
            "INVALID_ID",
            f"Invalid {resource_label} id '{raw_value}'. The id must be a positive integer.",
        )
    return int(text)


def money(value) -> Decimal:
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_price(seat_count: int) -> dict:
    """
    Pricing rules (INR):
      - Every seat costs 150.
      - 15% discount when booking 4 or more seats.
      - 1 to 6 seats per booking.
    """
    if seat_count < MIN_SEATS_PER_BOOKING:
        raise ValueError("A booking must contain at least one seat.")
    subtotal = money(SEAT_PRICE * seat_count)
    discount = (
        money(subtotal * DISCOUNT_RATE)
        if seat_count >= DISCOUNT_THRESHOLD
        else money(0)
    )
    total = money(subtotal - discount)
    return {
        "subtotal": subtotal,
        "discount_amount": discount,
        "total_amount": total,
    }


def pricing_rules() -> dict:
    """Pricing metadata sent to the frontend so it never hardcodes the rules."""
    return {
        "price_per_seat": str(money(SEAT_PRICE)),
        "currency": CURRENCY,
        "discount_percent": int(DISCOUNT_RATE * 100),
        "discount_min_seats": DISCOUNT_THRESHOLD,
        "max_seats_per_booking": MAX_SEATS_PER_BOOKING,
    }


def fingerprint_booking_request(user_id: int, movie_id: int, seat_ids) -> str:
    """Stable hash of a booking request, used to detect idempotency-key misuse."""
    canonical = f"{int(user_id)}:{int(movie_id)}:{','.join(str(s) for s in sorted(seat_ids))}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------
BOOKING_SEAT_PREFETCH = Prefetch(
    "booking_seats",
    queryset=BookingSeat.objects.select_related("seat").order_by("seat__row", "seat__number"),
)


def get_booking(booking_id: int) -> Booking:
    """Fetch one booking with everything the serializer needs (404 if missing)."""
    try:
        return (
            Booking.objects.select_related("user", "movie")
            .prefetch_related(BOOKING_SEAT_PREFETCH)
            .get(pk=booking_id)
        )
    except Booking.DoesNotExist:
        raise BookingError(404, "BOOKING_NOT_FOUND", f"No booking found with id {booking_id}.")


def get_user_bookings(user_id: int):
    """Full booking history for a user (newest first), including cancelled bookings."""
    try:
        User.objects.only("id").get(pk=user_id)
    except User.DoesNotExist:
        raise BookingError(404, "USER_NOT_FOUND", f"No user found with id {user_id}.")
    return (
        Booking.objects.filter(user_id=user_id)
        .select_related("user", "movie")
        .prefetch_related(BOOKING_SEAT_PREFETCH)
        .order_by("-created_at", "-id")
    )


def get_seat_map(movie: Movie) -> tuple[list[dict], dict]:
    """
    Live seat availability for a movie, derived from active BookingSeat rows.
    Nothing about seat availability is hardcoded.
    """
    seats = list(movie.seats.all())
    booked_ids = set(
        BookingSeat.objects.filter(
            movie=movie,
            active_seat__isnull=False,
            booking__status=Booking.Status.CONFIRMED,
        ).values_list("active_seat_id", flat=True)
    )
    items = [
        {
            "id": seat.id,
            "seat_number": seat.seat_number,
            "row": seat.row,
            "number": seat.number,
            "status": "booked" if seat.id in booked_ids else "available",
        }
        for seat in seats
    ]
    booked_count = sum(1 for item in items if item["status"] == "booked")
    summary = {
        "total": len(items),
        "available": len(items) - booked_count,
        "booked": booked_count,
    }
    return items, summary


# ---------------------------------------------------------------------------
# Create booking (atomic + row locks + idempotency)
# ---------------------------------------------------------------------------
def _replay_or_conflict(existing: Booking, fingerprint: str) -> None:
    """A stored key may only be replayed for the exact same request."""
    if existing.request_fingerprint != fingerprint:
        raise BookingError(
            409,
            "IDEMPOTENCY_KEY_REUSED",
            "This Idempotency-Key was already used for a different booking request. "
            "Use a new key for a new booking.",
        )


def create_booking(*, user_id: int, movie_id: int, seat_ids: list[int], idempotency_key=None):
    """
    Create a CONFIRMED booking.

    Returns (booking, created):
      - created=True  -> a brand new booking was stored (respond 201)
      - created=False -> an idempotent replay returned the original booking (respond 200)

    Concurrency strategy
    --------------------
    1. `SELECT ... FOR UPDATE` on the Movie row serialises all booking attempts
       for the same show, so availability checks never race each other.
    2. Seat rows are also locked (ordered by id) before being reserved.
    3. Two database UNIQUE constraints act as a final safety net:
         - Booking.idempotency_key  (one booking per key)
         - BookingSeat(movie, active_seat)  (one active reservation per seat)
    """
    key = str(idempotency_key).strip() if idempotency_key is not None else ""
    key = key or None
    if key is not None and len(key) > 100:
        raise BookingError(
            400, "INVALID_IDEMPOTENCY_KEY", "Idempotency-Key must be at most 100 characters long."
        )

    seat_ids = [int(seat_id) for seat_id in seat_ids]
    fingerprint = fingerprint_booking_request(user_id, movie_id, seat_ids)

    # Fast path: this exact request was already processed earlier.
    if key is not None:
        existing = Booking.objects.filter(idempotency_key=key).first()
        if existing is not None:
            _replay_or_conflict(existing, fingerprint)
            return get_booking(existing.pk), False

    try:
        with transaction.atomic():
            # Lock the show first. Every booking/cancellation for this movie
            # takes this same lock first, so they run one at a time and in a
            # consistent order (no deadlocks).
            try:
                movie = Movie.objects.select_for_update().get(pk=movie_id, is_active=True)
            except Movie.DoesNotExist:
                raise BookingError(404, "MOVIE_NOT_FOUND", f"No active movie found with id {movie_id}.")

            # Re-check the key now that we hold the lock: a concurrent duplicate
            # of this same request may have committed while we were waiting.
            if key is not None:
                existing = Booking.objects.filter(idempotency_key=key).first()
                if existing is not None:
                    _replay_or_conflict(existing, fingerprint)
                    return get_booking(existing.pk), False

            try:
                user = User.objects.get(pk=user_id)
            except User.DoesNotExist:
                raise BookingError(404, "USER_NOT_FOUND", f"No user found with id {user_id}.")

            now = timezone.now()
            if movie.showtime <= now:
                local_showtime = timezone.localtime(movie.showtime)
                raise BookingError(
                    409,
                    "SHOW_ALREADY_STARTED",
                    f"Bookings for '{movie.title}' are closed because the show has already started "
                    f"({local_showtime:%d %b %Y at %I:%M %p} IST).",
                    details={"showtime": movie.showtime.isoformat()},
                )

            # Lock the requested seats and verify they all belong to this movie.
            seats = list(
                Seat.objects.select_for_update()
                .filter(movie=movie, pk__in=seat_ids)
                .order_by("id")
            )
            if len(seats) != len(seat_ids):
                invalid = sorted(set(seat_ids) - {seat.id for seat in seats})
                raise BookingError(
                    400,
                    "INVALID_SEATS",
                    "One or more selected seats are invalid or do not belong to this movie.",
                    details={"invalid_seat_ids": invalid},
                )

            # Availability comes from the database, never from client input.
            taken = list(
                BookingSeat.objects.filter(
                    movie=movie,
                    active_seat_id__in=seat_ids,
                    booking__status=Booking.Status.CONFIRMED,
                )
                .select_related("seat")
                .order_by("seat__row", "seat__number")
            )
            if taken:
                labels = [line.seat.seat_number for line in taken]
                raise BookingError(
                    409,
                    "SEAT_ALREADY_BOOKED",
                    f"Seat(s) {', '.join(labels)} are already booked for this show. "
                    "Please choose different seats.",
                    details={"unavailable_seats": labels},
                )

            # All prices are calculated here on the backend.
            price = calculate_price(len(seat_ids))

            booking = Booking.objects.create(
                user=user,
                movie=movie,
                status=Booking.Status.CONFIRMED,
                seat_count=len(seat_ids),
                subtotal=price["subtotal"],
                discount_amount=price["discount_amount"],
                total_amount=price["total_amount"],
                idempotency_key=key,
                request_fingerprint=fingerprint if key else "",
            )
            BookingSeat.objects.bulk_create(
                [
                    BookingSeat(
                        booking=booking,
                        movie=movie,
                        seat=seat,
                        active_seat=seat,  # marks the reservation as active
                        unit_price=SEAT_PRICE,
                    )
                    for seat in seats
                ]
            )
    except IntegrityError:
        # Safety net if a UNIQUE constraint fired despite the row locks
        # (e.g. same idempotency key sent concurrently for two different movies).
        if key is not None:
            existing = Booking.objects.filter(idempotency_key=key).first()
            if existing is not None:
                _replay_or_conflict(existing, fingerprint)
                return get_booking(existing.pk), False
        raise BookingError(
            409,
            "SEAT_ALREADY_BOOKED",
            "One or more selected seats were just booked by another user. "
            "Please choose different seats.",
        )

    return get_booking(booking.pk), True


# ---------------------------------------------------------------------------
# Cancel booking (atomic, releases seats, rejects repeats)
# ---------------------------------------------------------------------------
def cancel_booking(booking_id: int) -> Booking:
    """
    Cancel a CONFIRMED booking and release its seats.

    - The Movie row is locked first (same order as create_booking), then the
      Booking row, so two simultaneous cancellation requests are serialised
      and only the first one succeeds.
    - Setting `active_seat = NULL` releases the seats immediately: the unique
      constraint no longer blocks them and the seat map shows them available.
    - The Booking / BookingSeat rows are kept (status CANCELLED) so booking
      history stays accurate.
    """
    with transaction.atomic():
        movie_id = (
            Booking.objects.filter(pk=booking_id).values_list("movie_id", flat=True).first()
        )
        if movie_id is None:
            raise BookingError(404, "BOOKING_NOT_FOUND", f"No booking found with id {booking_id}.")

        Movie.objects.select_for_update().get(pk=movie_id)  # same lock order as create_booking
        booking = Booking.objects.select_for_update().get(pk=booking_id)

        if booking.status == Booking.Status.CANCELLED:
            raise BookingError(
                409,
                "BOOKING_ALREADY_CANCELLED",
                f"Booking {booking.booking_reference} is already cancelled. "
                "Its seats were already released.",
            )

        # Release the seats: they become bookable again right away.
        BookingSeat.objects.filter(booking=booking, active_seat__isnull=False).update(
            active_seat=None
        )
        booking.status = Booking.Status.CANCELLED
        booking.cancelled_at = timezone.now()
        booking.save(update_fields=["status", "cancelled_at"])

    return get_booking(booking_id)
