"""
TMDB 5000 catalogue test suite (importer + catalogue API + booking isolation).

Run with:  python manage.py test cinema.test_tmdb -v 1
Every test builds tiny temporary CSV fixtures (the real CSV files are never
touched) and imports them against the test database.
"""
import csv
import hashlib
import io
import json
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from django.core.management import CommandError, call_command
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APITestCase

from . import tmdb
from .models import Booking, Genre, Movie, MovieCast, MovieCrew, Seat
from .tests import create_movie, create_user


# ---------------------------------------------------------------------------
# Fixture builders (rows mirror the columns of the real Kaggle CSVs)
# ---------------------------------------------------------------------------
def movie_row(**overrides):
    row = {
        "id": 101,
        "title": "Alpha Action",
        "overview": "A fearless hero saves the city.",
        "tagline": "Courage has a name.",
        "genres": json.dumps([{"id": 28, "name": "Action"}, {"id": 12, "name": "Adventure"}]),
        "keywords": json.dumps([{"id": 1, "name": "hero"}, {"id": 2, "name": "city"}]),
        "production_companies": json.dumps([{"name": "Alpha Pictures"}]),
        "production_countries": json.dumps([{"name": "United States of America"}]),
        "spoken_languages": json.dumps([{"name": "English"}]),
        "original_language": "en",
        "original_title": "Alpha",
        "release_date": "2010-01-01",
        "runtime": "120.0",
        "vote_average": "8.7",
        "vote_count": "1000",
        "popularity": "900.5",
        "budget": "150000000",
        "revenue": "800000000",
        "homepage": "https://alpha.example.com",
        "status": "Released",
    }
    row.update(overrides)
    return row


def sample_movie_rows():
    return [
        movie_row(),
        movie_row(
            id=102,
            title="Beta Drama",
            original_title="Beta Drama",
            overview="A quiet family reunion turns tense.",
            tagline="",
            genres=json.dumps([{"id": 18, "name": "Drama"}]),
            keywords="[]",
            production_companies="[]",
            production_countries="[]",
            spoken_languages="[]",
            release_date="2011-05-05",
            runtime="105.0",
            vote_average="7.2",
            vote_count="500",
            popularity="800.0",
            budget="0",
            revenue="0",
            homepage="",
        ),
        movie_row(
            id=103,
            title="Gamma Comedy",
            original_title="Gamma Comedy",
            overview="A zany wedding caper unfolds.",
            tagline="",
            genres=json.dumps([{"id": 35, "name": "Comedy"}, {"id": 18, "name": "Drama"}]),
            keywords="[]",
            production_companies="[]",
            production_countries="[]",
            spoken_languages="[]",
            release_date="2012-03-03",
            runtime="95.0",
            vote_average="6.5",
            vote_count="300",
            popularity="700.0",
            budget="0",
            revenue="0",
            homepage="",
        ),
        movie_row(
            id=104,
            title="Delta Unreleased",
            original_title="Delta Unreleased",
            overview="An unreleased epic.",
            tagline="",
            genres=json.dumps([{"id": 878, "name": "Science Fiction"}]),
            keywords="[]",
            production_companies="[]",
            production_countries="[]",
            spoken_languages="[]",
            release_date="2013-01-01",
            runtime="130.0",
            vote_average="9.9",
            vote_count="2000",
            popularity="999.0",
            status="Post Production",
            budget="0",
            revenue="0",
            homepage="",
        ),
        movie_row(
            id=105,
            title="Epsilon Zero",
            original_title="Epsilon Zero",
            overview="A short with no runtime listed.",
            tagline="",
            genres=json.dumps([{"id": 28, "name": "Action"}]),
            keywords="[]",
            production_companies="[]",
            production_countries="[]",
            spoken_languages="[]",
            release_date="2014-01-01",
            runtime="0.0",
            vote_average="8.0",
            vote_count="400",
            popularity="950.0",
            budget="0",
            revenue="0",
            homepage="",
        ),
        movie_row(
            id=106,
            title="Zeta Hindi",
            original_title="Zeta Hindi Original",
            overview="A Mumbai musical drama.",
            tagline="",
            genres=json.dumps([{"id": 18, "name": "Drama"}]),
            keywords="[]",
            production_companies="[]",
            production_countries=json.dumps([{"name": "India"}]),
            spoken_languages=json.dumps([{"name": "हिन्दी"}]),
            original_language="hi",
            release_date="2015-07-07",
            runtime="140.0",
            vote_average="8.9",
            vote_count="800",
            popularity="100.0",
            budget="0",
            revenue="0",
            homepage="",
        ),
        movie_row(
            id=107,
            title="Eta Outline",
            original_title="Eta Outline",
            overview="An outline with no votes yet.",
            tagline="",
            genres="[]",
            keywords="[]",
            production_companies="[]",
            production_countries="[]",
            spoken_languages="[]",
            original_language="fr",
            release_date="2009-12-12",
            runtime="90.0",
            vote_average="5.0",
            vote_count="0",
            popularity="10.0",
            budget="0",
            revenue="0",
            homepage="",
        ),
    ]


def cast_member(person_id, name, character, order, credit_id, gender=0):
    return {
        "cast_id": person_id,
        "character": character,
        "credit_id": credit_id,
        "gender": gender,
        "id": person_id,
        "name": name,
        "order": order,
    }


def crew_member(person_id, name, job, department, credit_id, gender=0):
    return {
        "credit_id": credit_id,
        "department": department,
        "gender": gender,
        "id": person_id,
        "job": job,
        "name": name,
    }


def sample_credit_rows():
    return [
        {
            "movie_id": 101,
            "title": "Alpha Action",
            "cast": json.dumps(
                [
                    cast_member(11, "Ava Storm", "Hero", 0, "cast-a1", 1),
                    cast_member(12, "Ben Rivers", "Sidekick", 1, "cast-a2", 2),
                    cast_member(13, "Cara Vale", "Villain", 2, "cast-a3", 1),
                ]
            ),
            "crew": json.dumps(
                [
                    crew_member(21, "Dana Reed", "Director", "Directing", "crew-a-dir"),
                    crew_member(22, "Eli Ford", "Screenplay", "Writing", "crew-a-wr"),
                    crew_member(23, "Fay Cole", "Writer", "Writing", "crew-a-wr2", 1),
                    crew_member(24, "Gus Hale", "Producer", "Production", "crew-a-prod"),
                ]
            ),
        },
        {
            "movie_id": 102,
            "title": "Beta Drama",
            "cast": json.dumps([cast_member(31, "Iris Moon", "Lead", 0, "cast-b1", 1)]),
            "crew": json.dumps(
                [
                    crew_member(32, "Hana Kim", "Director", "Directing", "crew-b-dir", 1),
                    crew_member(32, "Hana Kim", "Writer", "Writing", "crew-b-wr", 1),
                    crew_member(33, "Jon Park", "Editor", "Editing", "crew-b-edit"),
                ]
            ),
        },
        {
            "movie_id": 103,
            "title": "Gamma Comedy",
            "cast": "[]",
            "crew": json.dumps(
                [
                    crew_member(41, "Kai West", "Director", "Directing", "crew-c-dir"),
                    crew_member(42, "Lea Moss", "Producer", "Production", "crew-c-prod", 1),
                ]
            ),
        },
        {"movie_id": 104, "title": "Delta Unreleased", "cast": "[]", "crew": "[]"},
        {"movie_id": 105, "title": "Epsilon Zero", "cast": "[]", "crew": "[]"},
        {
            "movie_id": 106,
            "title": "Zeta Hindi",
            "cast": json.dumps([cast_member(51, "Meera Rao", "Heroine", 0, "cast-f1", 1)]),
            "crew": json.dumps([crew_member(52, "Nikhil Shah", "Director", "Directing", "crew-f-dir")]),
        },
        # 107 has no credit row at all; this orphan row has no movie.
        {
            "movie_id": 999,
            "title": "Orphan Credits",
            "cast": "[]",
            "crew": json.dumps([crew_member(99, "Orphan Person", "Producer", "Production", "crew-x1")]),
        },
    ]


def write_csv(path, columns, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns))
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


class TmdbFixtureMixin:
    """Temporary movie/credits CSV files for each test class."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(cls._tmp.name)
        cls.movies_csv = tmp_path / "tmdb_5000_movies.csv"
        cls.credits_csv = tmp_path / "tmdb_5000_credits.csv"
        write_csv(cls.movies_csv, tmdb.MOVIE_COLUMNS, sample_movie_rows())
        write_csv(cls.credits_csv, tmdb.CREDIT_COLUMNS, sample_credit_rows())

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()
        super().tearDownClass()

    def import_fixture(self, featured_count=2, **kwargs):
        return tmdb.import_tmdb(
            movies_path=self.movies_csv,
            credits_path=self.credits_csv,
            featured_count=featured_count,
            **kwargs,
        )


def error_code(response):
    return response.data["error"]["code"]


# ---------------------------------------------------------------------------
# Importer
# ---------------------------------------------------------------------------
class TmdbImportTests(TmdbFixtureMixin, APITestCase):
    def test_import_creates_all_movies_and_features_top_popularity_subset(self):
        now = timezone.now()
        stats = self.import_fixture(featured_count=2, now=now)

        self.assertEqual(stats["movies_in_csv"], 7)
        self.assertEqual(stats["credits_in_csv"], 7)
        self.assertEqual(stats["movies_created"], 7)
        self.assertEqual(stats["movies_updated"], 0)
        self.assertEqual(stats["featured_ids"], [101, 102])
        self.assertEqual(stats["featured"], 2)
        self.assertEqual(stats["unmatched_credits"], 1)
        self.assertEqual(stats["movies_without_credits"], 1)
        self.assertEqual(stats["seats_created"], 40)
        self.assertEqual(Movie.objects.filter(source=Movie.Source.TMDB).count(), 7)

        # --- featured movie: bookable show with 20 seats and a scheduled showtime
        alpha = Movie.objects.get(tmdb_id=101)
        self.assertTrue(alpha.is_active)
        self.assertTrue(alpha.is_bookable)
        self.assertEqual(alpha.featured_rank, 0)
        self.assertEqual(alpha.showtime, tmdb.featured_showtime(0, now))
        self.assertEqual(alpha.screen, tmdb.featured_screen(0))
        self.assertEqual(alpha.slug, "alpha-action-tmdb-101")
        self.assertEqual(alpha.certificate, "NR")
        self.assertEqual(alpha.genre, "Action")
        self.assertEqual(alpha.language, "English")
        self.assertEqual(alpha.original_language, "en")
        self.assertEqual(alpha.original_title, "Alpha")
        self.assertEqual(alpha.duration_minutes, 120)
        self.assertEqual(str(alpha.rating), "8.7")
        self.assertEqual(alpha.vote_count, 1000)
        self.assertEqual(str(alpha.popularity), "900.500")
        self.assertEqual(alpha.budget, 150000000)
        self.assertEqual(alpha.revenue, 800000000)
        self.assertEqual(alpha.homepage, "https://alpha.example.com")
        self.assertEqual(alpha.tmdb_status, "Released")
        self.assertEqual(alpha.poster, "neon-horizon")
        self.assertEqual(alpha.release_date.isoformat(), "2010-01-01")
        self.assertEqual(alpha.tagline, "Courage has a name.")
        self.assertEqual(alpha.keywords, ["hero", "city"])
        self.assertEqual(alpha.production_companies, ["Alpha Pictures"])
        self.assertEqual(alpha.production_countries, ["United States of America"])
        self.assertEqual(alpha.spoken_languages, ["English"])
        self.assertEqual(
            sorted(alpha.genres.values_list("name", flat=True)), ["Action", "Adventure"]
        )
        self.assertEqual(
            sorted(alpha.seats.values_list("seat_number", flat=True)),
            sorted(f"{row}{n}" for row in ("A", "B") for n in range(1, 11)),
        )

        beta = Movie.objects.get(tmdb_id=102)
        self.assertEqual(beta.featured_rank, 1)
        self.assertTrue(beta.is_active)
        self.assertEqual(beta.showtime, tmdb.featured_showtime(1, now))
        self.assertEqual(beta.screen, tmdb.featured_screen(1))
        self.assertEqual(beta.poster, "default")  # Drama has no dedicated theme
        self.assertEqual(beta.seats.count(), 20)

        # --- browse-only: in the catalogue but not bookable, no showtime, no seats
        for tmdb_id in (103, 104, 105, 106, 107):
            movie = Movie.objects.get(tmdb_id=tmdb_id)
            self.assertFalse(movie.is_active, f"tmdb {tmdb_id} should be browse-only")
            self.assertIsNone(movie.showtime)
            self.assertIsNone(movie.featured_rank)
            self.assertEqual(movie.screen, "")
            self.assertEqual(movie.seats.count(), 0)
            self.assertFalse(movie.is_bookable)

        # Selection rules: unreleased (104) and zero-runtime (105) are skipped
        # even though their popularity is higher; zero votes (107) too.
        gamma = Movie.objects.get(tmdb_id=103)
        self.assertEqual(gamma.genre, "Comedy")
        self.assertEqual(gamma.slug, "gamma-comedy-tmdb-103")
        delta = Movie.objects.get(tmdb_id=104)
        self.assertEqual(delta.poster, "silent-orbit")
        self.assertEqual(delta.tmdb_status, "Post Production")
        epsilon = Movie.objects.get(tmdb_id=105)
        self.assertEqual(epsilon.duration_minutes, 0)
        zeta = Movie.objects.get(tmdb_id=106)
        self.assertEqual(zeta.language, "Hindi")
        self.assertEqual(zeta.original_language, "hi")
        eta = Movie.objects.get(tmdb_id=107)
        self.assertEqual(eta.language, "French")
        self.assertEqual(eta.genre, "Uncategorised")
        self.assertEqual(list(eta.genres.values_list("name", flat=True)), [])

        # No seats were created for browse-only rows by the post_save signal.
        self.assertEqual(Seat.objects.filter(movie__source=Movie.Source.TMDB).count(), 40)

    def test_import_stores_genres_and_full_cast_and_crew(self):
        stats = self.import_fixture(featured_count=2)

        self.assertEqual(
            sorted(Genre.objects.values_list("name", flat=True)),
            ["Action", "Adventure", "Comedy", "Drama", "Science Fiction"],
        )
        self.assertEqual(stats["genres_created"], 5)
        self.assertEqual(stats["genre_links"], 8)
        self.assertEqual(Genre.objects.get(name="Action").tmdb_id, 28)
        self.assertEqual(Genre.objects.get(name="Science Fiction").tmdb_id, 878)

        self.assertEqual(stats["cast_rows"], 5)
        self.assertEqual(stats["crew_rows"], 10)
        self.assertEqual(MovieCast.objects.count(), 5)
        self.assertEqual(MovieCrew.objects.count(), 10)
        self.assertEqual(
            MovieCast.objects.values("credit_id").distinct().count(), MovieCast.objects.count()
        )
        self.assertEqual(
            MovieCrew.objects.values("credit_id").distinct().count(), MovieCrew.objects.count()
        )

        alpha = Movie.objects.get(tmdb_id=101)
        self.assertEqual(
            list(alpha.cast_members.values_list("name", "character", "order")),
            [("Ava Storm", "Hero", 0), ("Ben Rivers", "Sidekick", 1), ("Cara Vale", "Villain", 2)],
        )
        self.assertEqual(
            list(alpha.crew_members.values_list("name", "job")),
            [
                ("Dana Reed", "Director"),
                ("Gus Hale", "Producer"),
                ("Eli Ford", "Screenplay"),
                ("Fay Cole", "Writer"),
            ],
        )
        director = alpha.crew_members.get(job="Director")
        self.assertEqual(director.department, "Directing")
        self.assertEqual(director.tmdb_person_id, 21)
        self.assertEqual(director.credit_id, "crew-a-dir")

        summary = tmdb.credits_summary(alpha)
        self.assertEqual(summary["directors"], ["Dana Reed"])
        self.assertEqual(summary["writers"], ["Eli Ford", "Fay Cole"])
        self.assertEqual(
            [member["name"] for member in summary["top_cast"]],
            ["Ava Storm", "Ben Rivers", "Cara Vale"],
        )
        self.assertEqual(summary["cast_count"], 3)
        self.assertEqual(summary["crew_count"], 4)

        # A movie whose credits row is missing simply has no credits.
        eta = Movie.objects.get(tmdb_id=107)
        self.assertEqual(eta.cast_members.count(), 0)
        self.assertEqual(eta.crew_members.count(), 0)

    def test_import_is_idempotent_and_preserves_existing_bookings(self):
        now = timezone.now()
        first = self.import_fixture(featured_count=2, now=now)
        alpha = Movie.objects.get(tmdb_id=101)
        alpha_pk = alpha.pk
        first_showtime = alpha.showtime
        user = create_user("Catalogue User", "catalogue@example.com")
        seat_ids = list(
            alpha.seats.filter(seat_number__in=["A1", "A2"]).values_list("id", flat=True)
        )
        response = self.client.post(
            "/api/bookings/",
            {"user_id": user.id, "movie_id": alpha.pk, "seat_ids": seat_ids},
            format="json",
            HTTP_IDEMPOTENCY_KEY="tmdb-import-idempotency",
        )
        self.assertEqual(response.status_code, 201)
        booking_id = response.data["id"]
        reference = response.data["booking_reference"]

        # Re-run without --refresh-showtimes: nothing is duplicated or moved.
        second = self.import_fixture(featured_count=2, now=now + timedelta(hours=1))
        self.assertEqual(second["movies_created"], 0)
        self.assertEqual(second["movies_updated"], 7)
        self.assertEqual(second["genres_created"], 0)
        self.assertEqual(second["genre_links"], first["genre_links"])
        self.assertEqual(second["cast_rows"], first["cast_rows"])
        self.assertEqual(second["crew_rows"], first["crew_rows"])
        self.assertEqual(second["seats_created"], 0)
        self.assertEqual(second["showtimes_set"], 0)
        self.assertEqual(second["demoted"], 0)
        self.assertEqual(second["unmatched_credits"], 1)
        self.assertEqual(Movie.objects.filter(source=Movie.Source.TMDB).count(), 7)
        self.assertEqual(Movie.objects.filter(tmdb_id=101).count(), 1)
        self.assertEqual(Seat.objects.filter(movie__source=Movie.Source.TMDB).count(), 40)
        self.assertEqual(MovieCast.objects.count(), 5)
        self.assertEqual(MovieCrew.objects.count(), 10)
        alpha.refresh_from_db()
        self.assertEqual(alpha.pk, alpha_pk)
        self.assertEqual(alpha.showtime, first_showtime)

        booking = Booking.objects.get(pk=booking_id)
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.booking_reference, reference)
        self.assertEqual(booking.seat_count, 2)
        self.assertTrue(alpha.seats.get(seat_number="A1").active_booking_seats.exists())

        # A later --refresh-showtimes run moves featured showtimes only.
        third = self.import_fixture(
            featured_count=2, refresh_showtimes=True, now=now + timedelta(days=1)
        )
        self.assertEqual(third["movies_created"], 0)
        self.assertEqual(third["seats_created"], 0)
        self.assertEqual(third["showtimes_set"], 2)
        self.assertEqual(third["showtimes_refreshed"], 2)
        alpha.refresh_from_db()
        self.assertEqual(alpha.showtime, tmdb.featured_showtime(0, now + timedelta(days=1)))
        self.assertNotEqual(alpha.showtime, first_showtime)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.booking_reference, reference)
        self.assertEqual(MovieCast.objects.count(), 5)

    def test_reimport_updates_metadata_in_place_and_rebuilds_credits(self):
        self.import_fixture(featured_count=2)
        alpha = Movie.objects.get(tmdb_id=101)
        alpha_pk = alpha.pk

        rows = sample_movie_rows()
        rows[0]["title"] = "Alpha Action Remastered"
        rows[0]["vote_average"] = "9.1"
        rows[0]["popularity"] = "1200.25"
        credit_rows = sample_credit_rows()
        credit_rows[0]["cast"] = json.dumps(
            [cast_member(11, "Ava Storm", "Hero", 0, "cast-a1", 1)]
        )
        credit_rows[0]["crew"] = json.dumps(
            [crew_member(21, "Dana Reed", "Director", "Directing", "crew-a-dir")]
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            movies_csv = tmp_path / "movies.csv"
            credits_csv = tmp_path / "credits.csv"
            write_csv(movies_csv, tmdb.MOVIE_COLUMNS, rows)
            write_csv(credits_csv, tmdb.CREDIT_COLUMNS, credit_rows)
            stats = tmdb.import_tmdb(
                movies_path=movies_csv, credits_path=credits_csv, featured_count=2
            )

        self.assertEqual(stats["movies_created"], 0)
        self.assertEqual(stats["movies_updated"], 7)
        self.assertEqual(stats["cast_rows"], 3)
        self.assertEqual(stats["crew_rows"], 7)
        alpha.refresh_from_db()
        self.assertEqual(alpha.pk, alpha_pk)
        self.assertEqual(alpha.title, "Alpha Action Remastered")
        self.assertEqual(str(alpha.rating), "9.1")
        self.assertEqual(str(alpha.popularity), "1200.250")
        self.assertEqual(alpha.slug, "alpha-action-tmdb-101")  # stable URL
        self.assertEqual(alpha.cast_members.count(), 1)
        self.assertEqual(alpha.crew_members.count(), 1)
        self.assertEqual(MovieCast.objects.count(), 3)
        self.assertEqual(MovieCrew.objects.count(), 7)
        self.assertEqual(
            MovieCast.objects.values("credit_id").distinct().count(), MovieCast.objects.count()
        )

    def test_featured_count_controls_active_shows_and_demotes_cleanly(self):
        none_stats = self.import_fixture(featured_count=0)
        self.assertEqual(none_stats["featured_ids"], [])
        self.assertEqual(none_stats["featured"], 0)
        self.assertEqual(none_stats["seats_created"], 0)
        self.assertFalse(Movie.objects.filter(source=Movie.Source.TMDB, is_active=True).exists())
        self.assertEqual(Seat.objects.filter(movie__source=Movie.Source.TMDB).count(), 0)

        two_stats = self.import_fixture(featured_count=2)
        self.assertEqual(two_stats["featured_ids"], [101, 102])
        self.assertEqual(two_stats["seats_created"], 40)
        self.assertEqual(Seat.objects.filter(movie__source=Movie.Source.TMDB).count(), 40)

        # Shrinking the featured subset deactivates the extra show and removes
        # its (unbooked) seats; the remaining show keeps its rank, showtime, seats.
        alpha_before = Movie.objects.get(tmdb_id=101)
        one_stats = self.import_fixture(featured_count=1)
        self.assertEqual(one_stats["featured_ids"], [101])
        self.assertEqual(one_stats["featured"], 1)
        self.assertEqual(one_stats["demoted"], 1)
        self.assertEqual(one_stats["seats_created"], 0)
        alpha_before.refresh_from_db()
        self.assertTrue(alpha_before.is_active)
        self.assertEqual(alpha_before.featured_rank, 0)
        self.assertEqual(alpha_before.seats.count(), 20)
        beta = Movie.objects.get(tmdb_id=102)
        self.assertFalse(beta.is_active)
        self.assertIsNone(beta.showtime)
        self.assertIsNone(beta.featured_rank)
        self.assertEqual(beta.screen, "")
        self.assertEqual(beta.seats.count(), 0)
        self.assertEqual(Seat.objects.filter(movie__source=Movie.Source.TMDB).count(), 20)

    def test_demoting_a_show_with_a_booking_keeps_history_intact(self):
        now = timezone.now()
        self.import_fixture(featured_count=2, now=now)
        beta = Movie.objects.get(tmdb_id=102)
        user = create_user("Beta Fan", "betafan@example.com")
        seat = beta.seats.get(seat_number="A1")
        response = self.client.post(
            "/api/bookings/",
            {"user_id": user.id, "movie_id": beta.pk, "seat_ids": [seat.id]},
            format="json",
            HTTP_IDEMPOTENCY_KEY="beta-demote-booking",
        )
        self.assertEqual(response.status_code, 201)
        booking_id = response.data["id"]

        stats = self.import_fixture(featured_count=1, now=now)
        self.assertEqual(stats["demoted"], 1)
        beta.refresh_from_db()
        self.assertFalse(beta.is_active)
        self.assertIsNone(beta.showtime)
        # The booked seat (and booking history) is never deleted.
        self.assertEqual(beta.seats.count(), 20)
        self.assertTrue(beta.seats.get(seat_number="A1").active_booking_seats.exists())
        booking = Booking.objects.get(pk=booking_id)
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.movie_id, beta.pk)

    def test_choose_featured_filters_ineligible_rows_and_breaks_ties_deterministically(self):
        def row(**overrides):
            base = movie_row()
            base.update(overrides)
            return base

        rows = [
            row(id=5, popularity="100.0", vote_count="10"),
            row(id=3, popularity="100.0", vote_count="10"),
            row(id=4, popularity="100.0", vote_count="50"),
            row(id=2, popularity="120.0", vote_count="1"),
            row(id=6, popularity="500.0", vote_count="99", status="Rumored"),
            row(id=7, popularity="500.0", vote_count="99", runtime="0"),
            row(id=8, popularity="500.0", vote_count="0"),
            row(id=9, popularity="500.0", vote_count="99", release_date=""),
            row(id=10, popularity="500.0", vote_count="99", overview=""),
            row(id=11, popularity="500.0", vote_count="99", genres="[]"),
        ]
        # Only rows 2, 4, 5, 3 are eligible: 2 (pop 120), then 4 (votes 50),
        # then 3 before 5 (same popularity and votes -> lower TMDB id first).
        self.assertEqual(tmdb.choose_featured(rows, 10), [2, 4, 3, 5])
        self.assertEqual(tmdb.choose_featured(rows, 2), [2, 4])
        self.assertEqual(tmdb.choose_featured(rows, 0), [])
        self.assertEqual(tmdb.choose_featured([], 5), [])

    def test_refresh_featured_showtimes_moves_only_featured_tmdb_shows(self):
        now = timezone.now()
        self.import_fixture(featured_count=2, now=now)
        alpha = Movie.objects.get(tmdb_id=101)
        gamma = Movie.objects.get(tmdb_id=103)
        alpha_showtime = alpha.showtime

        later = now + timedelta(days=3)
        updated = tmdb.refresh_featured_showtimes(later)
        self.assertEqual(updated, 2)
        alpha.refresh_from_db()
        gamma.refresh_from_db()
        self.assertEqual(alpha.showtime, tmdb.featured_showtime(0, later))
        self.assertEqual(alpha.screen, tmdb.featured_screen(0))
        self.assertNotEqual(alpha.showtime, alpha_showtime)
        self.assertIsNone(gamma.showtime)
        # Calling it again for the same instant is a no-op.
        self.assertEqual(tmdb.refresh_featured_showtimes(later), 0)

    def test_import_never_modifies_the_csv_files(self):
        def fingerprint(path):
            data = path.read_bytes()
            return hashlib.sha256(data).hexdigest(), path.stat().st_mtime_ns

        before = [fingerprint(self.movies_csv), fingerprint(self.credits_csv)]
        time.sleep(0.01)
        self.import_fixture(featured_count=2)
        after = [fingerprint(self.movies_csv), fingerprint(self.credits_csv)]
        self.assertEqual(before, after)

    def test_corrupt_credit_json_rolls_back_the_whole_import(self):
        rows = sample_movie_rows()
        credit_rows = sample_credit_rows()
        credit_rows[0]["cast"] = "{not valid json"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            movies_csv = tmp_path / "movies.csv"
            credits_csv = tmp_path / "credits.csv"
            write_csv(movies_csv, tmdb.MOVIE_COLUMNS, rows)
            write_csv(credits_csv, tmdb.CREDIT_COLUMNS, credit_rows)
            with self.assertRaises(ValueError):
                tmdb.import_tmdb(
                    movies_path=movies_csv, credits_path=credits_csv, featured_count=2
                )
        # Atomic: nothing was written before the bad cast cell was reached.
        self.assertEqual(Movie.objects.filter(source=Movie.Source.TMDB).count(), 0)
        self.assertEqual(Genre.objects.count(), 0)
        self.assertEqual(MovieCast.objects.count(), 0)
        self.assertEqual(MovieCrew.objects.count(), 0)
        self.assertEqual(Seat.objects.filter(movie__source=Movie.Source.TMDB).count(), 0)


# ---------------------------------------------------------------------------
# Management command
# ---------------------------------------------------------------------------
class TmdbCommandTests(TmdbFixtureMixin, APITestCase):
    def test_command_imports_and_reports_success(self):
        out = io.StringIO()
        call_command(
            "import_tmdb",
            movies=str(self.movies_csv),
            credits=str(self.credits_csv),
            featured_count=2,
            stdout=out,
        )
        output = out.getvalue()
        self.assertIn("TMDB import completed.", output)
        self.assertIn("Featured bookable shows: 2", output)
        self.assertEqual(Movie.objects.filter(source=Movie.Source.TMDB).count(), 7)
        self.assertEqual(Movie.objects.filter(is_active=True, featured_rank__isnull=False).count(), 2)

    def test_command_default_featured_count_is_50(self):
        rows = [
            movie_row(id=1000 + index, title=f"Movie {index}", popularity=str(100 - index))
            for index in range(55)
        ]
        credit_rows = [
            {"movie_id": 1000 + index, "title": f"Movie {index}", "cast": "[]", "crew": "[]"}
            for index in range(55)
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            movies_csv = tmp_path / "movies.csv"
            credits_csv = tmp_path / "credits.csv"
            write_csv(movies_csv, tmdb.MOVIE_COLUMNS, rows)
            write_csv(credits_csv, tmdb.CREDIT_COLUMNS, credit_rows)
            out = io.StringIO()
            call_command(
                "import_tmdb", movies=str(movies_csv), credits=str(credits_csv), stdout=out
            )
        self.assertIn("Featured bookable shows: 50", out.getvalue())
        self.assertEqual(Movie.objects.filter(is_active=True).count(), 50)
        self.assertEqual(Movie.objects.filter(is_active=True).order_by("featured_rank").first().tmdb_id, 1000)
        self.assertFalse(Movie.objects.get(tmdb_id=1050).is_active)

    def test_command_requires_both_csv_paths(self):
        with self.assertRaises(CommandError):
            call_command("import_tmdb", movies=str(self.movies_csv), stdout=io.StringIO())
        with self.assertRaises(CommandError):
            call_command("import_tmdb", credits=str(self.credits_csv), stdout=io.StringIO())

    def test_command_rejects_missing_files(self):
        missing = self.movies_csv.parent / "does_not_exist.csv"
        with self.assertRaisesMessage(CommandError, "was not found"):
            call_command(
                "import_tmdb",
                movies=str(missing),
                credits=str(self.credits_csv),
                stdout=io.StringIO(),
            )
        with self.assertRaisesMessage(CommandError, "was not found"):
            call_command(
                "import_tmdb",
                movies=str(self.movies_csv),
                credits=str(missing),
                stdout=io.StringIO(),
            )

    def test_command_rejects_missing_columns_and_bad_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Missing required column
            bad_movies = tmp_path / "bad_columns.csv"
            write_csv(bad_movies, ["id", "title", "genres"], [{"id": 1, "title": "X", "genres": "[]"}])
            with self.assertRaisesMessage(CommandError, "missing required column"):
                call_command(
                    "import_tmdb",
                    movies=str(bad_movies),
                    credits=str(self.credits_csv),
                    stdout=io.StringIO(),
                )

            # Non-integer movie id
            bad_id = tmp_path / "bad_id.csv"
            write_csv(
                bad_id,
                tmdb.MOVIE_COLUMNS,
                [movie_row(id="abc")],
            )
            with self.assertRaisesMessage(CommandError, "must be an integer"):
                call_command(
                    "import_tmdb",
                    movies=str(bad_id),
                    credits=str(self.credits_csv),
                    stdout=io.StringIO(),
                )

            # Duplicate movie id
            dup = tmp_path / "duplicate.csv"
            write_csv(dup, tmdb.MOVIE_COLUMNS, [movie_row(id=101), movie_row(id=101)])
            with self.assertRaisesMessage(CommandError, "Duplicate movie id 101"):
                call_command(
                    "import_tmdb",
                    movies=str(dup),
                    credits=str(self.credits_csv),
                    stdout=io.StringIO(),
                )

            # Corrupt cast JSON
            bad_cast = tmp_path / "bad_cast.csv"
            write_csv(
                bad_cast,
                tmdb.CREDIT_COLUMNS,
                [{"movie_id": 101, "title": "Alpha", "cast": "oops", "crew": "[]"}],
            )
            with self.assertRaisesMessage(CommandError, "Invalid JSON in the cast column"):
                call_command(
                    "import_tmdb",
                    movies=str(self.movies_csv),
                    credits=str(bad_cast),
                    stdout=io.StringIO(),
                )

        self.assertEqual(Movie.objects.count(), 0)

    def test_command_rejects_negative_featured_count(self):
        with self.assertRaisesMessage(CommandError, "--featured-count must be 0 or greater."):
            call_command(
                "import_tmdb",
                movies=str(self.movies_csv),
                credits=str(self.credits_csv),
                featured_count=-1,
                stdout=io.StringIO(),
            )


# ---------------------------------------------------------------------------
# Catalogue API + booking isolation
# ---------------------------------------------------------------------------
class TmdbCatalogueAPITests(TmdbFixtureMixin, APITestCase):
    def setUp(self):
        self.now = timezone.now()
        self.stats = self.import_fixture(featured_count=2, now=self.now)
        # One hand-written CineReserve demo show (as seed_data would create it).
        self.demo = create_movie("CineReserve Demo", genre="Sci-Fi", language="English")
        self.demo.rating = "8.0"
        self.demo.save(update_fields=["rating"])
        self.user = create_user("Catalogue User", "catalogue@example.com")
        self.movies = {movie.tmdb_id: movie for movie in Movie.objects.filter(tmdb_id__isnull=False)}

    # --- helpers ---------------------------------------------------------
    def ids(self, response):
        return [row["tmdb_id"] for row in response.data["results"]]

    def local_ids(self, response):
        return [row["id"] for row in response.data["results"]]

    def get_catalogue(self, **params):
        return self.client.get("/api/catalogue/", params)

    # --- list: shape, ordering, pagination -------------------------------
    def test_catalogue_lists_every_movie_by_popularity_with_pagination(self):
        response = self.get_catalogue()
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(data["count"], 8)
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["page_size"], 24)
        self.assertEqual(data["total_pages"], 1)
        self.assertEqual(data["sort"], "popularity")
        self.assertFalse(data["has_next"])
        self.assertFalse(data["has_previous"])
        # Popularity desc: 104(999), 105(950), 101(900.5), 102(800), 103(700),
        # 106(100), 107(10), then the demo show (popularity 0).
        self.assertEqual(self.ids(response), [104, 105, 101, 102, 103, 106, 107, None])
        self.assertEqual(self.local_ids(response)[-1], self.demo.id)

        browse_only = data["results"][0]
        self.assertEqual(browse_only["title"], "Delta Unreleased")
        self.assertEqual(browse_only["year"], 2013)
        self.assertEqual(browse_only["genres"], ["Science Fiction"])
        self.assertEqual(browse_only["source"], "tmdb")
        self.assertFalse(browse_only["is_bookable"])
        self.assertFalse(browse_only["is_featured"])
        self.assertFalse(browse_only["is_booking_open"])
        self.assertIsNone(browse_only["showtime"])
        self.assertEqual(browse_only["total_seats"], 0)
        self.assertEqual(browse_only["available_seats"], 0)
        self.assertIsNone(browse_only["price_per_seat"])
        self.assertEqual(browse_only["original_language"], "en")
        self.assertEqual(browse_only["release_date"], "2013-01-01")

        featured_row = next(row for row in data["results"] if row["tmdb_id"] == 101)
        self.assertTrue(featured_row["is_bookable"])
        self.assertTrue(featured_row["is_featured"])
        self.assertTrue(featured_row["is_booking_open"])
        self.assertEqual(featured_row["featured_rank"], 0)
        self.assertEqual(featured_row["total_seats"], 20)
        self.assertEqual(featured_row["available_seats"], 20)
        self.assertEqual(featured_row["price_per_seat"], "150.00")
        self.assertEqual(featured_row["genres"], ["Action", "Adventure"])
        self.assertEqual(featured_row["poster"], "neon-horizon")

        demo_row = data["results"][-1]
        self.assertEqual(demo_row["source"], "seed")
        self.assertTrue(demo_row["is_bookable"])
        self.assertEqual(demo_row["total_seats"], 20)
        self.assertEqual(demo_row["genres"], ["Sci-Fi"])
        self.assertIsNone(demo_row["tmdb_id"])

        # Pagination: 2 per page -> 4 pages.
        page_two = self.get_catalogue(page=2, page_size=2)
        self.assertEqual(page_two.status_code, 200)
        self.assertEqual(page_two.data["count"], 8)
        self.assertEqual(page_two.data["page"], 2)
        self.assertEqual(page_two.data["page_size"], 2)
        self.assertEqual(page_two.data["total_pages"], 4)
        self.assertTrue(page_two.data["has_next"])
        self.assertTrue(page_two.data["has_previous"])
        self.assertEqual(self.ids(page_two), [101, 102])

        last = self.get_catalogue(page=4, page_size=2)
        self.assertEqual(self.ids(last), [107, None])
        self.assertFalse(last.data["has_next"])

        # Beyond the last page: 200 with no results.
        beyond = self.get_catalogue(page=99)
        self.assertEqual(beyond.status_code, 200)
        self.assertEqual(beyond.data["count"], 8)
        self.assertEqual(beyond.data["results"], [])
        self.assertFalse(beyond.data["has_next"])
        self.assertTrue(beyond.data["has_previous"])

        # Largest allowed page size.
        self.assertEqual(self.get_catalogue(page_size=48).status_code, 200)

    def test_sort_options(self):
        self.assertEqual(
            self.ids(self.get_catalogue(sort="popularity")),
            [104, 105, 101, 102, 103, 106, 107, None],
        )
        # rating desc, then votes desc: 104(9.9), 106(8.9), 101(8.7), 105(8.0, 400 votes),
        # demo(8.0, 0 votes), 102(7.2), 103(6.5), 107(5.0).
        self.assertEqual(
            self.local_ids(self.get_catalogue(sort="rating")),
            [
                self.movies[104].id,
                self.movies[106].id,
                self.movies[101].id,
                self.movies[105].id,
                self.demo.id,
                self.movies[102].id,
                self.movies[103].id,
                self.movies[107].id,
            ],
        )
        # votes desc, then rating desc.
        self.assertEqual(
            self.ids(self.get_catalogue(sort="votes")),
            [104, 101, 106, 102, 105, 103, None, 107],
        )
        # release_date desc, nulls last (demo has no release date).
        self.assertEqual(
            self.local_ids(self.get_catalogue(sort="release_date")),
            [
                self.movies[106].id,
                self.movies[105].id,
                self.movies[104].id,
                self.movies[103].id,
                self.movies[102].id,
                self.movies[101].id,
                self.movies[107].id,
                self.demo.id,
            ],
        )
        # title A-Z (case-insensitive).
        self.assertEqual(
            [row["title"] for row in self.get_catalogue(sort="title").data["results"]],
            [
                "Alpha Action",
                "Beta Drama",
                "CineReserve Demo",
                "Delta Unreleased",
                "Epsilon Zero",
                "Eta Outline",
                "Gamma Comedy",
                "Zeta Hindi",
            ],
        )
        # showtime ascending, nulls last: demo (tomorrow) then rank 0, rank 1.
        showtime_order = self.get_catalogue(sort="showtime")
        self.assertEqual(
            self.local_ids(showtime_order)[:3],
            [self.demo.id, self.movies[101].id, self.movies[102].id],
        )
        self.assertEqual(self.ids(showtime_order)[3:], [103, 104, 105, 106, 107])
        self.assertTrue(all(row["showtime"] is None for row in showtime_order.data["results"][3:]))

    def test_search_matches_title_original_title_and_tagline(self):
        self.assertEqual(self.ids(self.get_catalogue(search="alpha")), [101])
        self.assertEqual(self.ids(self.get_catalogue(search="ALPHA")), [101])  # case-insensitive
        self.assertEqual(self.ids(self.get_catalogue(search="alpha action")), [101])
        self.assertEqual(self.ids(self.get_catalogue(search="Courage")), [101])  # tagline
        # Search covers title, original title and tagline (not the full synopsis).
        self.assertEqual(self.get_catalogue(search="reunion").data["count"], 0)
        self.assertEqual(self.ids(self.get_catalogue(search="Eta Outline")), [107])
        self.assertEqual(self.ids(self.get_catalogue(search="zeta hindi original")), [106])
        self.assertEqual(self.ids(self.get_catalogue(search="  gamma  ")), [103])  # trimmed

        empty = self.get_catalogue(search="no-such-movie-xyz")
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.data["count"], 0)
        self.assertEqual(empty.data["results"], [])
        self.assertEqual(empty.data["total_pages"], 0)
        self.assertFalse(empty.data["has_next"])

        # empty search behaves like no search at all
        self.assertEqual(self.get_catalogue(search="").data["count"], 8)

    def test_genre_filter_matches_tmdb_genres_and_demo_genre_strings(self):
        self.assertEqual(self.ids(self.get_catalogue(genre="Action")), [105, 101])
        self.assertEqual(self.ids(self.get_catalogue(genre="action")), [105, 101])
        self.assertEqual(self.ids(self.get_catalogue(genre="Drama")), [102, 103, 106])
        self.assertEqual(self.ids(self.get_catalogue(genre="Science Fiction")), [104])
        self.assertEqual(self.ids(self.get_catalogue(genre="Comedy")), [103])
        # "Sci-Fi" only exists as the demo movie's plain genre string.
        self.assertEqual(self.local_ids(self.get_catalogue(genre="Sci-Fi")), [self.demo.id])
        # Uncategorised titles have no Genre row and are reachable by their plain genre.
        self.assertEqual(self.ids(self.get_catalogue(genre="Uncategorised")), [107])
        missing = self.get_catalogue(genre="Documentary")
        self.assertEqual(missing.status_code, 200)
        self.assertEqual(missing.data["count"], 0)

    def test_language_filter_accepts_iso_codes_and_names(self):
        # hi / Hindi both find the TMDB Hindi title.
        self.assertEqual(self.ids(self.get_catalogue(language="hi")), [106])
        self.assertEqual(self.ids(self.get_catalogue(language="Hindi")), [106])
        self.assertEqual(self.ids(self.get_catalogue(language="HI")), [106])
        # English = 5 English TMDB titles + the demo movie ("English" label).
        expected_en = [
            self.movies[104].id,
            self.movies[105].id,
            self.movies[101].id,
            self.movies[102].id,
            self.movies[103].id,
            self.demo.id,
        ]
        response = self.get_catalogue(language="en", page_size=48)
        self.assertEqual(response.data["count"], 6)
        self.assertEqual(self.local_ids(response), expected_en)
        self.assertEqual(self.local_ids(self.get_catalogue(language="English", page_size=48)), expected_en)
        self.assertEqual(self.ids(self.get_catalogue(language="fr")), [107])
        self.assertEqual(self.ids(self.get_catalogue(language="French")), [107])
        self.assertEqual(self.get_catalogue(language="xx").data["count"], 0)

    def test_bookable_filter_and_combined_filters(self):
        bookable = self.get_catalogue(bookable="true", page_size=48)
        self.assertEqual(bookable.data["count"], 3)
        self.assertEqual(self.local_ids(bookable), [self.movies[101].id, self.movies[102].id, self.demo.id])
        self.assertTrue(all(row["is_bookable"] for row in bookable.data["results"]))
        self.assertTrue(all(row["total_seats"] == 20 for row in bookable.data["results"]))

        for truthy in ("1", "yes", "TRUE"):
            self.assertEqual(self.get_catalogue(bookable=truthy).data["count"], 3)

        browse = self.get_catalogue(bookable="false", page_size=48)
        self.assertEqual(browse.data["count"], 5)
        self.assertEqual(self.ids(browse), [104, 105, 103, 106, 107])
        self.assertTrue(all(not row["is_bookable"] for row in browse.data["results"]))
        self.assertTrue(all(row["total_seats"] == 0 for row in browse.data["results"]))
        for falsy in ("0", "no", "FALSE"):
            self.assertEqual(self.get_catalogue(bookable=falsy).data["count"], 5)

        combined = self.get_catalogue(genre="Drama", bookable="true", sort="rating")
        self.assertEqual(self.ids(combined), [102])
        combined = self.get_catalogue(language="en", bookable="true", sort="showtime")
        self.assertEqual(self.local_ids(combined), [self.demo.id, self.movies[101].id, self.movies[102].id])
        combined = self.get_catalogue(search="a", genre="Drama", sort="release_date")
        # Drama titles containing "a" in title/original_title/tagline: 102, 103, 106.
        self.assertEqual(self.ids(combined), [106, 103, 102])

    def test_invalid_query_parameters_return_400_invalid_query(self):
        cases = [
            {"sort": "unknown"},
            {"sort": "title; DROP TABLE"},
            {"page": "0"},
            {"page": "-1"},
            {"page": "abc"},
            {"page": "1.5"},
            {"page_size": "0"},
            {"page_size": "49"},
            {"page_size": "abc"},
            {"bookable": "maybe"},
        ]
        for params in cases:
            with self.subTest(params=params):
                response = self.get_catalogue(**params)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(error_code(response), "INVALID_QUERY")
                self.assertIn("error", response.data)

        # Also invalid when combined with other valid filters.
        response = self.get_catalogue(genre="Action", sort="bogus")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(error_code(response), "INVALID_QUERY")

    # --- filters endpoint --------------------------------------------------
    def test_filters_endpoint_lists_facets_and_totals(self):
        response = self.client.get("/api/catalogue/filters/")
        self.assertEqual(response.status_code, 200)
        data = response.data

        self.assertEqual(data["default_sort"], "popularity")
        self.assertEqual(data["page_size"], 24)
        self.assertEqual(
            [option["value"] for option in data["sorts"]],
            ["popularity", "rating", "votes", "release_date", "title", "showtime"],
        )
        self.assertEqual(data["sorts"][0]["label"], "Most popular")

        genres = {item["name"]: item["count"] for item in data["genres"]}
        self.assertEqual(
            genres,
            {"Action": 2, "Adventure": 1, "Comedy": 1, "Drama": 3, "Science Fiction": 1, "Sci-Fi": 1},
        )
        self.assertEqual([item["name"] for item in data["genres"]], sorted(genres, key=str.casefold))

        languages = {item["code"]: item for item in data["languages"]}
        self.assertEqual(languages["en"]["name"], "English")
        self.assertEqual(languages["en"]["count"], 6)
        self.assertEqual(languages["hi"]["name"], "Hindi")
        self.assertEqual(languages["hi"]["count"], 1)
        self.assertEqual(languages["fr"]["name"], "French")
        self.assertEqual(languages["fr"]["count"], 1)
        # Sorted by count desc, then name: English, French, Hindi.
        self.assertEqual([item["code"] for item in data["languages"]], ["en", "fr", "hi"])
        self.assertEqual(
            data["totals"],
            {"all": 8, "bookable": 3, "tmdb": 7, "seeded": 1},
        )

    # --- detail + credits --------------------------------------------------
    def test_catalogue_detail_for_browse_only_movie(self):
        gamma = self.movies[103]
        response = self.client.get(f"/api/catalogue/{gamma.id}/")
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(data["id"], gamma.id)
        self.assertEqual(data["tmdb_id"], 103)
        self.assertEqual(data["title"], "Gamma Comedy")
        self.assertEqual(data["source"], "tmdb")
        self.assertEqual(data["slug"], "gamma-comedy-tmdb-103")
        self.assertEqual(data["certificate"], "NR")
        self.assertEqual(data["genres"], ["Comedy", "Drama"])
        self.assertEqual(data["genre"], "Comedy")
        self.assertEqual(data["language"], "English")
        self.assertEqual(data["year"], 2012)
        self.assertEqual(data["duration_minutes"], 95)
        self.assertEqual(str(data["rating"]), "6.5")
        self.assertEqual(data["vote_count"], 300)
        self.assertEqual(data["popularity"], 700.0)
        self.assertFalse(data["is_bookable"])
        self.assertFalse(data["is_featured"])
        self.assertFalse(data["is_booking_open"])
        self.assertIsNone(data["showtime"])
        self.assertEqual(data["total_seats"], 0)
        self.assertEqual(data["available_seats"], 0)
        self.assertIsNone(data["price_per_seat"])
        self.assertEqual(data["budget"], 0)
        self.assertEqual(data["revenue"], 0)
        self.assertEqual(data["homepage"], "")
        self.assertEqual(data["tmdb_status"], "Released")
        self.assertEqual(data["keywords"], [])
        self.assertEqual(data["production_companies"], [])
        self.assertEqual(data["production_countries"], [])
        self.assertEqual(data["spoken_languages"], [])
        self.assertEqual(
            data["credits"],
            {
                "directors": ["Kai West"],
                "writers": [],
                "top_cast": [],
                "cast_count": 0,
                "crew_count": 2,
            },
        )

    def test_catalogue_detail_for_featured_movie_includes_tmdb_facts_and_credits_summary(self):
        alpha = self.movies[101]
        response = self.client.get(f"/api/catalogue/{alpha.id}/")
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertTrue(data["is_bookable"])
        self.assertTrue(data["is_featured"])
        self.assertTrue(data["is_booking_open"])
        self.assertEqual(data["featured_rank"], 0)
        self.assertEqual(data["total_seats"], 20)
        self.assertEqual(data["available_seats"], 20)
        self.assertEqual(data["price_per_seat"], "150.00")
        self.assertEqual(parse_datetime(data["showtime"]), alpha.showtime)
        self.assertEqual(data["screen"], tmdb.featured_screen(0))
        self.assertEqual(data["original_title"], "Alpha")
        self.assertEqual(data["tagline"], "Courage has a name.")
        self.assertEqual(data["description"], "A fearless hero saves the city.")
        self.assertEqual(data["budget"], 150000000)
        self.assertEqual(data["revenue"], 800000000)
        self.assertEqual(data["homepage"], "https://alpha.example.com")
        self.assertEqual(data["tmdb_status"], "Released")
        self.assertEqual(data["keywords"], ["hero", "city"])
        self.assertEqual(data["production_companies"], ["Alpha Pictures"])
        self.assertEqual(data["production_countries"], ["United States of America"])
        self.assertEqual(data["spoken_languages"], ["English"])
        self.assertEqual(data["credits"]["directors"], ["Dana Reed"])
        self.assertEqual(data["credits"]["writers"], ["Eli Ford", "Fay Cole"])
        self.assertEqual(
            [(member["name"], member["character"], member["order"]) for member in data["credits"]["top_cast"]],
            [("Ava Storm", "Hero", 0), ("Ben Rivers", "Sidekick", 1), ("Cara Vale", "Villain", 2)],
        )
        self.assertEqual(data["credits"]["cast_count"], 3)
        self.assertEqual(data["credits"]["crew_count"], 4)

    def test_catalogue_detail_for_demo_movie_has_empty_credits_and_is_bookable(self):
        response = self.client.get(f"/api/catalogue/{self.demo.id}/")
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(data["source"], "seed")
        self.assertIsNone(data["tmdb_id"])
        self.assertTrue(data["is_bookable"])
        self.assertEqual(data["total_seats"], 20)
        self.assertEqual(data["genres"], ["Sci-Fi"])
        self.assertEqual(data["keywords"], [])
        self.assertIsNone(data["release_date"])
        self.assertEqual(
            data["credits"],
            {"directors": [], "writers": [], "top_cast": [], "cast_count": 0, "crew_count": 0},
        )

    def test_catalogue_credits_endpoint_returns_full_cast_and_departments(self):
        alpha = self.movies[101]
        response = self.client.get(f"/api/catalogue/{alpha.id}/credits/")
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(
            data["movie"],
            {"id": alpha.id, "tmdb_id": 101, "title": "Alpha Action", "source": "tmdb"},
        )
        self.assertEqual(data["directors"], ["Dana Reed"])
        self.assertEqual(data["writers"], ["Eli Ford", "Fay Cole"])
        self.assertEqual(data["cast_count"], 3)
        self.assertEqual(data["crew_count"], 4)
        self.assertEqual(
            [(member["name"], member["character"], member["order"]) for member in data["cast"]],
            [("Ava Storm", "Hero", 0), ("Ben Rivers", "Sidekick", 1), ("Cara Vale", "Villain", 2)],
        )
        self.assertEqual(
            [member["credit_id"] for member in data["cast"]], ["cast-a1", "cast-a2", "cast-a3"]
        )
        self.assertEqual(
            {(member["name"], member["job"], member["department"]) for member in data["crew"]},
            {
                ("Dana Reed", "Director", "Directing"),
                ("Eli Ford", "Screenplay", "Writing"),
                ("Fay Cole", "Writer", "Writing"),
                ("Gus Hale", "Producer", "Production"),
            },
        )
        departments = {dept["department"]: dept["members"] for dept in data["departments"]}
        self.assertEqual(set(departments), {"Directing", "Writing", "Production"})
        self.assertEqual(
            departments["Writing"],
            [
                {"tmdb_person_id": 22, "name": "Eli Ford", "job": "Screenplay"},
                {"tmdb_person_id": 23, "name": "Fay Cole", "job": "Writer"},
            ],
        )
        self.assertEqual(
            departments["Directing"],
            [{"tmdb_person_id": 21, "name": "Dana Reed", "job": "Director"}],
        )

    def test_catalogue_credits_endpoint_for_demo_movie_is_empty_but_valid(self):
        response = self.client.get(f"/api/catalogue/{self.demo.id}/credits/")
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(data["movie"]["source"], "seed")
        self.assertIsNone(data["movie"]["tmdb_id"])
        self.assertEqual(data["cast"], [])
        self.assertEqual(data["crew"], [])
        self.assertEqual(data["departments"], [])
        self.assertEqual(data["directors"], [])
        self.assertEqual(data["writers"], [])
        self.assertEqual(data["cast_count"], 0)
        self.assertEqual(data["crew_count"], 0)

    def test_catalogue_ids_are_validated(self):
        for bad in ("abc", "0", "-5", "1.5"):
            with self.subTest(bad=bad):
                for url in (f"/api/catalogue/{bad}/", f"/api/catalogue/{bad}/credits/"):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(error_code(response), "INVALID_ID")

        for url in ("/api/catalogue/999999/", "/api/catalogue/999999/credits/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(error_code(response), "MOVIE_NOT_FOUND")

    # --- booking isolation -------------------------------------------------
    def test_browse_only_tmdb_movie_is_not_reachable_through_the_booking_api(self):
        gamma = self.movies[103]
        detail = self.client.get(f"/api/movies/{gamma.id}/")
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(error_code(detail), "MOVIE_NOT_FOUND")

        seats = self.client.get(f"/api/movies/{gamma.id}/seats/")
        self.assertEqual(seats.status_code, 404)
        self.assertEqual(error_code(seats), "MOVIE_NOT_FOUND")

        # Even with a valid (existing featured) seat id, the inactive movie cannot be booked.
        featured_seat = self.movies[101].seats.first()
        response = self.client.post(
            "/api/bookings/",
            {"user_id": self.user.id, "movie_id": gamma.id, "seat_ids": [featured_seat.id]},
            format="json",
            HTTP_IDEMPOTENCY_KEY="browse-only-attempt",
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(error_code(response), "MOVIE_NOT_FOUND")
        self.assertEqual(Booking.objects.count(), 0)

        # /api/movies/ lists only the demo show + the two featured TMDB shows.
        movies = self.client.get("/api/movies/")
        self.assertEqual(movies.status_code, 200)
        self.assertEqual(
            [row["id"] for row in movies.data],
            [self.demo.id, self.movies[101].id, self.movies[102].id],
        )
        self.assertTrue(all(row["total_seats"] == 20 for row in movies.data))
        self.assertTrue(all(row["price_per_seat"] == "150.00" for row in movies.data))

    def test_featured_tmdb_movie_can_be_booked_through_the_existing_booking_api(self):
        alpha = self.movies[101]
        seats = list(alpha.seats.filter(seat_number__in=["A1", "A2"]))
        response = self.client.post(
            "/api/bookings/",
            {
                "user_id": self.user.id,
                "movie_id": alpha.id,
                "seat_ids": [seat.id for seat in seats],
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="tmdb-featured-booking",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], Booking.Status.CONFIRMED)
        self.assertEqual(response.data["movie"]["title"], "Alpha Action")
        self.assertEqual(response.data["movie"]["showtime"] is not None, True)
        self.assertEqual(response.data["seat_count"], 2)
        self.assertEqual(response.data["total_amount"], "300.00")
        booking_id = response.data["id"]

        # Catalogue now reflects the live availability.
        catalogue = self.get_catalogue(search="alpha")
        row = catalogue.data["results"][0]
        self.assertEqual(row["total_seats"], 20)
        self.assertEqual(row["booked_seats"], 2)
        self.assertEqual(row["available_seats"], 18)
        detail = self.client.get(f"/api/catalogue/{alpha.id}/")
        self.assertEqual(detail.data["available_seats"], 18)

        seat_map = self.client.get(f"/api/movies/{alpha.id}/seats/")
        self.assertEqual(seat_map.status_code, 200)
        statuses = {seat["seat_number"]: seat["status"] for seat in seat_map.data["seats"]}
        self.assertEqual(statuses["A1"], "booked")
        self.assertEqual(statuses["A2"], "booked")
        self.assertEqual(statuses["A3"], "available")
        self.assertEqual(seat_map.data["summary"], {"total": 20, "available": 18, "booked": 2})

        # Double-booking the same seat is rejected atomically.
        third = alpha.seats.get(seat_number="A3")
        duplicate = self.client.post(
            "/api/bookings/",
            {
                "user_id": self.user.id,
                "movie_id": alpha.id,
                "seat_ids": [seats[0].id, third.id],
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="tmdb-featured-booking-2",
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(error_code(duplicate), "SEAT_ALREADY_BOOKED")

        # Cancelling releases the seats again.
        cancel = self.client.post(f"/api/bookings/{booking_id}/cancel/")
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.data["status"], Booking.Status.CANCELLED)
        self.assertEqual(self.get_catalogue(search="alpha").data["results"][0]["available_seats"], 20)

    def test_demo_movie_and_existing_bookings_are_untouched_by_import(self):
        demo = self.demo
        original_showtime = demo.showtime
        original_screen = demo.screen
        seat_ids = list(demo.seats.filter(seat_number__in=["A1", "A2"]).values_list("id", flat=True))
        booking = self.client.post(
            "/api/bookings/",
            {"user_id": self.user.id, "movie_id": demo.id, "seat_ids": seat_ids},
            format="json",
            HTTP_IDEMPOTENCY_KEY="demo-booking-before-reimport",
        )
        self.assertEqual(booking.status_code, 201)
        booking_id = booking.data["id"]
        reference = booking.data["booking_reference"]
        movie_pk = demo.pk

        # Re-import (both normal and with --refresh-showtimes).
        self.import_fixture(featured_count=2, now=self.now + timedelta(hours=2))
        self.import_fixture(
            featured_count=2, refresh_showtimes=True, now=self.now + timedelta(days=2)
        )

        demo.refresh_from_db()
        self.assertEqual(demo.pk, movie_pk)
        self.assertEqual(demo.source, Movie.Source.SEED)
        self.assertIsNone(demo.tmdb_id)
        self.assertEqual(demo.showtime, original_showtime)
        self.assertEqual(demo.screen, original_screen)
        self.assertTrue(demo.is_active)
        self.assertEqual(demo.seats.count(), 20)

        saved = Booking.objects.get(pk=booking_id)
        self.assertEqual(saved.status, Booking.Status.CONFIRMED)
        self.assertEqual(saved.booking_reference, reference)
        self.assertEqual(saved.movie_id, demo.pk)
        self.assertEqual(saved.seat_count, 2)
        self.assertTrue(demo.seats.get(seat_number="A1").active_booking_seats.exists())

        # The demo show is still the first entry in /api/movies/ and in the catalogue's
        # showtime sort (its showtime is before the featured TMDB shows).
        movies = self.client.get("/api/movies/")
        self.assertEqual(movies.data[0]["id"], demo.id)
        self.assertEqual(movies.data[0]["available_seats"], 18)
        showtime_order = self.get_catalogue(sort="showtime")
        self.assertEqual(showtime_order.data["results"][0]["id"], demo.id)
