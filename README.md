# CineReserve — Movie Seat Reservation System

**CineReserve** is a complete, working movie seat reservation system: a polished dark-cinema React frontend, a Django REST API and a MySQL 8.4 database. Customers browse shows, pick seats from a 20-seat auditorium, see the price update live (₹150 per seat, 15% off for 4 or more), confirm a booking, look up their tickets and cancel them. All business rules, prices, availability, locking and idempotency are enforced by the backend.

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite 8, React Router 7, hand-written CSS design system (no UI kit), inline SVG posters |
| Backend | Python 3.13, Django 5.2, Django REST Framework 3.18, django-cors-headers |
| Database | MySQL 8.4 (InnoDB, `utf8mb4`), `mysqlclient` + `cryptography` |
| Tests | 47 Django tests (including real concurrent races against MySQL), a Postman collection (48 requests / 121 assertions, verified with Newman), a stdlib concurrency script |

---

## Screenshots

| Landing page | Seat selection |
|---|---|
| ![Home hero](screenshots/01-home-hero.jpg) | ![Seat selection](screenshots/04-seat-selection.jpg) |
| **Order summary — 4 seats → ₹510** | **Booking confirmed** |
| ![Order summary](screenshots/05-order-summary.jpg) | ![Booking confirmed](screenshots/08-booking-confirmed.jpg) |

All 14 screenshots (showtimes grid, seat limit warning, conflict refresh, cancel dialog, cancelled ticket, booking history, closed show, profile switcher, empty state) are in [`screenshots/`](screenshots/README.md).

---

## Features

### Customer experience (React frontend)

- **Dark cinema theme** — near-black background, warm gold accent, Bebas Neue display type + Inter body type, fully responsive layout (desktop, tablet, mobile breakpoints).
- **Home page** — hero with the next show and a "Book seats" call to action, a "Now showing" grid with poster, genre, rating, runtime, showtime, price and **live seat availability**, plus a footer.
- **Movie detail + seat selection** — movie info, showtime in IST, screen, then a 20-seat chart (rows A and B, 10 seats per row) with a curved screen indicator and a legend for **Available / Selected / Booked**.
- **Multi-select with live price** — select up to 6 seats; each tap adds/removes a seat chip. Subtotal, group discount, total, "you save" hint and the confirm button label update instantly using the pricing rules sent by the API.
- **6-seat limit** — a 7th seat cannot be selected; a warning explains "You can select up to 6 seats in one booking. Remove a seat before choosing another."
- **Review & confirm** — booking profile, seat chips with remove buttons, price breakdown and a single "Confirm booking · ₹X" button. The button is disabled while submitting and while the show is closed.
- **Booking confirmation** — redirect to `/bookings/{id}?new=1` with a success banner and an e-ticket: poster, showtime, screen, seats, booking reference, pricing breakdown and status.
- **Cancellation** — "Cancel booking" opens a confirmation dialog explaining that the seats will be released immediately; confirming calls the cancel endpoint and the ticket switches to the **CANCELLED** state with a notice and timestamp.
- **My bookings** — All / Confirmed / Cancelled filter tabs, booking cards with live status badges (refreshed from the API), totals, seats and View ticket / Cancel actions, plus an empty state.
- **Booking profile switcher** — choose between the seeded profiles or create a new one from the navbar modal (the selection is remembered in `localStorage`). This is how the assignment's "user" is simulated — see [Assumptions](#assumptions-limitations--notes).
- **Conflict handling** — if another guest books one of your seats while you are choosing, confirming returns `409 SEAT_ALREADY_BOOKED`; the UI shows the server message, **refreshes the seat map**, drops the unavailable seats from the selection and lets you pick again.
- **Closed shows** — when a showtime has passed, the page shows a "Booking closed" banner with the showtime, disables all seats and disables the confirm button.
- **Error & loading states** — boot spinner, offline screen with retry, page loaders, inline alerts and a 404 page.

### Business rules (enforced on the backend)

- Every movie has **exactly 20 unique seats**: A1–A10 and B1–B10, created automatically when a movie is saved (and self-healed by the seed command).
- **Price:** ₹150.00 per seat. **15% discount** when 4 or more seats are booked in one booking.
- **1 to 6 seats** per booking. 7 or more → `400 TOO_MANY_SEATS`; zero → `400 TOO_FEW_SEATS`; duplicate seat ids → `400 DUPLICATE_SEATS`.
- **No double booking:** seats already reserved for the show are rejected with `409 SEAT_ALREADY_BOOKED`; the whole request is rejected (no partial booking).
- **Prices are always computed by the backend** from the seat count. `total_amount`, `status`, etc. sent by a client are ignored.
- **Past shows cannot be booked:** a booking for a movie whose `showtime <= now` → `409 SHOW_ALREADY_STARTED`.
- **Cancellation** releases the seats immediately (they become bookable again), keeps the booking and its seat lines for history, and rejects a second cancellation with `409 BOOKING_ALREADY_CANCELLED`.
- **Booking history** returns every booking of a user (confirmed and cancelled), newest first, with no duplicates.

### Reliability & concurrency

- Each booking and cancellation runs inside a single **database transaction**.
- `SELECT … FOR UPDATE` row locks on the **Movie** row (same lock order everywhere → no deadlocks) and on the requested **Seat** rows serialise competing requests for the same show.
- Database-level safety nets: `UNIQUE(idempotency_key)`, `UNIQUE(movie_id, active_seat_id)` (one active reservation per seat), `UNIQUE(movie_id, seat_number)`, `UNIQUE(booking_id, seat_id)`, and `CHECK` constraints for seat counts, amounts, status and rating.
- **Idempotency-Key** support: the first submission returns `201`; an identical retry with the same key returns `200` with the same booking and `X-Idempotent-Replay: true`; reusing the key with a different payload returns `409 IDEMPOTENCY_KEY_REUSED`.
- **Exactly one winner** when several users race for the same seat: one `201`, everyone else `409 SEAT_ALREADY_BOOKED`. Concurrent identical submissions create one booking. Concurrent cancellations succeed once.
- **Uniform JSON error envelope** for every failure, including unknown routes (`404`), wrong methods (`405`) and malformed JSON (`400`) — never an HTML error page from the API.

---

## Project structure

```text
CineReserve/
├── backend/                        Django 5.2 + DRF API
│   ├── config/                     project settings, root urls, wsgi/asgi
│   ├── cinema/                     the single Django app
│   │   ├── constants.py            pricing & seat constants (single source of truth)
│   │   ├── models.py               User, Movie, Seat, Booking, BookingSeat + constraints, seat signal
│   │   ├── serializers.py          validation & JSON shapes (User, Movie, Booking, …)
│   │   ├── services.py             pricing, locking, create_booking, cancel_booking, idempotency
│   │   ├── views.py                thin @api_view endpoints
│   │   ├── urls.py                 /api/... routes + catch-all JSON 404
│   │   ├── exceptions.py           BookingError, uniform error envelope, DRF exception handler
│   │   ├── admin.py                Django admin registrations
│   │   ├── tests.py                47 tests (models, API, constraints, concurrency)
│   │   ├── migrations/0001_initial.py
│   │   └── management/commands/seed_data.py   idempotent demo data seeding
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env                        local settings (not committed; copy from .env.example)
│   └── .env.example
├── database/
│   └── setup.sql                   creates the `cinereserve` database, app user and grants
├── frontend/                       React 19 + Vite 8 single-page app
│   ├── index.html
│   ├── package.json / vite.config.js   (dev proxy: /api → http://127.0.0.1:8000)
│   └── src/
│       ├── main.jsx, App.jsx       routes & profile state
│       ├── api.js                  fetch wrapper, API functions, idempotency key helper
│       ├── utils/format.js         IST date/time, ₹ money and price helpers
│       ├── components/             Navbar, Footer, Poster (SVG art), SeatMap, ProfileModal, ConfirmDialog, Icons
│       ├── pages/                  HomePage, MovieDetailPage, BookingDetailPage, BookingsPage, NotFoundPage
│       ├── styles.css              imports the styles/ modules
│       └── styles/                 base, components, home, booking, tickets, responsive
├── postman/
│   └── CineReserve.postman_collection.json   end-to-end API collection (v2.1)
├── screenshots/                    14 screenshots + README describing each one
├── scripts/
│   ├── start_mysql.ps1             starts the project-local MySQL 8.4 server (port 3306)
│   ├── stop_mysql.ps1              stops it
│   ├── run_backend.ps1             migrate + seed + runserver
│   ├── run_frontend.ps1            npm install (if needed) + vite dev server
│   └── concurrency_check.py        live race smoke check (stdlib only)
├── mysql-data/                     project-local MySQL 8.4 data directory (generated, not committed)
├── .venv/                          Python 3.13 virtual environment (generated, not committed)
├── .gitignore
└── README.md
```

---

## How it works

### Data model

All tables use InnoDB and `utf8mb4_unicode_ci`; primary keys are `BIGINT AUTO_INCREMENT`.

| Table / model | Purpose | Important columns |
|---|---|---|
| `cinema_user` (`User`) | Booking profile (lightweight, no passwords) | `full_name`, `email` **UNIQUE**, `phone`, `created_at` |
| `cinema_movie` (`Movie`) | A movie **screening** (movie + showtime) with its own 20-seat auditorium | `title`, `slug` unique, `tagline`, `description`, `genre`, `language`, `duration_minutes`, `certificate`, `rating`, `showtime`, `screen`, `poster`, `is_active`, timestamps |
| `cinema_seat` (`Seat`) | One physical seat of a movie | `movie_id` FK, `seat_number` (e.g. `A1`), `row`, `number`, `created_at` |
| `cinema_booking` (`Booking`) | A reservation made by a user for one screening | `booking_reference` (`CR-XXXXXXXX`, unique), `user_id` FK, `movie_id` FK, `status` (`CONFIRMED`/`CANCELLED`), `seat_count`, `subtotal`, `discount_amount`, `total_amount`, `currency`, `idempotency_key`, `request_fingerprint`, `created_at`, `cancelled_at` |
| `cinema_bookingseat` (`BookingSeat`) | One seat line of a booking | `booking_id` FK, `movie_id` FK, `seat_id` FK, `active_seat_id` FK (nullable), `unit_price`, `created_at` |

Constraints and indexes defined in [`backend/cinema/models.py`](backend/cinema/models.py) and migration `0001_initial`:

- `cinema_seat`: `UNIQUE(movie, seat_number)` (`uniq_seat_number_per_movie`), `UNIQUE(movie, row, number)` (`uniq_seat_position_per_movie`), `CHECK(number BETWEEN 1 AND 10)`, index `(movie, row)`.
- `cinema_movie`: `CHECK(duration_minutes > 0)`, `CHECK(rating BETWEEN 0 AND 10)`, index `(showtime, is_active)`.
- `cinema_booking`: `UNIQUE(idempotency_key)` (NULL allowed, MySQL permits many NULLs), `CHECK(seat_count BETWEEN 1 AND 6)`, `CHECK(subtotal, discount_amount, total_amount >= 0)`, `CHECK(status IN ('CONFIRMED','CANCELLED'))`, indexes `(movie, status)`, `(user, created_at)`, `(status, created_at)`.
- `cinema_bookingseat`: `UNIQUE(booking, seat)` (`uniq_seat_per_booking`), **`UNIQUE(movie, active_seat)` (`uniq_active_seat_per_movie`)**, `CHECK(unit_price >= 0)`.
- Foreign keys: `Booking.user` and `Booking.movie` use `PROTECT` (history is never silently deleted by removing a user or movie); `BookingSeat.booking` uses `CASCADE`; seat/movie references use `PROTECT`.
- Indexes also exist automatically on FK columns and the unique constraints above.

**How seat availability is derived.** There is no mutable "booked" flag on seats. A seat is reserved for a movie if an *active* `BookingSeat` row exists for it: `active_seat = seat` while the booking is confirmed, and `active_seat = NULL` after cancellation. The booked seat set is the `active_seat` values of confirmed bookings. The `UNIQUE(movie, active_seat)` constraint therefore guarantees in the database that **at most one active reservation exists per seat per movie**, while cancelled bookings can keep any number of historical rows (NULLs never collide). Availability returned by the API is always computed live from these rows.

**Why `Movie` is "movie + showtime".** The brief asks for "exactly 20 seats per movie". Modelling each showtime as a `Movie` row gives each screening its own 20-seat auditorium, its own seat map and its own bookings, which keeps the seat-reservation rules simple and unambiguous. Movie details (title, genre, poster, etc.) live on the same row.

### Pricing rules

Constants live in [`backend/cinema/constants.py`](backend/cinema/constants.py): `SEAT_PRICE = 150.00`, `DISCOUNT_THRESHOLD = 4`, `DISCOUNT_RATE = 0.15`, `MIN_SEATS_PER_BOOKING = 1`, `MAX_SEATS_PER_BOOKING = 6`, `CURRENCY = "INR"`. Amounts are computed with `Decimal` and rounded half-up to 2 places.

| Seats | Subtotal | Discount (15% from 4 seats) | Total |
|---|---|---|---|
| 1 | ₹150.00 | ₹0.00 | ₹150.00 |
| 2 | ₹300.00 | ₹0.00 | ₹300.00 |
| 3 | ₹450.00 | ₹0.00 | ₹450.00 |
| 4 | ₹600.00 | −₹90.00 | **₹510.00** |
| 5 | ₹750.00 | −₹112.50 | **₹637.50** |
| 6 | ₹900.00 | −₹135.00 | **₹765.00** |
| 7+ | — | — | rejected: `400 TOO_MANY_SEATS` |

The API exposes these rules in `GET /api/movies/{id}/seats/` under `pricing`, so the frontend never hardcodes them (the optimistic UI estimate mirrors the same formula; the stored booking amounts come from `services.calculate_price`).

### Transactions, row locking, idempotency and cancellation

**Create booking (`services.create_booking`)**

1. Validate the request body (`user_id`, `movie_id`, `seat_ids`, optional `idempotency_key`).
2. If an `Idempotency-Key` is supplied (header wins, body `idempotency_key` is the fallback), look it up. If it already exists: same request fingerprint `(user_id, movie_id, sorted seat ids)` → return the stored booking with `200` and `X-Idempotent-Replay: true`; different fingerprint → `409 IDEMPOTENCY_KEY_REUSED`.
3. Open `transaction.atomic()`:
   - `SELECT … FOR UPDATE` on the `Movie` row (active movies only) — this single lock **serialises all bookings and cancellations for that show**, and because every transaction takes the movie lock first, deadlocks are avoided.
   - Re-check the idempotency key under the lock (a concurrent duplicate may have just committed).
   - Load the user (`404 USER_NOT_FOUND` if missing) and check `showtime > now` (`409 SHOW_ALREADY_STARTED` otherwise).
   - `SELECT … FOR UPDATE` on the requested `Seat` rows, ordered by id. Every id must belong to this movie (`400 INVALID_SEATS`).
   - Query active `BookingSeat` rows for those seats in confirmed bookings. Any hit → `409 SEAT_ALREADY_BOOKED` with `details.unavailable_seats` (e.g. `["B1"]`); the transaction rolls back, so no seat is partially booked.
   - Compute the price on the server and insert `Booking` + `BookingSeat` rows with `active_seat = seat`.
4. Commit. Return `201 Created` with `Location: /api/bookings/{id}/`.
5. Safety net: if an `IntegrityError` still fires (e.g. the same idempotency key raced on two different movies), it is resolved as an idempotent replay/conflict or reported as `409 SEAT_ALREADY_BOOKED`. The `UNIQUE(movie, active_seat)` constraint is the last line of defence against double booking.

**Idempotency semantics**

| Request | Result |
|---|---|
| New key, valid request | `201 Created`, booking created |
| Same key + same user/movie/seats (retry, double click, network retry) | `200 OK`, the **same** booking (no duplicate), `X-Idempotent-Replay: true` |
| Same key + different user/movie/seats | `409 IDEMPOTENCY_KEY_REUSED` |
| No key | Every valid request creates a new booking (subject to seat availability) |
| Key longer than 100 characters | `400 INVALID_IDEMPOTENCY_KEY` |

The frontend generates a key with `crypto.randomUUID()` for each distinct submission attempt (user + selected seats). The key is **kept** if the request fails due to a network/server error so pressing "Try again" cannot create a duplicate; it is discarded when the selection changes or the server reports that seat state changed.

**Cancel booking (`services.cancel_booking`)**

1. In a transaction: find the booking's movie id (`404 BOOKING_NOT_FOUND` if absent), take the `Movie` row lock (same order as create), then lock the `Booking` row.
2. If already `CANCELLED` → `409 BOOKING_ALREADY_CANCELLED` (so two simultaneous cancellations produce exactly one success).
3. Set `active_seat = NULL` on the booking's seat lines (releasing the seats immediately) and update `status = CANCELLED`, `cancelled_at = now`.

**Booking history (`GET /api/users/{id}/bookings/`)** returns all bookings for the user, ordered by newest first (`-created_at, -id`), including cancelled ones with their `cancelled_at`, preserved amounts and seat numbers. Nothing is deleted on cancellation.

---

## API reference

Base URL: `http://127.0.0.1:8000/api` (no trailing slash after `/api`; every endpoint path ends with `/`).

- JSON in, JSON out. Send `Content-Type: application/json` for requests with a body.
- IDs are positive integers. A non-numeric, zero or negative id returns `400 INVALID_ID`.
- All datetimes are ISO-8601 with the `+05:30` offset (Asia/Kolkata); the UI displays them in IST.
- Money amounts are decimal strings with two places (e.g. `"510.00"`), currency `"INR"`.
- There is no authentication/authorisation in this demo (see [Assumptions](#assumptions-limitations--notes)).

### Error envelope

Every error has the same shape:

```json
{
  "error": {
    "code": "SEAT_ALREADY_BOOKED",
    "message": "Seat(s) A1 are already booked for this show. Please choose different seats.",
    "details": { "unavailable_seats": ["A1"] }
  }
}
```

`code` is stable for clients to branch on, `message` is human-readable, and `details` (optional) carries structured context.

### Endpoints

| Method | Path | Description | Success |
|---|---|---|---|
| `GET` | `/api/movies/` | List active movies with showtime, price and live seat counts | `200` |
| `GET` | `/api/movies/{movie_id}/` | One active movie | `200` |
| `GET` | `/api/movies/{movie_id}/seats/` | Seat map (20 seats), `summary` and `pricing` rules for a movie | `200` |
| `GET` | `/api/users/` | List booking profiles | `200` |
| `POST` | `/api/users/` | Create a profile | `201` + `Location` |
| `GET` | `/api/users/{user_id}/` | One profile | `200` |
| `GET` | `/api/users/{user_id}/bookings/` | Full booking history of a user, newest first | `200` |
| `POST` | `/api/bookings/` | Create a booking (optional `Idempotency-Key` header) | `201` (new) / `200` (idempotent replay) + `Location` on 201 |
| `GET` | `/api/bookings/{booking_id}/` | One booking with seats, amounts, status | `200` |
| `POST` | `/api/bookings/{booking_id}/cancel/` | Cancel a confirmed booking and release its seats | `200` |

`GET /api/movies/{id}/`, the `/api/users/` endpoints are supporting endpoints used by the frontend (movie page refresh, profile switcher, admin tooling); the six endpoints required by the brief are all present.

### 1. `GET /api/movies/`

Returns all active movies ordered by showtime. `booked_seats` / `available_seats` are live counts derived from active reservations; `is_booking_open` is `false` once the showtime has passed.

```bash
curl http://127.0.0.1:8000/api/movies/
```

```json
[
  {
    "id": 2,
    "title": "Monsoon Express",
    "slug": "monsoon-express",
    "tagline": "Some journeys are written in rain.",
    "description": "A late-night train to the coast is stopped by a landslide, …",
    "genre": "Thriller",
    "language": "Hindi",
    "duration_minutes": 128,
    "certificate": "UA 13+",
    "rating": "8.4",
    "showtime": "2026-12-27T21:15:00+05:30",
    "screen": "Screen 2",
    "poster": "monsoon-express",
    "is_active": true,
    "total_seats": 20,
    "booked_seats": 2,
    "available_seats": 18,
    "is_booking_open": true,
    "price_per_seat": "150.00"
  }
]
```

### 2. `GET /api/movies/{movie_id}/seats/`

Returns the movie, the 20 seats with their live `status` (`available` or `booked`), a `summary` and the `pricing` rules.

```bash
curl http://127.0.0.1:8000/api/movies/2/seats/
```

```json
{
  "movie": {
    "id": 2,
    "title": "Monsoon Express",
    "showtime": "2026-12-27T21:15:00+05:30",
    "screen": "Screen 2",
    "is_booking_open": true,
    "total_seats": 20,
    "booked_seats": 2,
    "available_seats": 18,
    "price_per_seat": "150.00"
  },
  "seats": [
    { "id": 21, "seat_number": "A1", "row": "A", "number": 1, "status": "available" },
    { "id": 35, "seat_number": "B5", "row": "B", "number": 5, "status": "booked" }
  ],
  "summary": { "total": 20, "available": 18, "booked": 2 },
  "pricing": {
    "price_per_seat": "150.00",
    "currency": "INR",
    "discount_percent": 15,
    "discount_min_seats": 4,
    "max_seats_per_booking": 6
  }
}
```

(The `movie` object carries all fields shown in endpoint 1 and `seats` always lists 20 seats; the examples above are trimmed for readability.)

Errors: `400 INVALID_ID`, `404 MOVIE_NOT_FOUND`.

### 3. `POST /api/bookings/`

Body:

```json
{ "user_id": 1, "movie_id": 2, "seat_ids": [21, 22] }
```

Optional header `Idempotency-Key: <up to 100 chars>` (or `"idempotency_key"` in the body). Only `user_id`, `movie_id`, `seat_ids` (and the fallback key) are read; any client-sent price, discount or status fields are ignored.

```bash
curl -X POST http://127.0.0.1:8000/api/bookings/ \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: booking-attempt-0001" \
  -d '{"user_id": 1, "movie_id": 2, "seat_ids": [21, 22]}'
```

> **Windows PowerShell note:** use `curl.exe` (not the `curl` alias) and escape the double quotes inside the single-quoted JSON with backslashes: `-d '{\"user_id\": 1, \"movie_id\": 2, \"seat_ids\": [21, 22]}'`, or use `Invoke-RestMethod` / Postman. In bash, zsh or Git Bash use the command exactly as shown.

`201 Created` — new booking (header `Location: /api/bookings/4/`):

```json
{
  "id": 4,
  "booking_reference": "CR-22065A05",
  "status": "CONFIRMED",
  "user": {
    "id": 1,
    "full_name": "Aarav Sharma",
    "email": "aarav@example.com",
    "phone": "9876543210",
    "created_at": "2026-12-26T11:13:33.394045+05:30"
  },
  "movie": {
    "id": 2,
    "title": "Monsoon Express",
    "genre": "Thriller",
    "language": "Hindi",
    "duration_minutes": 128,
    "certificate": "UA 13+",
    "rating": "8.4",
    "showtime": "2026-12-27T21:15:00+05:30",
    "screen": "Screen 2",
    "poster": "monsoon-express",
    "is_booking_open": true
  },
  "seats": [
    { "seat_id": 21, "seat_number": "A1", "row": "A", "number": 1, "unit_price": "150.00" },
    { "seat_id": 22, "seat_number": "A2", "row": "A", "number": 2, "unit_price": "150.00" }
  ],
  "seat_numbers": ["A1", "A2"],
  "seat_count": 2,
  "subtotal": "300.00",
  "discount_percent": 0,
  "discount_amount": "0.00",
  "total_amount": "300.00",
  "currency": "INR",
  "created_at": "2026-12-26T12:05:00.000000+05:30",
  "cancelled_at": null
}
```

- 4 seats → `"subtotal": "600.00"`, `"discount_percent": 15`, `"discount_amount": "90.00"`, `"total_amount": "510.00"`.
- 6 seats → `"subtotal": "900.00"`, `"discount_percent": 15`, `"discount_amount": "135.00"`, `"total_amount": "765.00"`.

`200 OK` — replay of an identical request (same `Idempotency-Key` and body) returns **the same booking** with header `X-Idempotent-Replay: true`. No new booking is created.

Possible errors:

| Status | Code | When |
|---|---|---|
| 400 | `REQUIRED`, `INVALID`, `MIN_VALUE`, … | Missing/invalid fields (`user_id`, `movie_id`, `seat_ids`) |
| 400 | `TOO_FEW_SEATS` | `seat_ids` is empty |
| 400 | `TOO_MANY_SEATS` | More than 6 seats |
| 400 | `DUPLICATE_SEATS` | The same seat id appears more than once |
| 400 | `INVALID_SEATS` | A seat id does not exist or belongs to another movie (`details.invalid_seat_ids`) |
| 400 | `INVALID_IDEMPOTENCY_KEY` | `Idempotency-Key` header longer than 100 characters (a body `idempotency_key` that is too long fails validation with `MAX_LENGTH`) |
| 404 | `USER_NOT_FOUND` / `MOVIE_NOT_FOUND` | Unknown user or inactive/unknown movie |
| 409 | `SEAT_ALREADY_BOOKED` | One or more seats are already reserved (`details.unavailable_seats`) |
| 409 | `SHOW_ALREADY_STARTED` | `showtime <= now` (`details.showtime`) |
| 409 | `IDEMPOTENCY_KEY_REUSED` | Same key used with a different user/movie/seats |

Example error bodies:

```json
{"error":{"code":"TOO_MANY_SEATS","message":"You can book a maximum of 6 seats per booking.","details":{"seat_ids":["You can book a maximum of 6 seats per booking."]}}}
```

```json
{"error":{"code":"SEAT_ALREADY_BOOKED","message":"Seat(s) A1 are already booked for this show. Please choose different seats.","details":{"unavailable_seats":["A1"]}}}
```

```json
{"error":{"code":"SHOW_ALREADY_STARTED","message":"Bookings for 'Midnight Archive' are closed because the show has already started (26 Dec 2026 at 08:13 AM IST).","details":{"showtime":"2026-12-26T02:43:33.338726+00:00"}}}
```

### 4. `GET /api/bookings/{booking_id}/`

Returns the same booking shape as above. Cancelled bookings keep their seats, amounts and `booking_reference`, with `"status": "CANCELLED"` and a non-null `cancelled_at`.

Errors: `400 INVALID_ID` (e.g. `/api/bookings/abc/`), `404 BOOKING_NOT_FOUND` (e.g. `/api/bookings/999999/`).

### 5. `POST /api/bookings/{booking_id}/cancel/`

No request body required.

```bash
curl -X POST http://127.0.0.1:8000/api/bookings/4/cancel/
```

`200 OK` with the updated booking:

```json
{
  "id": 4,
  "booking_reference": "CR-22065A05",
  "status": "CANCELLED",
  "seat_count": 2,
  "subtotal": "300.00",
  "discount_percent": 0,
  "discount_amount": "0.00",
  "total_amount": "300.00",
  "currency": "INR",
  "cancelled_at": "2026-12-26T12:10:00.000000+05:30",
  "…": "user, movie and seats as before"
}
```

The seats appear as `available` in the seat map immediately afterwards and can be booked again in a new booking. The cancelled booking remains in the user's history.

Errors: `400 INVALID_ID`, `404 BOOKING_NOT_FOUND`, `409 BOOKING_ALREADY_CANCELLED`:

```json
{"error":{"code":"BOOKING_ALREADY_CANCELLED","message":"Booking CR-22065A05 is already cancelled. Its seats were already released."}}
```

### 6. `GET /api/users/{user_id}/bookings/`

Returns a JSON array of all bookings made by the user, newest first, including confirmed and cancelled ones (empty array if the user exists but has no bookings). Each element has the full booking shape shown above.

Errors: `400 INVALID_ID`, `404 USER_NOT_FOUND`.

### Supporting endpoints

- **`GET /api/users/`** → array of profiles `{id, full_name, email, phone, created_at}`.
- **`POST /api/users/`** → create a profile. Body `{"full_name": "…", "email": "…", "phone": "…"}` (phone optional). Returns `201` with `Location: /api/users/{id}/`. Validation: full name at least 2 characters, valid email, unique email (`400 EMAIL_ALREADY_EXISTS` from validation; `409 EMAIL_ALREADY_EXISTS` in the rare concurrent-insert race), phone 7–20 characters of digits/`+`/`-`/spaces if given.
- **`GET /api/users/{user_id}/`** → one profile (`400 INVALID_ID`, `404 USER_NOT_FOUND`).
- **Unknown API route** → `404` with `{"error": {"code": "NOT_FOUND", "message": "The API endpoint '…' does not exist. Check the URL and use a trailing slash."}}`.
- **Wrong HTTP method** on a known route (e.g. `DELETE /api/bookings/1/`) → `405` with `{"error": {"code": "METHOD_NOT_ALLOWED", "message": "HTTP method DELETE is not allowed on this endpoint."}}`.
- **Malformed JSON** → `400` with `{"error": {"code": "INVALID_JSON", "message": "Request body is not valid JSON."}}`.
- **Unsupported Content-Type** (e.g. `text/plain`) → `415` with `{"error": {"code": "UNSUPPORTED_MEDIA_TYPE", "message": "Content-Type must be application/json."}}`.

### Error code reference

| HTTP | Code | Meaning |
|---|---|---|
| 400 | `INVALID_ID` | Path id is not a positive integer |
| 400 | `REQUIRED` / `INVALID` / `MIN_VALUE` / `MAX_LENGTH` | Request body field validation failed (upper-cased DRF codes; `details` has the field errors) |
| 400 | `TOO_FEW_SEATS` | No seats selected |
| 400 | `TOO_MANY_SEATS` | More than 6 seats selected |
| 400 | `DUPLICATE_SEATS` | Repeated seat id in one request |
| 400 | `INVALID_SEATS` | Seat id does not exist or belongs to another movie |
| 400 | `INVALID_IDEMPOTENCY_KEY` | Idempotency-Key header longer than 100 characters |
| 400 | `INVALID_JSON` | Body is not valid JSON |
| 400 / 409 | `EMAIL_ALREADY_EXISTS` | Email already registered (400 validation, 409 race) |
| 404 | `MOVIE_NOT_FOUND` | Movie id unknown or inactive |
| 404 | `USER_NOT_FOUND` | User id unknown |
| 404 | `BOOKING_NOT_FOUND` | Booking id unknown |
| 404 | `NOT_FOUND` | Unknown `/api/...` route |
| 405 | `METHOD_NOT_ALLOWED` | HTTP method not supported by the endpoint |
| 409 | `SEAT_ALREADY_BOOKED` | Seat(s) already reserved for this show |
| 409 | `SHOW_ALREADY_STARTED` | Showtime has passed |
| 409 | `BOOKING_ALREADY_CANCELLED` | Booking was already cancelled |
| 409 | `IDEMPOTENCY_KEY_REUSED` | Key reused for a different request |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Request body sent with an unsupported Content-Type (e.g. `text/plain`) |

---

## Frontend overview

Routes (React Router):

| Route | Page |
|---|---|
| `/` | Home: hero + showtimes grid |
| `/movies/:movieId` | Movie detail, seat map, review & confirm |
| `/bookings/:bookingId` | E-ticket, confirmation banner (`?new=1`), cancel action |
| `/bookings` | My bookings history with All / Confirmed / Cancelled tabs |
| `*` | Not found |

- **API client** (`frontend/src/api.js`): `fetch` wrapper that parses the JSON error envelope into an `Error` with `.code`, `.status` and `.details`; base URL is `/api` so the Vite dev proxy (and any same-origin deployment) forwards to Django.
- **Seat map** (`components/SeatMap.jsx`): shows seats as rounded seat icons with a gap between seat 5 and seat 6, an SVG screen, accessible buttons (`aria-pressed`, descriptive `aria-label`s) and keyboard focus styles.
- **Posters** (`components/Poster.jsx`): each seeded movie has its own procedurally drawn SVG poster theme (7 themes plus a default); no external image URLs are used, so the UI works completely offline.
- **Formatting** (`utils/format.js`): IST date/time via `Intl.DateTimeFormat` with `timeZone: 'Asia/Kolkata'`, Indian-style ₹ formatting and the shared `calculatePrice` helper for the live estimate.
- **State**: profile list and the active profile live in `App.jsx`; the selected profile id is stored under `localStorage['cinereserve.profileId']`. Ticket pages always fetch fresh data from the API, so status badges never go stale.

---

## Setup & running

### Prerequisites

- **Windows PowerShell** (the helper scripts are PowerShell; all application code is cross-platform).
- **Python 3.13** — the project virtual environment is at `.venv\` (`.venv\Scripts\python.exe`, Python 3.13.17).
- **Node.js 20+ / npm** — verified with Node 26.13.1 and npm 11.20.0.
- **MySQL 8.4 server binaries** — verified with MySQL 8.4.9 at `C:\Program Files\MySQL\MySQL Server 8.4\bin`. If yours are elsewhere, pass `-MySqlBase 'C:\path\to\MySQL Server 8.4'` to `scripts\start_mysql.ps1`.
- No global MySQL Windows service is required: the project runs its own MySQL instance from `mysql-data\` on `127.0.0.1:3306`.

### One-time setup (from a fresh checkout)

```powershell
# 1. From the project root: create the Python virtual environment and install backend dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. Start the project-local MySQL 8.4 server (initialises mysql-data\ on first run)
powershell -ExecutionPolicy Bypass -File scripts\start_mysql.ps1

# 3. Create the database, application user and grants
Get-Content database\setup.sql -Raw | & 'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe' --no-defaults -u root -h 127.0.0.1 -P 3306
#    (cmd.exe equivalent: "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" --no-defaults -u root -h 127.0.0.1 -P 3306 < database\setup.sql)

# 4. Backend configuration, schema and demo data
Copy-Item backend\.env.example backend\.env      # already present in this workspace
Set-Location backend
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_data
Set-Location ..

# 5. Frontend dependencies
Set-Location frontend
npm install
Set-Location ..
```

> In this workspace steps 1–5 are already done: `.venv`, `backend\.env`, the migrated/seeded database and `frontend\node_modules` exist, and MySQL is running.

### Everyday run (three terminals)

```powershell
# Terminal 1 — MySQL (or check that it is up; safe to run repeatedly)
powershell -ExecutionPolicy Bypass -File scripts\start_mysql.ps1

# Terminal 2 — Django API on http://127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts\run_backend.ps1
#   (equivalent manual commands:)
#   Set-Location backend
#   ..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000

# Terminal 3 — React frontend on http://127.0.0.1:5173 (or http://localhost:5173)
powershell -ExecutionPolicy Bypass -File scripts\run_frontend.ps1
#   (equivalent manual commands:)
#   Set-Location frontend
#   npm run dev
```

Open **http://localhost:5173** (or http://127.0.0.1:5173) in a browser.

- `scripts\run_backend.ps1` applies migrations, runs the idempotent `seed_data`, then starts `runserver`; optional switches: `-NoReload`, `-SkipMigrate`, `-SkipSeed`, `-Port 8001`.
- `scripts\run_frontend.ps1` runs `npm install` if `node_modules` is missing, then `npm run dev -- --host 127.0.0.1 --port 5173`; optional `-Port 5174 -BypassLock` (Vite 8 only allows one dev server per project at a time; `-BypassLock` lets a second one start on another port).
- Vite proxies `/api/*` to `http://127.0.0.1:8000`, so the browser only talks to one origin. Direct cross-origin calls from `http://localhost:5173` / `http://127.0.0.1:5173` are also allowed via `django-cors-headers`.
- When you are done: `powershell -ExecutionPolicy Bypass -File scripts\stop_mysql.ps1` stops MySQL.

### Useful management commands

Run from `backend\` with `..\.venv\Scripts\python.exe`:

| Command | Purpose |
|---|---|
| `manage.py migrate` | Create/upgrade the database schema |
| `manage.py seed_data` | Idempotently add the 7 demo movies (+ 20 seats each) and 4 demo profiles; never touches existing bookings |
| `manage.py seed_data --refresh-showtimes` | Also reset the seeded showtimes relative to **now**: 6 upcoming shows (tomorrow to +3 days IST) and the past *Midnight Archive* show (now − 3 hours). Use this if the demo DB has been sitting for days, so "past show" and "upcoming show" checks remain meaningful |
| `manage.py createsuperuser` | Optional Django admin login at http://127.0.0.1:8000/admin/ (movies, seats, users, bookings are registered) |
| `manage.py test cinema` | Run the backend test suite against MySQL |

### Environment variables (`backend\.env`)

| Variable | Default in `.env.example` | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | `change-me-in-production` | Change for any real deployment |
| `DJANGO_DEBUG` | `True` | `False` hides debug output |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Comma-separated |
| `DB_NAME` | `cinereserve` | |
| `DB_USER` / `DB_PASSWORD` | `cinereserve` / `cinereserve123` | Matches `database/setup.sql` |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `3306` | |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated |

Time zone: `TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True`. Tests use the separate database `test_cinereserve` (created and dropped by Django's test runner; `setup.sql` grants privileges on it).

---

## Testing

### 1. Django test suite — 47 tests

```powershell
Set-Location backend
..\.venv\Scripts\python.exe manage.py test cinema -v 2
```

MySQL must be running (`scripts\start_mysql.ps1`). The suite uses Django's test database `test_cinereserve` and does not touch your demo data. Last run: **47 tests, OK**.

Coverage by class:

| Class | What it verifies |
|---|---|
| `ModelTests` | New movie gets exactly 20 unique seats; DB rejects duplicate seat numbers in one movie but allows the same number in another movie; unique emails; pricing rules (1/3/4/5/6 seats) |
| `MovieAPITests` | `GET /api/movies/` live availability and pricing; availability reflects bookings and cancellations; `GET /api/movies/{id}/`; inactive movies hidden; seat map lists 20 seats A1–A10/B1–B10 with summary and pricing metadata |
| `BookingCreateTests` | 2 seats = ₹300; 3 seats = ₹450; **4 seats → ₹510 (15% off)**; 5 seats = ₹637.50; **6 seats = ₹765**; remaining seats bookable in separate bookings; client cannot override price/status; **7 seats → 400**; 0 seats → 400; duplicate seat ids → 400; missing/malformed fields → 400; unknown user/movie → 404; seat from another movie → 400; **already reserved seat → 409 with no partial booking**; **past showtime → 409**; **idempotent replay → 200 same booking**; key from body; key reused with different payload → 409; overlength key → 400 |
| `CancellationTests` | Cancel releases seats and keeps history; **repeated cancel → 409**; invalid/unknown booking ids (400/404); history newest-first incl. CANCELLED |
| `UserAndErrorResponseTests` | User create/list, duplicate email, validation errors; user bookings 404 and empty history; unknown endpoint → JSON 404; wrong method → JSON 405; malformed JSON → 400 |
| `BookingSeatConstraintTests` | Database itself blocks two active reservations for the same seat; cancelling and rebooking works |
| `ConcurrencyTests` (real threads, `TransactionTestCase`) | **Two concurrent users racing for the same seat → exactly one winner**; concurrent bookings for different seats all succeed; **concurrent duplicate submissions (same idempotency key) create only one booking**; same key concurrently for different seats → one wins, other 409; **concurrent cancellations succeed only once**; cancel then immediate rebook of the same seat succeeds |

### 2. Concurrency smoke check against the live server

With MySQL and the backend running:

```powershell
.\.venv\Scripts\python.exe scripts\concurrency_check.py --threads 8
```

Uses only the Python standard library. It picks an upcoming show with free seats and runs three races through the real HTTP API: (1) 8 guests booking the same seat → exactly one `201`, seven `409 SEAT_ALREADY_BOOKED`; (2) 8 identical requests with the same `Idempotency-Key` → one `201`, seven `200` replays of the same booking id; (3) 8 simultaneous cancellations → one `200`, seven `409 BOOKING_ALREADY_CANCELLED`. It cancels every booking it creates, so the seats are free again afterwards; the cancelled bookings remain in the user's history as normal records.

### 3. Postman collection

Import [`postman/CineReserve.postman_collection.json`](postman/CineReserve.postman_collection.json) into Postman (or run it with Newman). Collection variables include `base_url = http://127.0.0.1:8000/api`; all ids are discovered at runtime, so nothing is tied to a particular database state.

Run the whole collection **in order** with the Collection Runner. It contains **5 folders, 48 requests and 121 assertions**:

1. **Users** — list (captures `user_id` and `rival_user_id`), create a profile with a unique GUID email, duplicate email → 400 `EMAIL_ALREADY_EXISTS`, fetch the created user, non-numeric id → 400.
2. **Movies & Seats** — list (captures an upcoming `movie_id` with free seats and the past `past_movie_id`), movie detail, seat map (captures the currently available seat ids into `s1..s20`), past-show seat map, unknown movie → 404, non-numeric id → 400, unknown route → JSON 404.
3. **Bookings** — 2 seats ₹300, get booking, user history contains it, **4 seats ₹510**, **6 seats ₹765** (with sorting check), 7 seats → 400, empty seats → 400, duplicate seats → 400, non-existent seat → 400, rival books seat `s15`, booking `s15` again → 409 (and the free seat in the same request is not booked), **idempotent first submission 201 + replay 200 with same id**, same key different payload → 409, past show → 409 `SHOW_ALREADY_STARTED`, unknown user → 404, client-sent price ignored (₹150 charged, CONFIRMED), `abc` → 400 `INVALID_ID`, `999999` → 404, malformed JSON → 400, `DELETE` → 405.
4. **Cancellation** — seat map shows `s1..s16` booked, cancel the 4-seat booking, repeated cancel → 409, cancelled seats released while others stay booked, rebook two released seats, cancel the rebooking, cancel unknown booking → 404, history keeps CANCELLED and CONFIRMED bookings without duplicates.
5. **Cleanup** — cancels every remaining booking created by the run (`basic`, `max`, `idem`, rival, tamper), verifies seats `s1..s16` are available again and that all bookings created by the run are kept as CANCELLED in history. This makes the collection **re-runnable immediately** (verified: two consecutive runs, 48 requests / 121 assertions each, 0 failures).

Notes: each run creates one `Postman Tester` profile with a unique `postman-<guid>@example.com` email and several CANCELLED bookings in the history of `user_id` (by design, so history is exercised). The collection needs an upcoming show with at least 16 free seats and a seeded past show; if the DB has been sitting for days run `manage.py seed_data --refresh-showtimes` first.

Optional command-line run with Newman (not a project dependency; install with `npm install -g newman` or `npx`):

```powershell
newman run postman\CineReserve.postman_collection.json
```

### 4. Frontend production build

```powershell
Set-Location frontend
npm run build      # vite build → dist\
npm run preview    # serves dist\ on http://localhost:4173 (API proxy is dev-only; deploy dist\ with /api on the same origin)
```

Last build: succeeds (Vite 8.4.6, 39 modules transformed, no warnings/errors).

### 5. Manual end-to-end walkthrough

1. Open http://localhost:5173, pick a show, select 4 seats → total shows **₹510** with a ₹90 discount; select 6 → **₹765**; try a 7th → warning.
2. Confirm → e-ticket page with reference `CR-…`; the same seats now appear booked on the seat map and availability drops.
3. "My bookings" lists the ticket; open it and cancel → status CANCELLED, notice shown, seats available again.
4. Switch the profile (top right) to **Diya Patel** and open a show → her history is separate.
5. Open the past show *Midnight Archive* (`/movies/7`) → booking closed, seats disabled.
6. Conflict demo: in one browser tab select a seat and stop at the review step; from another profile (or `curl`) book that seat; confirm in the first tab → `409` alert, seat map refreshed, seat shown as booked.
7. Past show API check: `curl -X POST http://127.0.0.1:8000/api/bookings/ -H "Content-Type: application/json" -d '{"user_id":1,"movie_id":7,"seat_ids":[121]}'` → `409 SHOW_ALREADY_STARTED` (in the seeded database the seats of movie 7 have ids 121–140; read any id from `GET /api/movies/7/seats/`). On PowerShell use the `curl.exe` quoting shown in the note above.

---

## Assumptions, limitations & notes

- **No authentication or payment.** The brief defines no login requirement and the API is a demo, so there are no user passwords or tokens and no payment gateway. The acting user is chosen in the frontend's booking-profile switcher (`GET /api/users/`, `POST /api/users/`); the API trusts the `user_id` sent by the client. Adding real authentication is the first step before exposing this publicly. Django admin (staff login) is separate and does not expose the cinema API.
- **A "movie" row is one screening (movie + showtime).** Each showtime has its own 20-seat auditorium, so the same film could be scheduled at multiple times as separate rows. The 7 seeded titles use 7 different films.
- **Seat layout is fixed:** rows A and B, 10 seats each, auto-created by a `post_save` signal on `Movie`; there is no seat-category pricing (flat ₹150 per seat).
- **Discount applies to the whole booking:** exactly 4, 5 or 6 seats gets 15% off the subtotal; 1–3 seats get none. Discount is computed on the backend; the frontend estimate uses the same formula sent in `pricing`.
- **Showtime and timezone:** all times are stored in UTC and presented in IST (`Asia/Kolkata`). Booking is rejected when `showtime <= now`; cancellation of an already-started show's booking is still allowed by the API (the UI only offers cancel on confirmed tickets).
- **Seed data is demo content:** 7 invented films with SVG poster themes and 4 profiles (Aarav Sharma, Diya Patel, Rohan Mehta, Meera Nair). `seed_data` is idempotent and never deletes bookings; `--refresh-showtimes` moves showtimes relative to the current time.
- **No external assets / CDNs:** fonts are bundled via `@fontsource` packages and posters are inline SVG, so the app renders fully offline.
- **Idempotency keys are optional:** clients that omit the header get plain create semantics. Replays return `200` (not `201`) with `X-Idempotent-Replay: true` so clients can tell them apart. Keys are never expired in this demo.
- **MySQL project-local data directory must not start with a dot** (e.g. `mysql-data`, not `.mysql-data`): MySQL skips dot-prefixed directories when resolving `--datadir`, which breaks startup. The helper scripts already account for this and pass `--no-defaults --basedir=… --datadir=…\mysql-data --port=3306 --bind-address=127.0.0.1 --mysqlx=0`.
- **Not deployed:** the project runs locally (Vite dev server + Django dev server + local MySQL). For production you would serve the built `frontend/dist` from a static host, run Django under a WSGI/ASGI server with `DEBUG=False` and a real `SECRET_KEY`, and restrict CORS/allowed hosts.

---

## Demo data & resetting

The database in this workspace is seeded and contains demo bookings so the screenshots match live data:

- **Movies:** 1 *Neon Horizon* (tomorrow 6:30 PM IST), 2 *Monsoon Express* (tomorrow 9:15 PM), 3 *Silent Orbit* (+2 days 7:00 PM), 4 *The Last Frame* (+2 days 9:45 PM), 5 *Paper Moons* (+3 days 5:45 PM), 6 *Aurora Falling* (+3 days 8:30 PM) — all open; 7 *Midnight Archive* (now − 3 h at seeding time) — closed/past.
- **Profiles:** 1 Aarav Sharma, 2 Diya Patel, 3 Rohan Mehta, 4 Meera Nair.
- **Bookings:** 1 Aarav, Neon Horizon A1–A4, ₹510, CANCELLED; 2 Aarav, Neon Horizon A1–A4, ₹510, CONFIRMED (`CR-79BAEBF1`); 3 Aarav, Monsoon Express B5–B6, ₹300, CONFIRMED (`CR-22065A05`). Neon Horizon therefore has 16 free seats and Monsoon Express 18.

Showtimes are relative to when `seed_data` was last run. If the seeded upcoming shows have drifted into the past (for example you open the project days later), refresh them:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe manage.py seed_data --refresh-showtimes
```

Optional clean-ups (run from `backend\`):

```powershell
# Remove test bookings created by Postman runs and their throw-away profiles (keeps the 4 demo profiles):
..\.venv\Scripts\python.exe manage.py shell -c "from cinema.models import Booking, User; Booking.objects.all().delete(); User.objects.filter(email__startswith='postman-').delete()"

# Or start the application database completely fresh (destructive; then migrate + seed again):
#   mysql --no-defaults -u root -h 127.0.0.1 -P 3306 -e "DROP DATABASE cinereserve;"
#   Get-Content database\setup.sql -Raw | mysql --no-defaults -u root -h 127.0.0.1 -P 3306
#   ..\.venv\Scripts\python.exe manage.py migrate
#   ..\.venv\Scripts\python.exe manage.py seed_data
```

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `run_backend.ps1` fails during migrate with a connection error | MySQL is not running. Run `scripts\start_mysql.ps1` and check `mysql-data\stderr.log` if it fails. |
| `mysqld` exits immediately or complains about the data directory | `--datadir` must point to a non-dot-prefixed directory (`mysql-data`). Also make sure no other MySQL instance is already listening on port 3306. |
| `mysql` client prints a warning but the SQL ran | The Windows MySQL client sometimes writes a warning to stderr (e.g. about the password); the pipeline still succeeds. Check for the `cinereserve` row in the output and no `ERROR` lines. |
| Backend tests error with "Access denied … test_cinereserve" | Re-run `database\setup.sql` so the `cinereserve` user gets privileges on `test_cinereserve` too. MySQL must be running. |
| `OperationalError: (2006, …)` / `(2013, …)` under concurrency | The local MySQL has a small default connection limit; the test-suite and script use a handful of connections. Restart MySQL via the stop/start scripts if it was killed abruptly. |
| Login fails with `cryptography` / `caching_sha2_password` error | `cryptography` must be installed in `.venv` (it is in `requirements.txt`); reinstall requirements. |
| Frontend shows "The box office is offline" | The Django API is not reachable at `/api`. Start it with `scripts\run_backend.ps1` and retry; check `backend\.env` DB settings. |
| Port 8000 or 5173 already in use | Stop the process using it, or start the backend with `-Port 8001` (and update the proxy target in `frontend/vite.config.js`), or the frontend with `scripts\run_frontend.ps1 -Port 5174 -BypassLock`. Vite 8 refuses to start a second dev server for the same project ("Found another Vite dev process for this project at http://127.0.0.1:5173/") unless `--bypass-lock` / `-BypassLock` is passed. |
| Postman "An upcoming show exists" or "At least 16 seats are free" fails | All upcoming shows are past, or another user holds seats on the chosen show. Run `manage.py seed_data --refresh-showtimes`, and free seats by cancelling bookings (`concurrency_check.py` and the Postman cleanup folder release what they book). |
| Past-show tests fail with "show has already started" assertions or Postman `SHOW_ALREADY_STARTED` gets 201 | The seeded shows aged; run `manage.py seed_data --refresh-showtimes` to restore the upcoming + past demo schedule. |
| `npm run build` works but `npm run preview` cannot reach `/api` | The Vite proxy is only configured for `npm run dev`. Use the dev server for local testing, or serve `dist` behind the same origin/reverse proxy as Django. |

---

## Requirement checklist

| Requirement | Where it is delivered |
|---|---|
| Models: Movies, Users, Seats, Bookings, BookingSeats with FKs, constraints, indexes | `backend/cinema/models.py`, migration `0001_initial.py` |
| Exactly 20 unique seats per movie | `Seat` + post-save signal + `uniq_seat_number_per_movie` / `uniq_seat_position_per_movie` + seed self-heal; tested in `ModelTests` and `MovieAPITests` |
| Booking date, user info, seats, total, status CONFIRMED/CANCELLED | `Booking` / `BookingSeat` + `BookingSerializer` (`created_at`, nested `user`, `seats`, `total_amount`, `status`, `cancelled_at`) |
| `GET /api/movies/` | `views.movie_list` |
| `GET /api/movies/{id}/seats/` | `views.movie_seats` |
| `POST /api/bookings/` | `views.booking_create` → `services.create_booking` |
| `GET /api/bookings/{booking_id}/` | `views.booking_detail` |
| `POST /api/bookings/{booking_id}/cancel/` | `views.booking_cancel` → `services.cancel_booking` |
| `GET /api/users/{user_id}/bookings/` | `views.user_bookings` → `services.get_user_bookings` |
| Correct methods, status codes, validation, meaningful errors | DRF views + serializers + `exceptions.py` (uniform envelope, JSON 404/405/400) |
| Responsive polished dark cinema frontend; movie selection, movie info + showtime, seat layout with available/selected/booked, multi-select, dynamic price, confirmation page, booking history | `frontend/src/pages/*`, `components/*`, `styles/*` (see screenshots) |
| ₹150/seat, 15% discount for 4+, max 6, reject reserved seats, cancellation releases seats, reject bookings after showtime, backend-computed prices | `constants.py`, `services.py`; 47 backend tests + Postman assertions |
| Atomic transactions, row locking, unique constraints, one winner for the same seat | `services.create_booking` / `cancel_booking`, `uniq_active_seat_per_movie`, `uniq_seat_per_booking`; `ConcurrencyTests`, `scripts/concurrency_check.py` |
| Idempotency key | `Booking.idempotency_key` + `request_fingerprint`, `Idempotency-Key` header / body fallback, `X-Idempotent-Replay`; frontend uses `crypto.randomUUID()` per submission attempt |
| Repeated cancellation rejected | `409 BOOKING_ALREADY_CANCELLED` |
| Accurate history after cancellation | Cancelled bookings and seat lines are kept (`active_seat = NULL`), history returns newest first with all statuses |
| MySQL setup SQL | `database/setup.sql` |
| Postman collection | `postman/CineReserve.postman_collection.json` (48 requests, 121 assertions) |
| README with install/run instructions | this file |
| `screenshots/` | 14 JPEGs + `screenshots/README.md` |
| Tests: successful booking, 4-seat discount, 6 seats, reject 7 seats, already reserved seats, cancel, repeated cancel, invalid booking ID, past showtime, duplicate submission, concurrent conflicts | `backend/cinema/tests.py` (47 tests, all passing) + Postman collection + `scripts/concurrency_check.py` |

---

## Final status

- **Completed:** everything listed in the checklist above. Backend test suite: 47/47 passing. Postman collection: 48 requests / 121 assertions passing (verified with Newman on two consecutive runs). Concurrency script: all checks passing with 8 parallel threads. Frontend production build: succeeds. Live UI verified end-to-end in a browser (booking, 4-seat discount, 6-seat cap, conflict refresh, cancellation, history, profile switch, past show).
- **Remaining issues:** no known functional defects. Intentional scope limits: no authentication/accounts or payments, flat seat pricing, seats fixed at 2 × 10, demo seed data left in the database (see [Assumptions](#assumptions-limitations--notes)).
