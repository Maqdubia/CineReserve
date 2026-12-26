"""
TMDB 5000 catalogue integration.

Reads the two Kaggle TMDB 5000 CSV files (read-only!) and merges them into the
existing CineReserve Movie table, matched on TMDB movie id:

    tmdb_5000_movies.csv   (id, title, genres, overview, ...)
    tmdb_5000_credits.csv  (movie_id, title, cast, crew)

Rules:
  * ALL movies are imported into the catalogue (browsable via /api/catalogue/).
  * Only a FEATURED subset (top N by popularity, default 50) becomes bookable:
    those movies get a generated upcoming showtime, a screen and the usual
    20 seats (A1-A10, B1-B10), so the existing booking engine can be used
    unchanged. The remaining titles have is_active=False, showtime=None and
    no seats (catalogue-only).
  * The original CSV files are never modified.
  * TMDB ids live in Movie.tmdb_id; local primary keys are never reused for
    TMDB ids, so existing bookings for local movies are untouched.
  * The import is idempotent: re-running it updates metadata and credits in
    place without creating duplicates. Existing showtimes are kept unless
    --refresh-showtimes is passed or a featured showtime has drifted into the past.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from collections import OrderedDict
from datetime import date, datetime, time as datetime_time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.text import slugify

from .constants import SEAT_ROWS, SEATS_PER_ROW
from .models import BookingSeat, Genre, Movie, MovieCast, MovieCrew, Seat

IST = ZoneInfo("Asia/Kolkata")

# How many TMDB movies become bookable shows (top-N by popularity).
TMDB_FEATURED_LIMIT = 50
# Featured showtimes: 4 shows per day in IST, starting the day after tomorrow
# so the hand-written CineReserve demo shows (tomorrow) stay the first ones in
# the "Now showing" list.
FEATURED_SLOTS_IST = ((10, 30), (13, 45), (17, 15), (20, 45))
FEATURED_FIRST_DAY_OFFSET = 2
FEATURED_SCREENS = (
    "Screen 1 · Dolby Atmos",
    "Screen 2",
    "Screen 3 · IMAX",
    "Screen 4",
    "Screen 5",
)

MOVIE_COLUMNS = (
    "id",
    "title",
    "overview",
    "tagline",
    "genres",
    "keywords",
    "production_companies",
    "production_countries",
    "spoken_languages",
    "original_language",
    "original_title",
    "release_date",
    "runtime",
    "vote_average",
    "vote_count",
    "popularity",
    "budget",
    "revenue",
    "homepage",
    "status",
)
CREDIT_COLUMNS = ("movie_id", "title", "cast", "crew")

# English display names for the ISO 639-1 codes used by TMDB's original_language
# (the CSV's spoken_languages column contains native-script names).
LANGUAGE_NAMES = {
    "af": "Afrikaans",
    "ar": "Arabic",
    "cn": "Cantonese",
    "cs": "Czech",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "fa": "Persian",
    "fr": "French",
    "he": "Hebrew",
    "hi": "Hindi",
    "hu": "Hungarian",
    "id": "Indonesian",
    "is": "Icelandic",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "ky": "Kyrgyz",
    "nb": "Norwegian Bokmål",
    "nl": "Dutch",
    "no": "Norwegian",
    "pl": "Polish",
    "ps": "Pashto",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sl": "Slovenian",
    "sv": "Swedish",
    "ta": "Tamil",
    "te": "Telugu",
    "th": "Thai",
    "tr": "Turkish",
    "vi": "Vietnamese",
    "xx": "No Language",
    "zh": "Mandarin",
}

# The CSV has no poster images. Each TMDB movie gets one of the procedural SVG
# poster themes based on its main genre (there is no external image download).
GENRE_POSTER_THEMES = {
    "Science Fiction": "silent-orbit",
    "Action": "neon-horizon",
    "Adventure": "neon-horizon",
    "Thriller": "monsoon-express",
    "Crime": "monsoon-express",
    "Mystery": "the-last-frame",
    "History": "the-last-frame",
    "War": "the-last-frame",
    "Western": "the-last-frame",
    "Fantasy": "aurora-falling",
    "Animation": "aurora-falling",
    "Family": "aurora-falling",
    "Horror": "midnight-archive",
    "Romance": "paper-moons",
    "Music": "paper-moons",
}

WRITER_JOBS = ("Screenplay", "Writer", "Story", "Screenstory", "Teleplay", "Author")


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------
def language_label(code: str) -> str:
    """'en' -> 'English'. Unknown codes are shown upper-cased rather than hidden."""
    code = (code or "").strip()
    if not code:
        return "Unknown"
    return LANGUAGE_NAMES.get(code.lower(), code.upper())


def resolve_language_code(value: str) -> str:
    """Accepts either an ISO code ('hi') or a display name ('Hindi') -> code."""
    text = (value or "").strip()
    if not text:
        return ""
    lowered = text.lower()
    if lowered in LANGUAGE_NAMES:
        return lowered
    for code, name in LANGUAGE_NAMES.items():
        if name.casefold() == text.casefold():
            return code
    return lowered


def genre_poster(genre_names) -> str:
    """Pick a procedural poster theme from the movie's genres."""
    for name in genre_names:
        theme = GENRE_POSTER_THEMES.get(name)
        if theme:
            return theme
    return Movie.PosterTheme.DEFAULT


def featured_showtime(rank: int, now=None) -> datetime:
    """
    The showtime for the featured movie at 0-based `rank`.

    4 shows per day (10:30, 13:45, 17:15, 20:45 IST), starting on
    today + 2 days. Deterministic for a given `now`, so refreshing showtimes
    always produces the same relative schedule.
    """
    now = now or timezone.now()
    slots_per_day = len(FEATURED_SLOTS_IST)
    day = timezone.localtime(now, IST).date() + timedelta(
        days=FEATURED_FIRST_DAY_OFFSET + rank // slots_per_day
    )
    hour, minute = FEATURED_SLOTS_IST[rank % slots_per_day]
    return datetime.combine(day, datetime_time(hour, minute), tzinfo=IST)


def featured_screen(rank: int) -> str:
    return FEATURED_SCREENS[rank % len(FEATURED_SCREENS)]


def _text(value, max_length: int) -> str:
    """Collapse whitespace (TMDB text contains newlines) and truncate safely."""
    if value is None:
        text = ""
    elif isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    return " ".join(text.split())[:max_length].strip()


def _json_list(raw) -> list:
    """Lenient JSON-list parser for metadata columns."""
    if raw is None:
        return []
    text = str(raw).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _credit_list(raw, label: str, tmdb_id: int) -> list:
    """Strict JSON-list parser for cast/crew, so corrupt credit data is reported."""
    if raw is None or str(raw).strip() == "":
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid JSON in the {label} column for movie_id {tmdb_id}: {exc}") from exc
    if not isinstance(parsed, list):
        raise ValueError(f"The {label} column for movie_id {tmdb_id} is not a JSON list.")
    return parsed


def _names(entries, max_length: int) -> list[str]:
    """['Action', ...] from TMDB's [{id, name}, ...] lists (de-duplicated)."""
    names: list[str] = []
    seen: set[str] = set()
    for entry in entries or []:
        if isinstance(entry, dict):
            name = entry.get("name")
        elif isinstance(entry, str):
            name = entry
        else:
            name = None
        if not name:
            continue
        clean = _text(name, max_length)
        key = clean.casefold()
        if clean and key not in seen:
            seen.add(key)
            names.append(clean)
    return names


def _parse_date(raw) -> date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_non_negative_int(raw, default: int = 0) -> int:
    text = str(raw if raw is not None else "").strip()
    if not text:
        return default
    try:
        value = int(Decimal(text))
    except (InvalidOperation, ValueError, OverflowError):
        return default
    return max(value, 0)


def _parse_runtime(raw) -> int:
    text = str(raw or "").strip()
    if not text:
        return 0
    try:
        value = float(text)
    except ValueError:
        return 0
    if value <= 0 or value != value:  # zero, negative or NaN
        return 0
    return min(int(round(value)), 32767)


def _parse_rating(raw) -> Decimal:
    try:
        value = Decimal(str(raw if raw is not None else "0").strip() or "0")
    except InvalidOperation:
        value = Decimal("0")
    if not value.is_finite():
        value = Decimal("0")
    value = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return min(max(value, Decimal("0.0")), Decimal("10.0"))


def _parse_popularity(raw) -> Decimal:
    try:
        value = Decimal(str(raw if raw is not None else "0").strip() or "0")
    except InvalidOperation:
        value = Decimal("0")
    if not value.is_finite():
        value = Decimal("0")
    value = min(max(value, Decimal("0")), Decimal("999999999.999"))
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _build_slug(title: str, tmdb_id: int) -> str:
    base = slugify(title)[:120].strip("-") or f"movie-{tmdb_id}"
    return f"{base}-tmdb-{tmdb_id}"


def _to_int(raw, label: str) -> int:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer, got {raw!r}.") from exc


# ---------------------------------------------------------------------------
# CSV reading (read-only)
# ---------------------------------------------------------------------------
def _read_csv(path, required_columns, label: str) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"The {label} CSV file was not found: {path}")
    # Cast/crew cells can be several hundred kilobytes, above csv's default 128 KiB limit.
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:  # read-only
            reader = csv.DictReader(handle)
            header = reader.fieldnames or []
            missing = [column for column in required_columns if column not in header]
            if missing:
                raise ValueError(
                    f"{path.name} is missing required column(s): {', '.join(missing)}."
                )
            return list(reader)
    except OSError as exc:
        raise ValueError(f"Could not read {label} CSV file {path}: {exc}") from exc


def _build_movie_fields(row: dict) -> tuple[dict, list[str]]:
    """Map one tmdb_5000_movies.csv row to Movie model fields (+ genre names)."""
    tmdb_id = _to_int(row.get("id"), "movie id")
    if tmdb_id <= 0:
        raise ValueError(f"Invalid TMDB movie id {tmdb_id}.")
    title = _text(row.get("title"), 160) or f"TMDB Movie {tmdb_id}"
    original_title = _text(row.get("original_title"), 200) or title
    genre_entries = _json_list(row.get("genres"))
    genre_names = _names(genre_entries, 60) or ["Uncategorised"]
    language_code = _text(row.get("original_language"), 10).lower()

    fields = {
        "tmdb_id": tmdb_id,
        "title": title,
        "original_title": original_title,
        "tagline": _text(row.get("tagline"), 300),
        "description": _text(row.get("overview"), 100000)
        or "No overview is available for this title yet.",
        "genre": genre_names[0][:80],
        "language": language_label(language_code),
        "duration_minutes": _parse_runtime(row.get("runtime")),
        "rating": _parse_rating(row.get("vote_average")),
        "poster": genre_poster(genre_names),
        "original_language": language_code,
        "release_date": _parse_date(row.get("release_date")),
        "vote_count": _parse_non_negative_int(row.get("vote_count")),
        "popularity": _parse_popularity(row.get("popularity")),
        "budget": _parse_non_negative_int(row.get("budget")),
        "revenue": _parse_non_negative_int(row.get("revenue")),
        "homepage": _text(row.get("homepage"), 255),
        "tmdb_status": _text(row.get("status"), 30),
        "keywords": _names(_json_list(row.get("keywords")), 120),
        "production_companies": _names(_json_list(row.get("production_companies")), 160),
        "production_countries": _names(_json_list(row.get("production_countries")), 100),
        "spoken_languages": _names(_json_list(row.get("spoken_languages")), 80),
        "source": Movie.Source.TMDB,
    }
    return fields, genre_names


def choose_featured(movie_rows, limit: int = TMDB_FEATURED_LIMIT) -> list[int]:
    """
    The featured (bookable) subset: the top `limit` TMDB movies by popularity
    that have everything a bookable show needs (released, runtime, overview,
    genres, release date and at least one vote). Deterministic for the CSV.
    """
    candidates = []
    for row in movie_rows:
        if (row.get("status") or "").strip() != "Released":
            continue
        if _parse_runtime(row.get("runtime")) <= 0:
            continue
        if _parse_non_negative_int(row.get("vote_count")) <= 0:
            continue
        if _parse_date(row.get("release_date")) is None:
            continue
        if not (row.get("overview") or "").strip():
            continue
        if not _json_list(row.get("genres")):
            continue
        tmdb_id = _to_int(row.get("id"), "movie id")
        popularity = float(_parse_popularity(row.get("popularity")))
        vote_count = _parse_non_negative_int(row.get("vote_count"))
        # Highest popularity first, then most votes, then lowest TMDB id.
        candidates.append((-popularity, -vote_count, tmdb_id))
    candidates.sort()
    return [tmdb_id for _, _, tmdb_id in candidates[: max(int(limit), 0)]]


# ---------------------------------------------------------------------------
# Featured showtimes (also used by `seed_data --refresh-showtimes`)
# ---------------------------------------------------------------------------
def refresh_featured_showtimes(now=None) -> int:
    """Move every active featured TMDB screening to its relative showtime for `now`."""
    now = now or timezone.now()
    updated = 0
    movies = Movie.objects.filter(
        source=Movie.Source.TMDB, is_active=True, featured_rank__isnull=False
    )
    for movie in movies:
        showtime = featured_showtime(movie.featured_rank, now)
        screen = featured_screen(movie.featured_rank)
        changed = []
        if movie.showtime != showtime:
            movie.showtime = showtime
            changed.append("showtime")
        if movie.screen != screen:
            movie.screen = screen
            changed.append("screen")
        if changed:
            changed.append("updated_at")
            movie.save(update_fields=changed)
            updated += 1
    return updated


# ---------------------------------------------------------------------------
# Importer
# ---------------------------------------------------------------------------
def import_tmdb(
    *,
    movies_path,
    credits_path,
    featured_count: int = TMDB_FEATURED_LIMIT,
    refresh_showtimes: bool = False,
    now=None,
) -> dict:
    """
    Import/refresh the TMDB catalogue from the two CSV files.

    Returns a stats dictionary (also used by the management command output).
    Raises ValueError for missing files, bad columns or corrupt ids/JSON.
    """
    started = time.perf_counter()
    now = now or timezone.now()

    # 1. Read both CSV files (read-only) and validate the join key.
    movie_rows = _read_csv(movies_path, MOVIE_COLUMNS, "movies")
    credit_rows = _read_csv(credits_path, CREDIT_COLUMNS, "credits")

    movies_by_id: dict[int, dict] = {}
    for row in movie_rows:
        tmdb_id = _to_int(row.get("id"), "movie id")
        if tmdb_id <= 0:
            raise ValueError(f"Invalid movie id {tmdb_id} in {movies_path}.")
        if tmdb_id in movies_by_id:
            raise ValueError(f"Duplicate movie id {tmdb_id} in {movies_path}.")
        movies_by_id[tmdb_id] = row

    credits_by_id: dict[int, dict] = {}
    for row in credit_rows:
        movie_id = _to_int(row.get("movie_id"), "movie_id")
        if movie_id in credits_by_id:
            raise ValueError(f"Duplicate movie_id {movie_id} in {credits_path}.")
        credits_by_id[movie_id] = row

    unmatched_credits = len(set(credits_by_id) - set(movies_by_id))
    movies_without_credits = len(set(movies_by_id) - set(credits_by_id))

    stats = {
        "movies_in_csv": len(movies_by_id),
        "credits_in_csv": len(credits_by_id),
        "movies_created": 0,
        "movies_updated": 0,
        "genres_created": 0,
        "genre_links": 0,
        "cast_rows": 0,
        "crew_rows": 0,
        "unmatched_credits": unmatched_credits,
        "movies_without_credits": movies_without_credits,
        "featured": 0,
        "demoted": 0,
        "showtimes_set": 0,
        "showtimes_refreshed": 0,
        "seats_created": 0,
        "featured_ids": [],
    }

    with transaction.atomic():
        # 2. Genres (shared across movies).
        parsed = []
        genre_entries_by_name: "OrderedDict[str, int | None]" = OrderedDict()
        for tmdb_id, row in movies_by_id.items():
            fields, genre_names = _build_movie_fields(row)
            parsed.append((tmdb_id, fields, genre_names))
            for entry in _json_list(row.get("genres")):
                if isinstance(entry, dict) and entry.get("name"):
                    name = _text(entry["name"], 60)
                    if name and name.casefold() not in {k.casefold() for k in genre_entries_by_name}:
                        genre_entries_by_name[name] = _parse_non_negative_int(entry.get("id")) or None

        genre_by_key = {genre.name.casefold(): genre for genre in Genre.objects.all()}
        new_genres = []
        for name, tmdb_genre_id in genre_entries_by_name.items():
            key = name.casefold()
            if key not in genre_by_key:
                genre = Genre(name=name, tmdb_id=tmdb_genre_id)
                new_genres.append(genre)
                genre_by_key[key] = genre
        if new_genres:
            Genre.objects.bulk_create(new_genres, batch_size=200)
            stats["genres_created"] = len(new_genres)
            # Re-read so every genre has its database id.
            genre_by_key = {genre.name.casefold(): genre for genre in Genre.objects.all()}

        # 3. Insert new movies / update existing ones in place (idempotent by tmdb_id).
        existing_by_tmdb = {
            movie.tmdb_id: movie for movie in Movie.objects.filter(tmdb_id__in=list(movies_by_id))
        }
        to_create, to_update = [], []
        for tmdb_id, fields, _genre_names in parsed:
            existing = existing_by_tmdb.get(tmdb_id)
            if existing is None:
                # bulk_create does not emit post_save signals, so no seats are
                # created here; the featured step below creates them explicitly.
                to_create.append(
                    Movie(
                        **fields,
                        slug=_build_slug(fields["title"], tmdb_id),
                        certificate="NR",  # the CSV has no certificate data
                        is_active=False,
                        showtime=None,
                        screen="",
                    )
                )
            else:
                for key, value in fields.items():
                    if key in ("tmdb_id", "source"):
                        continue
                    setattr(existing, key, value)
                existing.updated_at = now
                to_update.append(existing)

        if to_create:
            Movie.objects.bulk_create(to_create, batch_size=500)
        if to_update:
            update_fields = [
                key for key in parsed[0][1].keys() if key not in ("tmdb_id", "source")
            ] + ["updated_at"]
            Movie.objects.bulk_update(to_update, fields=update_fields, batch_size=500)
        stats["movies_created"] = len(to_create)
        stats["movies_updated"] = len(to_update)

        movie_id_by_tmdb = dict(
            Movie.objects.filter(tmdb_id__in=list(movies_by_id)).values_list("tmdb_id", "id")
        )
        all_movie_ids = list(movie_id_by_tmdb.values())

        # 4. Rebuild the genre links of the imported movies.
        Through = Movie.genres.through
        Through.objects.filter(movie_id__in=all_movie_ids).delete()
        links = []
        for tmdb_id, _fields, genre_names in parsed:
            seen_ids = set()
            for name in genre_names:
                genre = genre_by_key.get(name.casefold())
                if genre is not None and genre.id not in seen_ids:
                    seen_ids.add(genre.id)
                    links.append(Through(movie_id=movie_id_by_tmdb[tmdb_id], genre_id=genre.id))
        if links:
            Through.objects.bulk_create(links, batch_size=2000)
        stats["genre_links"] = len(links)

        # 5. Rebuild cast and crew credits, matched by id == movie_id.
        MovieCast.objects.filter(movie_id__in=all_movie_ids).delete()
        MovieCrew.objects.filter(movie_id__in=all_movie_ids).delete()

        cast_buffer: list[MovieCast] = []
        crew_buffer: list[MovieCrew] = []

        def flush_credits():
            if cast_buffer:
                MovieCast.objects.bulk_create(cast_buffer, batch_size=1000)
                stats["cast_rows"] += len(cast_buffer)
                cast_buffer.clear()
            if crew_buffer:
                MovieCrew.objects.bulk_create(crew_buffer, batch_size=1000)
                stats["crew_rows"] += len(crew_buffer)
                crew_buffer.clear()

        for tmdb_id in movies_by_id:
            credit_row = credits_by_id.get(tmdb_id)
            if credit_row is None:
                continue
            movie_id = movie_id_by_tmdb[tmdb_id]
            for index, member in enumerate(_credit_list(credit_row.get("cast"), "cast", tmdb_id)):
                if not isinstance(member, dict):
                    continue
                person_id = _parse_non_negative_int(member.get("id"))
                order = min(_parse_non_negative_int(member.get("order")), 32767)
                credit_id = _text(member.get("credit_id"), 64) or (
                    f"movie-{tmdb_id}-cast-{person_id}-{index}"
                )
                cast_id_raw = member.get("cast_id")
                cast_buffer.append(
                    MovieCast(
                        movie_id=movie_id,
                        tmdb_person_id=person_id,
                        name=_text(member.get("name"), 120) or "Unknown",
                        character=_text(member.get("character"), 300),
                        order=order,
                        gender=min(_parse_non_negative_int(member.get("gender")), 32767),
                        cast_id=_parse_non_negative_int(cast_id_raw) if cast_id_raw is not None else None,
                        credit_id=credit_id,
                    )
                )
            for index, member in enumerate(_credit_list(credit_row.get("crew"), "crew", tmdb_id)):
                if not isinstance(member, dict):
                    continue
                person_id = _parse_non_negative_int(member.get("id"))
                credit_id = _text(member.get("credit_id"), 64) or (
                    f"movie-{tmdb_id}-crew-{person_id}-{index}"
                )
                crew_buffer.append(
                    MovieCrew(
                        movie_id=movie_id,
                        tmdb_person_id=person_id,
                        name=_text(member.get("name"), 120) or "Unknown",
                        job=_text(member.get("job"), 100) or "Crew",
                        department=_text(member.get("department"), 60),
                        gender=min(_parse_non_negative_int(member.get("gender")), 32767),
                        credit_id=credit_id,
                    )
                )
            if len(cast_buffer) + len(crew_buffer) >= 5000:
                flush_credits()
        flush_credits()

        # 6. Featured subset: top N by popularity become bookable shows.
        featured_ids = choose_featured(movie_rows, featured_count)
        stats["featured_ids"] = featured_ids
        stats["featured"] = len(featured_ids)

        # Demote TMDB movies that are no longer in the featured subset (e.g. if
        # --featured-count was reduced). Seats are only removed when no booking
        # references them, so booking history is never damaged.
        stale = list(
            Movie.objects.filter(source=Movie.Source.TMDB, is_active=True).exclude(
                tmdb_id__in=featured_ids
            )
        )
        for movie in stale:
            movie.is_active = False
            movie.featured_rank = None
            movie.showtime = None
            movie.screen = ""
            movie.save(
                update_fields=["is_active", "featured_rank", "showtime", "screen", "updated_at"]
            )
            if not BookingSeat.objects.filter(movie=movie).exists():
                Seat.objects.filter(movie=movie).delete()
            stats["demoted"] += 1

        if featured_ids:
            featured_by_tmdb = {
                movie.tmdb_id: movie
                for movie in Movie.objects.filter(tmdb_id__in=featured_ids)
            }
            # If any featured screening is missing a showtime or has drifted
            # into the past, re-schedule the whole featured set relative to now.
            refresh_all = refresh_showtimes or any(
                featured_by_tmdb[tmdb_id].showtime is None
                or featured_by_tmdb[tmdb_id].showtime <= now
                for tmdb_id in featured_ids
                if tmdb_id in featured_by_tmdb
            )
            for rank, tmdb_id in enumerate(featured_ids):
                movie = featured_by_tmdb.get(tmdb_id)
                if movie is None:
                    continue
                desired_showtime = featured_showtime(rank, now)
                desired_screen = featured_screen(rank)
                changed = []
                if not movie.is_active:
                    movie.is_active = True
                    changed.append("is_active")
                if movie.featured_rank != rank:
                    movie.featured_rank = rank
                    changed.append("featured_rank")
                if refresh_all and movie.showtime != desired_showtime:
                    movie.showtime = desired_showtime
                    changed.append("showtime")
                if movie.screen != desired_screen:
                    movie.screen = desired_screen
                    changed.append("screen")
                if changed:
                    movie.updated_at = now
                    changed.append("updated_at")
                    movie.save(update_fields=changed)
                    if "showtime" in changed:
                        stats["showtimes_set"] += 1
                        if refresh_showtimes and movie.showtime is not None:
                            stats["showtimes_refreshed"] += 1

                # Self-heal: every featured show must have exactly 20 seats.
                existing_seat_numbers = set(movie.seats.values_list("seat_number", flat=True))
                missing_seats = [
                    Seat(movie=movie, seat_number=f"{row}{number}", row=row, number=number)
                    for row in SEAT_ROWS
                    for number in range(1, SEATS_PER_ROW + 1)
                    if f"{row}{number}" not in existing_seat_numbers
                ]
                if missing_seats:
                    Seat.objects.bulk_create(missing_seats, batch_size=100)
                    stats["seats_created"] += len(missing_seats)

    stats["duration_seconds"] = round(time.perf_counter() - started, 2)
    stats["catalogue_total"] = Movie.objects.count()
    stats["bookable_total"] = Movie.objects.filter(
        is_active=True, showtime__isnull=False
    ).count()
    stats["featured_seats_total"] = Seat.objects.filter(
        movie__source=Movie.Source.TMDB, movie__featured_rank__isnull=False
    ).count()
    return stats


# ---------------------------------------------------------------------------
# Read helpers used by the API
# ---------------------------------------------------------------------------
def summarise_crew(crew) -> tuple[list[str], list[str]]:
    """(directors, writers) unique names in crew order for a list of MovieCrew."""
    directors, writers = [], []
    seen_directors, seen_writers = set(), set()
    for member in crew:
        if member.job == "Director" and member.name not in seen_directors:
            seen_directors.add(member.name)
            directors.append(member.name)
        elif member.job in WRITER_JOBS and member.name not in seen_writers:
            seen_writers.add(member.name)
            writers.append(member.name)
    return directors, writers


def credits_summary(movie: Movie, top_n: int = 10) -> dict:
    """Compact cast/crew summary embedded in GET /api/catalogue/{id}/."""
    crew = list(movie.crew_members.all())
    directors, writers = summarise_crew(crew)
    cast_qs = movie.cast_members.all()
    top_cast = [
        {"name": member.name, "character": member.character, "order": member.order}
        for member in cast_qs[:top_n]
    ]
    return {
        "directors": directors,
        "writers": writers,
        "top_cast": top_cast,
        "cast_count": cast_qs.count(),
        "crew_count": len(crew),
    }


def credits_payload(movie: Movie) -> dict:
    """Full cast + crew for GET /api/catalogue/{id}/credits/."""
    cast = list(movie.cast_members.all())
    crew = list(movie.crew_members.all())
    directors, writers = summarise_crew(crew)
    departments: "OrderedDict[str, list[dict]]" = OrderedDict()
    for member in crew:
        department = member.department or "Other"
        departments.setdefault(department, []).append(
            {"tmdb_person_id": member.tmdb_person_id, "name": member.name, "job": member.job}
        )
    return {
        "movie": {
            "id": movie.id,
            "tmdb_id": movie.tmdb_id,
            "title": movie.title,
            "source": movie.source,
        },
        "directors": directors,
        "writers": writers,
        "cast": [
            {
                "tmdb_person_id": member.tmdb_person_id,
                "name": member.name,
                "character": member.character,
                "order": member.order,
                "gender": member.gender,
                "credit_id": member.credit_id,
            }
            for member in cast
        ],
        "crew": [
            {
                "tmdb_person_id": member.tmdb_person_id,
                "name": member.name,
                "job": member.job,
                "department": member.department,
                "gender": member.gender,
                "credit_id": member.credit_id,
            }
            for member in crew
        ],
        "departments": [
            {"department": name, "members": members} for name, members in departments.items()
        ],
        "cast_count": len(cast),
        "crew_count": len(crew),
    }


def catalogue_totals() -> dict:
    """Counts used by the catalogue filter endpoint and command output."""
    total = Movie.objects.count()
    bookable = Movie.objects.filter(is_active=True, showtime__isnull=False).count()
    tmdb = Movie.objects.filter(source=Movie.Source.TMDB).count()
    genre_count = Genre.objects.annotate(movie_count=Count("movies")).count()
    return {
        "total": total,
        "bookable": bookable,
        "tmdb": tmdb,
        "seeded": total - tmdb,
        "genres": genre_count,
    }


# Sort options exposed by GET /api/catalogue/ (value -> human label).
CATALOGUE_SORTS = OrderedDict(
    [
        ("popularity", "Most popular"),
        ("rating", "Highest rated"),
        ("votes", "Most voted"),
        ("release_date", "Newest releases"),
        ("title", "A to Z"),
        ("showtime", "Next showtime"),
    ]
)

DEFAULT_CATALOGUE_SORT = "popularity"
CATALOGUE_PAGE_SIZE = 24
CATALOGUE_MAX_PAGE_SIZE = 48


def catalogue_filters() -> dict:
    """Facets for the catalogue UI: genres, languages, sort options and totals."""
    # Genres: TMDB genres (M2M counts) plus any seed-only genre strings
    # (e.g. "Sci-Fi") so the demo movies remain filterable too.
    genres = [
        {"name": genre.name, "count": genre.movie_count}
        for genre in Genre.objects.annotate(movie_count=Count("movies", distinct=True)).order_by(
            "name"
        )
    ]
    known = {item["name"].casefold() for item in genres}
    seed_genres = (
        Movie.objects.filter(source=Movie.Source.SEED)
        .exclude(genre="")
        .values("genre")
        .order_by()
        .annotate(movie_count=Count("id"))
    )
    for entry in seed_genres:
        name = entry["genre"]
        if name.casefold() not in known:
            known.add(name.casefold())
            genres.append({"name": name, "count": entry["movie_count"]})
    genres.sort(key=lambda item: item["name"].casefold())

    # Languages: group by ISO code so "en" and the demo's "English" count together.
    counts: dict[str, int] = {}
    tmdb_languages = (
        Movie.objects.filter(source=Movie.Source.TMDB)
        .exclude(original_language="")
        .values("original_language")
        .order_by()
        .annotate(movie_count=Count("id"))
    )
    for entry in tmdb_languages:
        code = entry["original_language"]
        counts[code] = counts.get(code, 0) + entry["movie_count"]
    seed_languages = (
        Movie.objects.filter(source=Movie.Source.SEED)
        .exclude(language="")
        .values("language")
        .order_by()
        .annotate(movie_count=Count("id"))
    )
    for entry in seed_languages:
        code = resolve_language_code(entry["language"])
        counts[code] = counts.get(code, 0) + entry["movie_count"]
    languages = [
        {"code": code, "name": language_label(code), "count": count}
        for code, count in counts.items()
    ]
    languages.sort(key=lambda item: (-item["count"], item["name"]))

    totals = catalogue_totals()
    return {
        "genres": genres,
        "languages": languages,
        "sorts": [{"value": value, "label": label} for value, label in CATALOGUE_SORTS.items()],
        "default_sort": DEFAULT_CATALOGUE_SORT,
        "page_size": CATALOGUE_PAGE_SIZE,
        "totals": {
            "all": totals["total"],
            "bookable": totals["bookable"],
            "tmdb": totals["tmdb"],
            "seeded": totals["seeded"],
        },
    }
