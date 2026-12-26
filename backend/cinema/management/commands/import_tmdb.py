"""
Import the TMDB 5000 catalogue (movies + credits CSV) into CineReserve.

Usage:
    python manage.py import_tmdb --movies "D:\\movie rs\\tmdb_5000_movies.csv" ^
                                 --credits "D:\\movie rs\\tmdb_5000_credits.csv"

Options:
    --featured-count N       How many top-popularity movies become bookable shows
                             with a generated showtime and 20 seats (default 50).
    --refresh-showtimes      Re-schedule every featured show relative to now, even
                             if the current showtime is still in the future.

The CSV files are opened read-only and are never modified. The import is
idempotent: re-running updates metadata, credits and featured showtimes in place
without creating duplicate movies, seats or bookings. Demo shows and existing
bookings are left untouched.
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from cinema import tmdb
from cinema.models import Movie, MovieCast, MovieCrew, Seat


class Command(BaseCommand):
    help = (
        "Import the TMDB 5000 movies + credits CSV files into the CineReserve catalogue "
        "(all titles browsable, top-N featured titles bookable)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--movies",
            required=True,
            help="Path to tmdb_5000_movies.csv (opened read-only).",
        )
        parser.add_argument(
            "--credits",
            required=True,
            help="Path to tmdb_5000_credits.csv (opened read-only).",
        )
        parser.add_argument(
            "--featured-count",
            type=int,
            default=tmdb.TMDB_FEATURED_LIMIT,
            help=(
                "Number of top-popularity movies that become bookable shows with "
                f"showtimes and 20 seats (default {tmdb.TMDB_FEATURED_LIMIT}; 0 = browse-only import)."
            ),
        )
        parser.add_argument(
            "--refresh-showtimes",
            action="store_true",
            help="Re-schedule all featured showtimes relative to now (also refreshes stale ones).",
        )

    def handle(self, *args, **options):
        featured_count = options["featured_count"]
        if featured_count < 0:
            raise CommandError("--featured-count must be 0 or greater.")
        movies_path = Path(options["movies"]).expanduser()
        credits_path = Path(options["credits"]).expanduser()

        self.stdout.write("Importing TMDB 5000 catalogue (CSV files are read-only)...")
        self.stdout.write(f"  movies : {movies_path}")
        self.stdout.write(f"  credits: {credits_path}")
        self.stdout.write(
            f"  featured (bookable) titles: {featured_count}, "
            f"refresh showtimes: {bool(options['refresh_showtimes'])}"
        )

        try:
            stats = tmdb.import_tmdb(
                movies_path=movies_path,
                credits_path=credits_path,
                featured_count=featured_count,
                refresh_showtimes=options["refresh_showtimes"],
            )
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS("TMDB import completed."))
        self.stdout.write(
            f"  Movies in CSV: {stats['movies_in_csv']:,}  |  credits rows in CSV: {stats['credits_in_csv']:,}"
        )
        self.stdout.write(
            f"  Movie rows created: {stats['movies_created']:,}, updated: {stats['movies_updated']:,}"
        )
        self.stdout.write(
            f"  Genres created: {stats['genres_created']}, genre links: {stats['genre_links']:,}"
        )
        self.stdout.write(
            f"  Cast rows stored: {stats['cast_rows']:,}, crew rows stored: {stats['crew_rows']:,}"
        )
        self.stdout.write(
            f"  Featured bookable shows: {stats['featured']} (showtimes assigned/refreshed: "
            f"{stats['showtimes_set']}, demoted: {stats['demoted']}, new seats: {stats['seats_created']})"
        )
        if stats["unmatched_credits"] or stats["movies_without_credits"]:
            self.stdout.write(
                self.style.WARNING(
                    f"  Credits matched by id == movie_id: {stats['unmatched_credits']} credit row(s) "
                    f"had no movie, {stats['movies_without_credits']} movie(s) had no credit row."
                )
            )
        else:
            self.stdout.write("  Credits matched by id == movie_id: 100% in both directions.")

        self.stdout.write(
            f"  Totals now: {Movie.objects.count():,} movies "
            f"({Movie.objects.filter(source=Movie.Source.TMDB).count():,} from TMDB), "
            f"{Movie.objects.filter(is_active=True, showtime__isnull=False).count():,} bookable shows, "
            f"{Seat.objects.count():,} seats, {MovieCast.objects.count():,} cast credits, "
            f"{MovieCrew.objects.count():,} crew credits."
        )
        if stats["featured_ids"]:
            self.stdout.write("  Featured TMDB ids (rank order): " + ", ".join(str(i) for i in stats["featured_ids"]))
        self.stdout.write(f"  Finished in {stats['duration_seconds']}s.")
