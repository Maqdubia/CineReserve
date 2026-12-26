"""REST API views for CineReserve.

Views stay thin: validate the request, call the service layer, serialise the
result. Business rules and locking live in cinema/services.py.
"""
import math

from django.db import IntegrityError
from django.db.models import Count, F, Q
from django.db.models.functions import Lower
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import services, tmdb
from .exceptions import (
    BookingError,
    error_payload,
    validation_error_from_serializer,
)
from .models import Movie, User
from .serializers import (
    BookingCreateSerializer,
    BookingSerializer,
    CatalogueMovieDetailSerializer,
    CatalogueMovieSerializer,
    MovieSerializer,
    UserSerializer,
)

# Ordering for each supported `sort` value on GET /api/catalogue/.
CATALOGUE_SORT_ORDERS = {
    "popularity": ("-popularity", "-vote_count", "title", "id"),
    "rating": ("-rating", "-vote_count", "title", "id"),
    "votes": ("-vote_count", "-rating", "title", "id"),
    "release_date": (F("release_date").desc(nulls_last=True), "-popularity", "id"),
    "title": (Lower("title"), "id"),
    "showtime": (F("showtime").asc(nulls_last=True), "id"),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def annotated_movies():
    """Active movies with live seat counts in a single query."""
    return (
        Movie.objects.filter(is_active=True)
        .annotate(
            total_seats=Count("seats", distinct=True),
            booked_seats=Count("seats__active_booking_seats", distinct=True),
        )
        .order_by("showtime", "id")
    )


def get_active_movie_or_404(movie_id: int) -> Movie:
    movie = annotated_movies().filter(pk=movie_id).first()
    if movie is None:
        raise BookingError(404, "MOVIE_NOT_FOUND", f"No active movie found with id {movie_id}.")
    return movie


# ---------------------------------------------------------------------------
# Movies & seats
# ---------------------------------------------------------------------------
@api_view(["GET"])
def movie_list(request):
    """GET /api/movies/ - all active movies with showtime, price and live availability."""
    movies = annotated_movies()
    return Response(MovieSerializer(movies, many=True).data)


@api_view(["GET"])
def movie_detail(request, movie_id):
    """GET /api/movies/{id}/ - single movie with live availability."""
    movie = get_active_movie_or_404(services.parse_positive_int(movie_id, "movie"))
    return Response(MovieSerializer(movie).data)


@api_view(["GET"])
def movie_seats(request, movie_id):
    """GET /api/movies/{id}/seats/ - the 20-seat map with live available/booked status."""
    movie = get_active_movie_or_404(services.parse_positive_int(movie_id, "movie"))
    seats, summary = services.get_seat_map(movie)
    return Response(
        {
            "movie": MovieSerializer(movie).data,
            "seats": seats,
            "summary": summary,
            "pricing": services.pricing_rules(),
        }
    )


# ---------------------------------------------------------------------------
# Catalogue (TMDB 5000 + demo shows): browse, search, filter, cast & crew
# ---------------------------------------------------------------------------
def annotated_catalogue():
    """Every movie (bookable or browse-only) with live seat counts and genres."""
    return Movie.objects.annotate(
        total_seats=Count("seats", distinct=True),
        booked_seats=Count("seats__active_booking_seats", distinct=True),
    ).prefetch_related("genres")


def _query_int(params, name: str, default: int, minimum: int, maximum=None) -> int:
    raw = params.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    text = str(raw).strip()
    if not text.isdigit() or int(text) < minimum:
        raise BookingError(
            400,
            "INVALID_QUERY",
            f"Query parameter '{name}' must be an integer of at least {minimum}.",
        )
    value = int(text)
    if maximum is not None and value > maximum:
        raise BookingError(
            400,
            "INVALID_QUERY",
            f"Query parameter '{name}' must be at most {maximum}.",
        )
    return value


def _catalogue_sort(raw) -> str:
    value = (raw or "").strip().lower()
    if not value:
        return tmdb.DEFAULT_CATALOGUE_SORT
    if value not in CATALOGUE_SORT_ORDERS:
        allowed = ", ".join(CATALOGUE_SORT_ORDERS)
        raise BookingError(
            400,
            "INVALID_QUERY",
            f"Unknown sort '{raw}'. Allowed values: {allowed}.",
        )
    return value


def build_catalogue_queryset(params):
    """Apply the supported catalogue filters (search, genre, language, bookable)."""
    qs = Movie.objects.all()

    search = (params.get("search") or "").strip()[:100]
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(original_title__icontains=search)
            | Q(tagline__icontains=search)
        )

    genre = (params.get("genre") or "").strip()[:60]
    if genre:
        # TMDB titles match through the Genre M2M; the demo shows fall back to
        # their plain `genre` string (e.g. "Sci-Fi"). A TMDB title usually
        # matches both (M2M + plain first genre), so de-duplicate the join.
        qs = qs.filter(Q(genres__name__iexact=genre) | Q(genre__iexact=genre)).distinct()

    language = (params.get("language") or "").strip()[:40]
    if language:
        code = tmdb.resolve_language_code(language)
        label = tmdb.language_label(code)
        qs = qs.filter(Q(original_language__iexact=code) | Q(language__iexact=label))

    bookable = (params.get("bookable") or "").strip().lower()
    if bookable:
        if bookable in ("1", "true", "yes"):
            qs = qs.filter(is_active=True, showtime__isnull=False)
        elif bookable in ("0", "false", "no"):
            qs = qs.filter(Q(is_active=False) | Q(showtime__isnull=True))
        else:
            raise BookingError(
                400, "INVALID_QUERY", "Query parameter 'bookable' must be true or false."
            )
    return qs


@api_view(["GET"])
def catalogue_list(request):
    """
    GET /api/catalogue/ - paginated catalogue of every movie.

    Query params: search, genre, language (code or name), bookable=true|false,
    sort=popularity|rating|votes|release_date|title, page, page_size (max 48).
    """
    params = request.query_params
    sort = _catalogue_sort(params.get("sort"))
    page = _query_int(params, "page", 1, minimum=1)
    page_size = _query_int(
        params,
        "page_size",
        tmdb.CATALOGUE_PAGE_SIZE,
        minimum=1,
        maximum=tmdb.CATALOGUE_MAX_PAGE_SIZE,
    )

    base = build_catalogue_queryset(params)
    total = base.count()
    total_pages = math.ceil(total / page_size) if total else 0
    offset = (page - 1) * page_size

    rows = []
    if total and offset < total:
        page_ids = list(
            base.order_by(*CATALOGUE_SORT_ORDERS[sort]).values_list("id", flat=True)[
                offset : offset + page_size
            ]
        )
        by_id = {movie.id: movie for movie in annotated_catalogue().filter(pk__in=page_ids)}
        rows = [by_id[pk] for pk in page_ids if pk in by_id]

    return Response(
        {
            "count": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1 and total > 0,
            "sort": sort,
            "results": CatalogueMovieSerializer(rows, many=True).data,
        }
    )


@api_view(["GET"])
def catalogue_filters(request):
    """GET /api/catalogue/filters/ - genres, languages, sort options and totals."""
    return Response(tmdb.catalogue_filters())


def get_catalogue_movie_or_404(movie_id) -> Movie:
    pk = services.parse_positive_int(movie_id, "movie")
    movie = annotated_catalogue().filter(pk=pk).first()
    if movie is None:
        raise BookingError(404, "MOVIE_NOT_FOUND", f"No movie found with id {pk}.")
    return movie


@api_view(["GET"])
def catalogue_detail(request, movie_id):
    """GET /api/catalogue/{id}/ - full TMDB facts + cast/crew summary for any movie."""
    movie = get_catalogue_movie_or_404(movie_id)
    serializer = CatalogueMovieDetailSerializer(
        movie, context={"credits_summary": tmdb.credits_summary(movie)}
    )
    return Response(serializer.data)


@api_view(["GET"])
def catalogue_credits(request, movie_id):
    """GET /api/catalogue/{id}/credits/ - complete cast and crew grouped by department."""
    movie = get_catalogue_movie_or_404(movie_id)
    return Response(tmdb.credits_payload(movie))


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
@api_view(["GET", "POST"])
def user_list_create(request):
    """GET /api/users/ (profiles) and POST /api/users/ (create a profile)."""
    if request.method == "GET":
        return Response(UserSerializer(User.objects.all(), many=True).data)

    serializer = UserSerializer(data=request.data)
    if not serializer.is_valid():
        raise validation_error_from_serializer(serializer)
    try:
        user = serializer.save()
    except IntegrityError:
        # Two requests tried to register the same email at the same moment.
        raise BookingError(
            409,
            "EMAIL_ALREADY_EXISTS",
            "A profile with this email already exists. Select it from the profile list instead.",
        )
    return Response(
        UserSerializer(user).data,
        status=status.HTTP_201_CREATED,
        headers={"Location": f"/api/users/{user.id}/"},
    )


@api_view(["GET"])
def user_detail(request, user_id):
    """GET /api/users/{id}/ - one profile."""
    pk = services.parse_positive_int(user_id, "user")
    user = User.objects.filter(pk=pk).first()
    if user is None:
        raise BookingError(404, "USER_NOT_FOUND", f"No user found with id {pk}.")
    return Response(UserSerializer(user).data)


@api_view(["GET"])
def user_bookings(request, user_id):
    """GET /api/users/{id}/bookings/ - complete booking history for a user."""
    pk = services.parse_positive_int(user_id, "user")
    bookings = services.get_user_bookings(pk)
    return Response(BookingSerializer(bookings, many=True).data)


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
@api_view(["POST"])
def booking_create(request):
    """
    POST /api/bookings/
    Body: {"user_id": 1, "movie_id": 2, "seat_ids": [21, 22]}
    Optional header: Idempotency-Key: <unique key per submission attempt>
    """
    serializer = BookingCreateSerializer(data=request.data)
    if not serializer.is_valid():
        raise validation_error_from_serializer(serializer)
    data = serializer.validated_data

    # The header wins; the body field is a convenient fallback for tools
    # (e.g. Postman) that cannot easily send custom headers.
    key = request.headers.get("Idempotency-Key")
    if key is None or not str(key).strip():
        key = data.get("idempotency_key")

    booking, created = services.create_booking(
        user_id=data["user_id"],
        movie_id=data["movie_id"],
        seat_ids=data["seat_ids"],
        idempotency_key=key,
    )
    payload = BookingSerializer(booking).data
    if created:
        return Response(
            payload,
            status=status.HTTP_201_CREATED,
            headers={"Location": f"/api/bookings/{booking.id}/"},
        )
    # Replay of an identical request: same booking, 200 OK instead of a duplicate.
    response = Response(payload, status=status.HTTP_200_OK)
    response["X-Idempotent-Replay"] = "true"
    return response


@api_view(["GET"])
def booking_detail(request, booking_id):
    """GET /api/bookings/{booking_id}/ - one booking with seats, amounts and status."""
    pk = services.parse_positive_int(booking_id, "booking")
    booking = services.get_booking(pk)
    return Response(BookingSerializer(booking).data)


@api_view(["POST"])
def booking_cancel(request, booking_id):
    """POST /api/bookings/{booking_id}/cancel/ - cancel once and release the seats."""
    pk = services.parse_positive_int(booking_id, "booking")
    booking = services.cancel_booking(pk)
    return Response(BookingSerializer(booking).data)


# ---------------------------------------------------------------------------
# Unknown API endpoints -> JSON 404 instead of an HTML page
# ---------------------------------------------------------------------------
@api_view(["GET", "POST", "PUT", "PATCH", "DELETE"])
def api_not_found(request):
    return Response(
        error_payload(
            "NOT_FOUND",
            f"The API endpoint '{request.path}' does not exist. Check the URL and use a trailing slash.",
        ),
        status=status.HTTP_404_NOT_FOUND,
    )
