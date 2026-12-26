"""
Seeds demo movies (each with its 20 seats) and demo user profiles.

Usage:
    python manage.py seed_data
    python manage.py seed_data --refresh-showtimes   # move seeded showtimes relative to "now"

The command is idempotent: running it again does not duplicate movies, seats or users,
and it never deletes bookings.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from cinema import tmdb
from cinema.constants import TOTAL_SEATS_PER_MOVIE
from cinema.models import Movie, Seat, User

IST = ZoneInfo("Asia/Kolkata")


def at_ist(day_offset: int, hour: int, minute: int) -> datetime:
    """A timezone-aware showtime on (today + day_offset) at hour:minute IST."""
    day = timezone.localtime(timezone.now(), IST).date() + timedelta(days=day_offset)
    return datetime.combine(day, time(hour, minute), tzinfo=IST)


SHOW_DEFINITIONS = [
    {
        "slug": "neon-horizon",
        "title": "Neon Horizon",
        "tagline": "The future has a pulse.",
        "genre": "Sci-Fi",
        "language": "English",
        "duration_minutes": 142,
        "certificate": "UA 16+",
        "rating": "8.8",
        "screen": "Screen 1 · Dolby Atmos",
        "poster": "neon-horizon",
        "description": (
            "In 2091, a signal runner discovers that the glowing sky above New Meridian is not "
            "a natural aurora but a city-wide broadcast hiding a secret. Racing against a "
            "corporate curfew, she has one night to reach the horizon and switch it off."
        ),
        "when": ("offset", 1, 18, 30),
    },
    {
        "slug": "monsoon-express",
        "title": "Monsoon Express",
        "tagline": "Some journeys are written in rain.",
        "genre": "Thriller",
        "language": "Hindi",
        "duration_minutes": 128,
        "certificate": "UA 13+",
        "rating": "8.4",
        "screen": "Screen 2",
        "poster": "monsoon-express",
        "description": (
            "A late-night train to the coast is stopped by a landslide, and by morning one "
            "passenger has vanished. A retired railway detective has six hours and eleven "
            "suspects before the rain washes every clue away."
        ),
        "when": ("offset", 1, 21, 15),
    },
    {
        "slug": "silent-orbit",
        "title": "Silent Orbit",
        "tagline": "No sound. No way back.",
        "genre": "Adventure",
        "language": "English",
        "duration_minutes": 121,
        "certificate": "U",
        "rating": "8.1",
        "screen": "Screen 3 · IMAX",
        "poster": "silent-orbit",
        "description": (
            "When a maintenance crew wakes up on a drifting research station, the comms are "
            "dead and the oxygen clock is ticking. Their only way home is a manual docking "
            "manoeuvre nobody has attempted in forty years."
        ),
        "when": ("offset", 2, 19, 0),
    },
    {
        "slug": "the-last-frame",
        "title": "The Last Frame",
        "tagline": "Every picture hides a story.",
        "genre": "Mystery",
        "language": "English",
        "duration_minutes": 115,
        "certificate": "A",
        "rating": "8.6",
        "screen": "Screen 2",
        "poster": "the-last-frame",
        "description": (
            "A film restorer finds an unreleased reel from a director who disappeared in 1978. "
            "As she rebuilds the final frames, she realises the footage is documenting a crime "
            "that was never solved - and someone wants it destroyed."
        ),
        "when": ("offset", 2, 21, 45),
    },
    {
        "slug": "paper-moons",
        "title": "Paper Moons",
        "tagline": "Two letters. One city of lanterns.",
        "genre": "Romance",
        "language": "Hindi",
        "duration_minutes": 134,
        "certificate": "U",
        "rating": "8.9",
        "screen": "Screen 1 · Dolby Atmos",
        "poster": "paper-moons",
        "description": (
            "A paper-lantern maker in Jaipur and an archivist in Delhi exchange anonymous letters "
            "for a year without ever meeting. When the letters stop arriving, both set out to "
            "find the stranger they already know by heart."
        ),
        "when": ("offset", 3, 17, 45),
    },
    {
        "slug": "aurora-falling",
        "title": "Aurora Falling",
        "tagline": "The stars remember her name.",
        "genre": "Fantasy",
        "language": "English",
        "duration_minutes": 138,
        "certificate": "UA 13+",
        "rating": "8.2",
        "screen": "Screen 3 · IMAX",
        "poster": "aurora-falling",
        "description": (
            "Once every thousand winters, the northern lights fall to the earth as sleeping "
            "guardians. A young cartographer who can read the sky must wake them before the "
            "longest night swallows her village."
        ),
        "when": ("offset", 3, 20, 30),
    },
    {
        "slug": "midnight-archive",
        "title": "Midnight Archive",
        "tagline": "This show has already begun.",
        "genre": "Horror",
        "language": "English",
        "duration_minutes": 105,
        "certificate": "A",
        "rating": "7.6",
        "screen": "Screen 4",
        "poster": "midnight-archive",
        "description": (
            "A night librarian discovers that the archive's oldest ledger writes itself after "
            "midnight. Seeded with a showtime three hours in the past, this screening exists so "
            "you can verify that bookings for shows that have already started are rejected."
        ),
        "when": ("past", 0, 0, 0),
    },
]

DEMO_USERS = [
    {"full_name": "Aarav Sharma", "email": "aarav@example.com", "phone": "9876543210"},
    {"full_name": "Diya Patel", "email": "diya@example.com", "phone": "9820011223"},
    {"full_name": "Rohan Mehta", "email": "rohan@example.com", "phone": "9765432109"},
    {"full_name": "Meera Nair", "email": "meera@example.com", "phone": "9847012345"},
]


class Command(BaseCommand):
    help = "Seed CineReserve with demo movies, 20 seats per movie, and demo user profiles."

    def add_arguments(self, parser):
        parser.add_argument(
            "--refresh-showtimes",
            action="store_true",
            help=(
                "Update showtimes of already-seeded demo movies and featured TMDB shows "
                "relative to now (dev helper)."
            ),
        )

    @transaction.atomic
    def handle(self, *args, **options):
        refresh = options["refresh_showtimes"]
        now = timezone.now()
        created_movies = updated_movies = 0

        for definition in SHOW_DEFINITIONS:
            when = definition["when"]
            if when[0] == "past":
                showtime = now - timedelta(hours=3)
            else:
                showtime = at_ist(when[1], when[2], when[3])

            defaults = {
                "title": definition["title"],
                "tagline": definition["tagline"],
                "description": definition["description"],
                "genre": definition["genre"],
                "language": definition["language"],
                "duration_minutes": definition["duration_minutes"],
                "certificate": definition["certificate"],
                "rating": definition["rating"],
                "showtime": showtime,
                "screen": definition["screen"],
                "poster": definition["poster"],
                "is_active": True,
            }
            movie, created = Movie.objects.get_or_create(slug=definition["slug"], defaults=defaults)
            if created:
                created_movies += 1  # the post_save signal creates the 20 seats
            elif refresh:
                movie.showtime = showtime
                movie.is_active = True
                movie.save(update_fields=["showtime", "is_active", "updated_at"])
                updated_movies += 1

            # Self-heal: make sure every seeded movie really has its 20 seats.
            existing = set(movie.seats.values_list("seat_number", flat=True))
            missing = [
                Seat(movie=movie, seat_number=f"{row}{number}", row=row, number=number)
                for row in ("A", "B")
                for number in range(1, 11)
                if f"{row}{number}" not in existing
            ]
            if missing:
                Seat.objects.bulk_create(missing)

            seat_count = movie.seats.count()
            if seat_count != TOTAL_SEATS_PER_MOVIE:
                self.stderr.write(
                    self.style.ERROR(
                        f"Movie '{movie.title}' has {seat_count} seats instead of {TOTAL_SEATS_PER_MOVIE}."
                    )
                )

        created_users = 0
        for profile in DEMO_USERS:
            _, created = User.objects.get_or_create(email=profile["email"], defaults=profile)
            if created:
                created_users += 1

        # Also move imported TMDB featured shows relative to "now" so one
        # command keeps every bookable screening fresh.
        refreshed_featured = tmdb.refresh_featured_showtimes(now) if refresh else 0

        self.stdout.write(self.style.SUCCESS("Seed completed."))
        self.stdout.write(
            f"  Movies created: {created_movies}, showtimes refreshed: {updated_movies}, "
            f"featured TMDB showtimes refreshed: {refreshed_featured}, new users: {created_users}"
        )
        self.stdout.write(
            f"  Totals now: {Movie.objects.count()} movies, {Seat.objects.count()} seats, "
            f"{User.objects.count()} users"
        )
        for movie in Movie.objects.filter(is_active=True).order_by("showtime"):
            local = timezone.localtime(movie.showtime)
            state = "BOOKING OPEN" if movie.showtime > timezone.now() else "STARTED (past)"
            self.stdout.write(
                f"  [{movie.id}] {movie.title:<18} {local:%d %b %Y %I:%M %p} IST  "
                f"seats={movie.seats.count()}  {state}"
            )
