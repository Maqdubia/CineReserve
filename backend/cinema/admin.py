from django.contrib import admin
from django.db.models import Count

from .models import Booking, BookingSeat, Genre, Movie, MovieCast, MovieCrew, Seat, User


class SeatInline(admin.TabularInline):
    model = Seat
    extra = 0
    readonly_fields = ("seat_number", "row", "number", "created_at")
    can_delete = False


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name", "tmdb_id", "movie_count")
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(movie_count=Count("movies"))

    @admin.display(ordering="movie_count", description="Movies")
    def movie_count(self, obj):
        return obj.movie_count


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "source",
        "tmdb_id",
        "genre",
        "language",
        "release_date",
        "popularity",
        "rating",
        "showtime",
        "featured_rank",
        "is_active",
    )
    list_filter = ("source", "is_active", "genre", "language")
    search_fields = ("title", "original_title", "genre", "screen", "tmdb_id")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [SeatInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("genres")


@admin.register(MovieCast)
class MovieCastAdmin(admin.ModelAdmin):
    list_display = ("movie", "order", "name", "character")
    search_fields = ("name", "character", "movie__title")
    list_filter = ("movie__source",)
    raw_id_fields = ("movie",)


@admin.register(MovieCrew)
class MovieCrewAdmin(admin.ModelAdmin):
    list_display = ("movie", "department", "job", "name")
    search_fields = ("name", "job", "movie__title")
    list_filter = ("department", "movie__source")
    raw_id_fields = ("movie",)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "phone", "created_at")
    search_fields = ("full_name", "email", "phone")


class BookingSeatInline(admin.TabularInline):
    model = BookingSeat
    extra = 0
    readonly_fields = ("movie", "seat", "active_seat", "unit_price", "created_at")
    can_delete = False


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "booking_reference", "user", "movie", "status", "seat_count",
        "total_amount", "created_at",
    )
    list_filter = ("status", "movie")
    search_fields = ("booking_reference", "user__full_name", "user__email")
    readonly_fields = (
        "booking_reference", "subtotal", "discount_amount", "total_amount",
        "idempotency_key", "request_fingerprint", "created_at", "cancelled_at",
    )
    inlines = [BookingSeatInline]


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ("movie", "seat_number", "row", "number")
    list_filter = ("movie",)
    search_fields = ("seat_number", "movie__title")


@admin.register(BookingSeat)
class BookingSeatAdmin(admin.ModelAdmin):
    list_display = ("booking", "movie", "seat", "active_seat", "unit_price", "created_at")
    list_filter = ("movie", "booking__status")
