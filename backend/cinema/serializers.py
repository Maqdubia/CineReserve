import re

from django.utils import timezone
from rest_framework import serializers

from .constants import (
    CURRENCY,
    DISCOUNT_RATE,
    DISCOUNT_THRESHOLD,
    MAX_SEATS_PER_BOOKING,
    MIN_SEATS_PER_BOOKING,
    SEAT_PRICE,
)
from . import tmdb
from .models import Booking, BookingSeat, Movie, User
from .services import money


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(max_length=120, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")

    class Meta:
        model = User
        fields = ["id", "full_name", "email", "phone", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_full_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError(
                "Full name must be at least 2 characters long.", code="invalid_full_name"
            )
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "A profile with this email already exists. Select it from the profile list instead.",
                code="email_already_exists",
            )
        return value

    def validate_phone(self, value):
        value = value.strip()
        if value and not re.fullmatch(r"[0-9+\-\s]{7,20}", value):
            raise serializers.ValidationError(
                "Enter a valid phone number (7 to 20 digits).", code="invalid_phone"
            )
        return value


class MovieSerializer(serializers.ModelSerializer):
    """Movie + live seat availability + pricing info. Availability is computed, not stored."""

    total_seats = serializers.SerializerMethodField()
    booked_seats = serializers.SerializerMethodField()
    available_seats = serializers.SerializerMethodField()
    is_booking_open = serializers.SerializerMethodField()
    price_per_seat = serializers.SerializerMethodField()

    class Meta:
        model = Movie
        fields = [
            "id",
            "title",
            "slug",
            "tagline",
            "description",
            "genre",
            "language",
            "duration_minutes",
            "certificate",
            "rating",
            "showtime",
            "screen",
            "poster",
            "is_active",
            "total_seats",
            "booked_seats",
            "available_seats",
            "is_booking_open",
            "price_per_seat",
        ]

    def _total(self, obj) -> int:
        annotated = getattr(obj, "total_seats", None)
        if isinstance(annotated, int):
            return annotated
        return obj.seats.count()

    def _booked(self, obj) -> int:
        annotated = getattr(obj, "booked_seats", None)
        if isinstance(annotated, int):
            return annotated
        return BookingSeat.objects.filter(
            movie=obj, active_seat__isnull=False, booking__status=Booking.Status.CONFIRMED
        ).count()

    def get_total_seats(self, obj) -> int:
        return self._total(obj)

    def get_booked_seats(self, obj) -> int:
        return self._booked(obj)

    def get_available_seats(self, obj) -> int:
        return max(self._total(obj) - self._booked(obj), 0)

    def get_is_booking_open(self, obj) -> bool:
        return bool(obj.is_active and obj.showtime is not None and obj.showtime > timezone.now())

    def get_price_per_seat(self, obj) -> str:
        return str(money(SEAT_PRICE))


class MovieBriefSerializer(serializers.ModelSerializer):
    """Compact movie representation embedded inside a booking."""

    is_booking_open = serializers.SerializerMethodField()

    class Meta:
        model = Movie
        fields = [
            "id",
            "title",
            "genre",
            "language",
            "duration_minutes",
            "certificate",
            "rating",
            "showtime",
            "screen",
            "poster",
            "is_booking_open",
        ]

    def get_is_booking_open(self, obj) -> bool:
        return bool(obj.is_active and obj.showtime is not None and obj.showtime > timezone.now())


class CatalogueMovieSerializer(serializers.ModelSerializer):
    """
    Catalogue card / list row for GET /api/catalogue/.

    Covers both TMDB titles (browse-only or featured) and the CineReserve demo
    shows. `total_seats` is 0 for browse-only titles; featured/demo shows expose
    live seat availability and the same INR 150 price as /api/movies/.
    """

    genres = serializers.SerializerMethodField()
    year = serializers.SerializerMethodField()
    popularity = serializers.FloatField(read_only=True)
    is_bookable = serializers.SerializerMethodField()
    is_featured = serializers.SerializerMethodField()
    is_booking_open = serializers.SerializerMethodField()
    total_seats = serializers.SerializerMethodField()
    booked_seats = serializers.SerializerMethodField()
    available_seats = serializers.SerializerMethodField()
    price_per_seat = serializers.SerializerMethodField()

    class Meta:
        model = Movie
        fields = [
            "id",
            "tmdb_id",
            "slug",
            "title",
            "original_title",
            "tagline",
            "description",
            "genre",
            "genres",
            "language",
            "original_language",
            "release_date",
            "year",
            "duration_minutes",
            "certificate",
            "rating",
            "vote_count",
            "popularity",
            "poster",
            "source",
            "is_bookable",
            "is_featured",
            "is_booking_open",
            "featured_rank",
            "showtime",
            "screen",
            "total_seats",
            "booked_seats",
            "available_seats",
            "price_per_seat",
        ]

    def get_genres(self, obj) -> list[str]:
        names = [genre.name for genre in obj.genres.all()]
        if names:
            return names
        return [obj.genre] if obj.genre else []

    def get_year(self, obj):
        return obj.release_date.year if obj.release_date else None

    def get_is_bookable(self, obj) -> bool:
        return bool(obj.is_active and obj.showtime is not None)

    def get_is_featured(self, obj) -> bool:
        return obj.featured_rank is not None

    def get_is_booking_open(self, obj) -> bool:
        return bool(obj.is_active and obj.showtime is not None and obj.showtime > timezone.now())

    def _total(self, obj) -> int:
        annotated = getattr(obj, "total_seats", None)
        if isinstance(annotated, int):
            return annotated
        return obj.seats.count()

    def _booked(self, obj) -> int:
        annotated = getattr(obj, "booked_seats", None)
        if isinstance(annotated, int):
            return annotated
        return BookingSeat.objects.filter(
            movie=obj, active_seat__isnull=False, booking__status=Booking.Status.CONFIRMED
        ).count()

    def get_total_seats(self, obj) -> int:
        return self._total(obj)

    def get_booked_seats(self, obj) -> int:
        return self._booked(obj)

    def get_available_seats(self, obj) -> int:
        return max(self._total(obj) - self._booked(obj), 0)

    def get_price_per_seat(self, obj):
        return str(money(SEAT_PRICE)) if self.get_is_bookable(obj) else None


class CatalogueMovieDetailSerializer(CatalogueMovieSerializer):
    """GET /api/catalogue/{id}/ - full TMDB facts plus a cast/crew summary."""

    credits = serializers.SerializerMethodField()

    class Meta(CatalogueMovieSerializer.Meta):
        fields = CatalogueMovieSerializer.Meta.fields + [
            "budget",
            "revenue",
            "homepage",
            "tmdb_status",
            "keywords",
            "production_companies",
            "production_countries",
            "spoken_languages",
            "credits",
        ]

    def get_credits(self, obj) -> dict:
        summary = self.context.get("credits_summary")
        if summary is None:
            summary = tmdb.credits_summary(obj)
        return summary


class BookingSeatSerializer(serializers.ModelSerializer):
    seat_id = serializers.IntegerField(source="seat.id", read_only=True)
    seat_number = serializers.CharField(source="seat.seat_number", read_only=True)
    row = serializers.CharField(source="seat.row", read_only=True)
    number = serializers.IntegerField(source="seat.number", read_only=True)

    class Meta:
        model = BookingSeat
        fields = ["seat_id", "seat_number", "row", "number", "unit_price"]


class BookingSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    movie = MovieBriefSerializer(read_only=True)
    seats = BookingSeatSerializer(source="booking_seats", many=True, read_only=True)
    seat_numbers = serializers.SerializerMethodField()
    discount_percent = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "booking_reference",
            "status",
            "user",
            "movie",
            "seats",
            "seat_numbers",
            "seat_count",
            "subtotal",
            "discount_percent",
            "discount_amount",
            "total_amount",
            "currency",
            "created_at",
            "cancelled_at",
        ]

    def get_seat_numbers(self, obj) -> list[str]:
        return [line.seat.seat_number for line in obj.booking_seats.all()]

    def get_discount_percent(self, obj) -> int:
        return int(DISCOUNT_RATE * 100) if obj.seat_count >= DISCOUNT_THRESHOLD else 0


class BookingCreateSerializer(serializers.Serializer):
    """Input validation for POST /api/bookings/.

    Note: prices and availability are NOT accepted from the client. Even if a
    request sends total_amount or status, those fields are ignored.
    """

    user_id = serializers.IntegerField(min_value=1)
    movie_id = serializers.IntegerField(min_value=1)
    seat_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=True, max_length=100
    )
    idempotency_key = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )

    def validate_seat_ids(self, value):
        if len(value) < MIN_SEATS_PER_BOOKING:
            raise serializers.ValidationError(
                "Select at least one seat to book.", code="too_few_seats"
            )
        if len(value) > MAX_SEATS_PER_BOOKING:
            raise serializers.ValidationError(
                f"You can book a maximum of {MAX_SEATS_PER_BOOKING} seats per booking.",
                code="too_many_seats",
            )
        if len(set(value)) != len(value):
            raise serializers.ValidationError(
                "The same seat cannot be selected more than once in a booking.",
                code="duplicate_seats",
            )
        return value
