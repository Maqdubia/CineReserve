#!/usr/bin/env python
"""Concurrency smoke check for a running CineReserve API.

Verifies the race-condition guarantees end-to-end against the real MySQL row locks:

  1. Booking race   - N guests try to book the SAME seat at the same moment:
                      exactly one gets 201, everyone else gets 409 SEAT_ALREADY_BOOKED.
  2. Double-submit  - N identical requests with the SAME Idempotency-Key race:
                      exactly one 201, the rest 200 replays of the SAME booking id.
  3. Cancel race    - N cancel requests for the SAME booking race:
                      exactly one 200, the rest 409 BOOKING_ALREADY_CANCELLED.

Every booking created by the check is cancelled before the script exits, so the
seat chart is left as it was found. Uses only the Python standard library.

Requirements: MySQL + the Django API running (scripts\\run_backend.ps1), seed data
present, and an upcoming show with at least 3 free seats.

Usage (from the project root):
    .venv\\Scripts\\python.exe scripts\\concurrency_check.py
    .venv\\Scripts\\python.exe scripts\\concurrency_check.py --threads 10
    .venv\\Scripts\\python.exe scripts\\concurrency_check.py --base-url http://127.0.0.1:8000/api
"""
import argparse
import json
import sys
import threading
import urllib.error
import urllib.request
import uuid
from collections import Counter


def call_api(base_url, method, path, payload=None, headers=None, timeout=30):
    """Minimal JSON HTTP client: returns {'status', 'headers', 'body'} for any response."""
    url = f"{base_url.rstrip('/')}{path}"
    data = None
    request_headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    if headers:
        request_headers.update(headers)

    request = urllib.request.Request(url, data=data, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return {
                "status": response.status,
                "headers": dict(response.headers),
                "body": json.loads(raw) if raw else None,
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        return {"status": exc.code, "headers": dict(exc.headers), "body": body}


def header(response, name):
    for key, value in response["headers"].items():
        if key.lower() == name.lower():
            return value
    return None


def error_code(response):
    body = response.get("body")
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        return body["error"].get("code")
    return None


def run_race(count, action):
    """Run `action(index)` in `count` threads that start at the same instant."""
    barrier = threading.Barrier(count)
    results = [None] * count

    def worker(index):
        try:
            barrier.wait(timeout=15)
            results[index] = action(index)
        except Exception as exc:  # report transport failures as failed results
            results[index] = {"status": "error", "headers": {}, "body": repr(exc)}

    threads = [
        threading.Thread(target=worker, args=(index,), daemon=True) for index in range(count)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=90)
    return results


def main():
    parser = argparse.ArgumentParser(description="Race-condition checks for the CineReserve API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/api")
    parser.add_argument("--threads", type=int, default=8, help="parallel requests per race (default 8)")
    args = parser.parse_args()
    if args.threads < 2:
        parser.error("--threads must be at least 2")

    base = args.base_url.rstrip("/")
    count = args.threads
    failures = []

    def check(condition, label, detail=""):
        print(f"  [{'PASS' if condition else 'FAIL'}] {label}" + (f" ({detail})" if detail else ""))
        if not condition:
            failures.append(label)

    # ------------------------------------------------------------------ discovery
    movies_response = call_api(base, "GET", "/movies/")
    if movies_response["status"] != 200 or not isinstance(movies_response["body"], list):
        print(f"Could not reach the API at {base}. Start it with scripts\\run_backend.ps1 first.")
        return 2
    open_movies = [
        movie
        for movie in movies_response["body"]
        if movie.get("is_booking_open") and movie.get("available_seats", 0) >= 3
    ]
    if not open_movies:
        print("No upcoming show with at least 3 free seats was found.")
        print("Refresh the demo showtimes and free some seats first:")
        print("    cd backend && ..\\.venv\\Scripts\\python.exe manage.py seed_data --refresh-showtimes")
        return 2
    movie = max(open_movies, key=lambda item: item["available_seats"])
    movie_id = movie["id"]

    users_response = call_api(base, "GET", "/users/")
    if users_response["status"] != 200 or len(users_response["body"]) < 2:
        print("At least two user profiles are required. Run: python manage.py seed_data")
        return 2
    users = users_response["body"]

    seats_response = call_api(base, "GET", f"/movies/{movie_id}/seats/")
    seats = [seat for seat in seats_response["body"]["seats"] if seat["status"] == "available"]
    if len(seats) < 3:
        print("The selected show has fewer than 3 free seats left. Try again after freeing seats.")
        return 2

    def seat_status(seat_id):
        response = call_api(base, "GET", f"/movies/{movie_id}/seats/")
        for seat in response["body"]["seats"]:
            if seat["id"] == seat_id:
                return seat["status"]
        return None

    print(
        f"Target: movie #{movie_id} '{movie['title']}' ({len(seats)} free seats), "
        f"{count} parallel requests per race, API {base}\n"
    )

    # ------------------------------------------------------------------ 1. booking race
    print("1) Booking race: every guest tries to reserve the same seat at the same moment")
    race_seat = seats[0]

    def book(index):
        user = users[index % len(users)]
        return call_api(
            base,
            "POST",
            "/bookings/",
            {"user_id": user["id"], "movie_id": movie_id, "seat_ids": [race_seat["id"]]},
        )

    results = run_race(count, book)
    statuses = Counter(result["status"] for result in results)
    winners = [result for result in results if result["status"] == 201]
    rejected = [result for result in results if error_code(result) == "SEAT_ALREADY_BOOKED"]
    check(statuses.get(201, 0) == 1, "exactly one request wins the seat (201)", f"statuses={dict(statuses)}")
    check(
        statuses.get(409, 0) == count - 1 and len(rejected) == count - 1,
        "every other request is rejected with 409 SEAT_ALREADY_BOOKED",
        f"statuses={dict(statuses)}",
    )
    winner_id = winners[0]["body"]["id"] if winners else None
    if winner_id:
        check(
            seat_status(race_seat["id"]) == "booked",
            f"seat {race_seat['seat_number']} is marked booked on the live seat map",
        )
        cleanup = call_api(base, "POST", f"/bookings/{winner_id}/cancel/")
        check(
            cleanup["status"] == 200
            and seat_status(race_seat["id"]) == "available",
            f"winner booking cancelled; seat {race_seat['seat_number']} is available again",
        )
    else:
        check(False, "winner booking id is present in the 201 response")

    # ------------------------------------------------------------------ 2. double-submit race
    print("\n2) Double-submit race: identical requests with the same Idempotency-Key")
    idem_seat = seats[1]
    idem_key = f"race-{uuid.uuid4().hex}"
    idem_payload = {
        "user_id": users[0]["id"],
        "movie_id": movie_id,
        "seat_ids": [idem_seat["id"]],
    }

    def submit(_index):
        return call_api(
            base,
            "POST",
            "/bookings/",
            idem_payload,
            headers={"Idempotency-Key": idem_key},
        )

    results = run_race(count, submit)
    statuses = Counter(result["status"] for result in results)
    replays = [
        result
        for result in results
        if result["status"] == 200 and header(result, "X-Idempotent-Replay") == "true"
    ]
    booking_ids = {
        result["body"]["id"]
        for result in results
        if result["status"] in (200, 201) and isinstance(result["body"], dict)
    }
    check(statuses.get(201, 0) == 1, "exactly one request creates the booking (201)", f"statuses={dict(statuses)}")
    check(
        statuses.get(200, 0) == count - 1 and len(replays) == count - 1,
        "all other requests replay it (200 + X-Idempotent-Replay: true)",
        f"statuses={dict(statuses)}",
    )
    check(len(booking_ids) == 1, "every response carries the same booking id", f"ids={sorted(booking_ids)}")
    idem_booking_id = next(iter(booking_ids)) if len(booking_ids) == 1 else None
    if idem_booking_id:
        check(
            seat_status(idem_seat["id"]) == "booked",
            f"seat {idem_seat['seat_number']} is booked exactly once",
        )
        cleanup = call_api(base, "POST", f"/bookings/{idem_booking_id}/cancel/")
        check(
            cleanup["status"] == 200
            and seat_status(idem_seat["id"]) == "available",
            f"replayed booking cancelled; seat {idem_seat['seat_number']} is available again",
        )
    else:
        check(False, "all successful responses share one booking id")

    # ------------------------------------------------------------------ 3. cancel race
    print("\n3) Cancel race: simultaneous cancellation requests for the same booking")
    cancel_seat = seats[2]
    setup = call_api(
        base,
        "POST",
        "/bookings/",
        {"user_id": users[0]["id"], "movie_id": movie_id, "seat_ids": [cancel_seat["id"]]},
    )
    if setup["status"] != 201:
        check(False, f"setup booking for seat {cancel_seat['seat_number']}", f"status={setup['status']}")
    else:
        cancel_booking_id = setup["body"]["id"]

        def cancel(_index):
            return call_api(base, "POST", f"/bookings/{cancel_booking_id}/cancel/")

        results = run_race(count, cancel)
        statuses = Counter(result["status"] for result in results)
        wins = [
            result
            for result in results
            if result["status"] == 200
            and isinstance(result["body"], dict)
            and result["body"].get("status") == "CANCELLED"
        ]
        already = [
            result for result in results if error_code(result) == "BOOKING_ALREADY_CANCELLED"
        ]
        check(
            len(wins) == 1 and statuses.get(200, 0) == 1,
            "exactly one cancellation succeeds (200)",
            f"statuses={dict(statuses)}",
        )
        check(
            statuses.get(409, 0) == count - 1 and len(already) == count - 1,
            "all other requests get 409 BOOKING_ALREADY_CANCELLED",
            f"statuses={dict(statuses)}",
        )
        check(
            seat_status(cancel_seat["id"]) == "available",
            f"seat {cancel_seat['seat_number']} is available again",
        )
        detail = call_api(base, "GET", f"/bookings/{cancel_booking_id}/")
        check(
            detail["status"] == 200
            and detail["body"]["status"] == "CANCELLED"
            and bool(detail["body"].get("cancelled_at")),
            "booking detail shows CANCELLED with cancelled_at set",
        )

    # ------------------------------------------------------------------ summary
    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s) did not pass:")
        for label in failures:
            print(f"  - {label}")
        return 1
    print("All concurrency checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
