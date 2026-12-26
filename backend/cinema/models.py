import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver

from .constants import (
    BOOKING_STATUS_CANCELLED,
    BOOKING_STATUS_CONFIRMED,
    CURRENCY,
    SEAT_ROWS,
    SEATS_PER_ROW,
)


def generate_booking_reference() -> str:
    """Human-friendly booking reference, e.g. CR-8F3A1C2B."""
    return f"CR-{uuid.uuid4().hex[:8].upper()}"


class User(models.Model):
    """A cinema customer. This demo uses a lightweight profile (no passwords)."""

    full_name = models.CharField(max_length=120)
    email = models.EmailField(max_length=254, unique=True)
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name", "id"]

    def __str__(self) -> str:
        return f"{self.full_name} <{self.email}>"


class Genre(models.Model):
    """A TMDB genre (Action, Drama, Science Fiction, ...)."""

    tmdb_id = models.PositiveIntegerField(unique=True, null=True, blank=True)
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Movie(models.Model):
    """
    A catalogue film. Rows from the CineReserve seed and the TMDB 5000 import
    live in the same table:

    * Bookable shows (the 7 demo shows and the featured TMDB subset) have
      `is_active=True`, a `showtime`, a `screen` and 20 seats.
    * Catalogue-only TMDB titles (the rest of the 4,803) have
      `is_active=False`, no showtime and no seats. They are browsable through
      /api/catalogue/ but are hidden from /api/movies/ and cannot be booked.
    """

    class PosterTheme(models.TextChoices):
        NEON_HORIZON = "neon-horizon", "Neon Horizon"
        MONSOON_EXPRESS = "monsoon-express", "Monsoon Express"
        SILENT_ORBIT = "silent-orbit", "Silent Orbit"
        THE_LAST_FRAME = "the-last-frame", "The Last Frame"
        PAPER_MOONS = "paper-moons", "Paper Moons"
        AURORA_FALLING = "aurora-falling", "Aurora Falling"
        MIDNIGHT_ARCHIVE = "midnight-archive", "Midnight Archive"
        DEFAULT = "default", "Default"

    class Source(models.TextChoices):
        SEED = "seed", "CineReserve demo"
        TMDB = "tmdb", "TMDB 5000"

    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=160, unique=True)
    tagline = models.CharField(max_length=300, blank=True)
    description = models.TextField()
    genre = models.CharField(max_length=80)
    language = models.CharField(max_length=40)
    duration_minutes = models.PositiveSmallIntegerField()
    certificate = models.CharField(max_length=10, default="UA")
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=0)
    showtime = models.DateTimeField(db_index=True, null=True, blank=True)
    screen = models.CharField(max_length=80, blank=True, default="")
    poster = models.CharField(
        max_length=40, choices=PosterTheme.choices, default=PosterTheme.DEFAULT
    )
    is_active = models.BooleanField(default=True)

    # --- TMDB 5000 metadata (NULL / empty for the hand-written demo shows) ---
    # TMDB ids are kept separate from the local primary key: TMDB id 5 ("Four
    # Rooms") must not collide with the local movie id 5 referenced by bookings.
    tmdb_id = models.PositiveIntegerField(unique=True, null=True, blank=True)
    original_title = models.CharField(max_length=200, blank=True, default="")
    original_language = models.CharField(max_length=10, blank=True, default="")
    release_date = models.DateField(null=True, blank=True)
    vote_count = models.PositiveIntegerField(default=0)
    popularity = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    budget = models.PositiveBigIntegerField(default=0)
    revenue = models.PositiveBigIntegerField(default=0)
    homepage = models.CharField(max_length=255, blank=True, default="")
    tmdb_status = models.CharField(max_length=30, blank=True, default="")
    # Lists of display names parsed from the CSV's JSON columns.
    keywords = models.JSONField(default=list, blank=True)
    production_companies = models.JSONField(default=list, blank=True)
    production_countries = models.JSONField(default=list, blank=True)
    spoken_languages = models.JSONField(default=list, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.SEED, db_index=True)
    # Position (0-based) in the featured TMDB subset; NULL when not featured.
    featured_rank = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)

    genres = models.ManyToManyField(Genre, related_name="movies", blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["showtime", "id"]
        indexes = [
            models.Index(fields=["showtime", "is_active"], name="movie_show_active_idx"),
            models.Index(fields=["source", "is_active"], name="movie_source_active_idx"),
        ]
        constraints = [
            # TMDB rows without a runtime are stored as 0 ("N/A" in the UI).
            models.CheckConstraint(
                condition=Q(duration_minutes__gte=0), name="movie_duration_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=0, rating__lte=10), name="movie_rating_0_10"
            ),
        ]

    @property
    def is_bookable(self) -> bool:
        """True when this row is an active screening that can be booked."""
        return bool(self.is_active and self.showtime is not None)

    def __str__(self) -> str:
        if self.showtime is None:
            return self.title
        return f"{self.title} ({self.showtime:%d %b %Y, %H:%M})"


class MovieCast(models.Model):
    """One cast credit (actor + character) of a movie, from tmdb_5000_credits.csv."""

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="cast_members")
    tmdb_person_id = models.PositiveIntegerField(db_index=True)
    name = models.CharField(max_length=120, db_index=True)
    character = models.CharField(max_length=300, blank=True, default="")
    order = models.PositiveSmallIntegerField(default=0)
    gender = models.PositiveSmallIntegerField(default=0)
    cast_id = models.BigIntegerField(null=True, blank=True)
    credit_id = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["order", "id"]
        indexes = [
            models.Index(fields=["movie", "order"], name="cast_movie_order_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.movie.title} - {self.name} as {self.character or '?'}"


class MovieCrew(models.Model):
    """One crew credit (person + job + department) of a movie."""

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="crew_members")
    tmdb_person_id = models.PositiveIntegerField(db_index=True)
    name = models.CharField(max_length=120, db_index=True)
    job = models.CharField(max_length=100, db_index=True)
    department = models.CharField(max_length=60, blank=True, default="", db_index=True)
    gender = models.PositiveSmallIntegerField(default=0)
    credit_id = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["department", "job", "name", "id"]
        indexes = [
            models.Index(fields=["movie", "department"], name="crew_movie_dept_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.movie.title} - {self.name} ({self.job})"


class Seat(models.Model):
    """One physical seat of a movie's auditorium. Seat numbers are unique per movie."""

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="seats")
    seat_number = models.CharField(max_length=4)  # e.g. "A1"
    row = models.CharField(max_length=2)          # e.g. "A"
    number = models.PositiveSmallIntegerField()   # 1..10
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["row", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["movie", "seat_number"], name="uniq_seat_number_per_movie"
            ),
            models.UniqueConstraint(
                fields=["movie", "row", "number"], name="uniq_seat_position_per_movie"
            ),
            models.CheckConstraint(
                condition=Q(number__gte=1, number__lte=10), name="seat_number_1_to_10"
            ),
        ]
        indexes = [
            models.Index(fields=["movie", "row"], name="seat_movie_row_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.movie.title} - {self.seat_number}"


class Booking(models.Model):
    """A seat reservation made by a user for one movie screening."""

    class Status(models.TextChoices):
        CONFIRMED = BOOKING_STATUS_CONFIRMED, "Confirmed"
        CANCELLED = BOOKING_STATUS_CANCELLED, "Cancelled"

    booking_reference = models.CharField(
        max_length=16, unique=True, default=generate_booking_reference, editable=False
    )
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="bookings")
    movie = models.ForeignKey(Movie, on_delete=models.PROTECT, related_name="bookings")
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.CONFIRMED
    )
    seat_count = models.PositiveSmallIntegerField()
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default=CURRENCY)

    # Idempotency: a client-supplied key that identifies one submission attempt.
    # NULL is allowed (MySQL permits multiple NULLs in a UNIQUE index).
    idempotency_key = models.CharField(max_length=100, unique=True, null=True, blank=True)
    # SHA-256 of (user_id, movie_id, sorted seat_ids) so a key cannot be reused
    # for a different booking request.
    request_fingerprint = models.CharField(max_length=64, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(seat_count__gte=1, seat_count__lte=6),
                name="booking_seat_count_1_to_6",
            ),
            models.CheckConstraint(
                condition=Q(subtotal__gte=0, discount_amount__gte=0, total_amount__gte=0),
                name="booking_amounts_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["CONFIRMED", "CANCELLED"]),
                name="booking_status_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["movie", "status"], name="booking_movie_status_idx"),
            models.Index(fields=["user", "created_at"], name="booking_user_created_idx"),
            models.Index(fields=["status", "created_at"], name="booking_status_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.booking_reference} - {self.user.full_name} - {self.movie.title}"


class BookingSeat(models.Model):
    """
    A reserved seat line belonging to a booking.

    Cancelled bookings keep their BookingSeat rows so history remains accurate,
    but `active_seat` is set to NULL on cancellation. The UNIQUE constraint on
    (movie, active_seat) therefore allows many cancelled rows for the same seat
    while guaranteeing at most ONE active reservation per seat in the database.
    """

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="booking_seats")
    movie = models.ForeignKey(Movie, on_delete=models.PROTECT, related_name="booking_seats")
    seat = models.ForeignKey(Seat, on_delete=models.PROTECT, related_name="booking_seats")
    active_seat = models.ForeignKey(
        Seat, on_delete=models.PROTECT, null=True, blank=True, related_name="active_booking_seats"
    )
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["seat__row", "seat__number"]
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "seat"], name="uniq_seat_per_booking"
            ),
            # Partial-unique-index equivalent for MySQL: NULLs do not collide.
            models.UniqueConstraint(
                fields=["movie", "active_seat"], name="uniq_active_seat_per_movie"
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0), name="bookingseat_price_non_negative"
            ),
        ]

    def clean(self) -> None:
        errors = {}
        if self.seat_id and self.movie_id and self.seat.movie_id != self.movie_id:
            errors["seat"] = "The seat must belong to the same movie as this booking."
        if self.active_seat_id and self.seat_id and self.active_seat_id != self.seat_id:
            errors["active_seat"] = "active_seat must be either the reserved seat or empty."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        # When a BookingSeat is created for a confirmed booking (e.g. in admin),
        # mark it active automatically.
        if self.active_seat_id is None and self.seat_id and self.booking_id:
            if self.booking.status == Booking.Status.CONFIRMED:
                self.active_seat_id = self.seat_id
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        state = "active" if self.active_seat_id else "released"
        return f"{self.booking.booking_reference} - {self.seat.seat_number} ({state})"


@receiver(post_save, sender=Movie)
def create_seats_for_new_movie(sender, instance: Movie, created: bool, **kwargs) -> None:
    """
    Every newly created *bookable* movie automatically receives its 20 unique seats.

    Catalogue-only rows (is_active=False, no showtime) have no auditorium, and
    bulk-created imports create seats explicitly with Seat.objects.bulk_create
    (bulk_create does not emit post_save signals).
    """
    if not created or not instance.is_active or instance.showtime is None:
        return
    seats = [
        Seat(
            movie=instance,
            seat_number=f"{row}{number}",
            row=row,
            number=number,
        )
        for row in SEAT_ROWS
        for number in range(1, SEATS_PER_ROW + 1)
    ]
    Seat.objects.bulk_create(seats)
