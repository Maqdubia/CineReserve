# CineReserve — Screenshots

Captured from the live application (React frontend on `http://127.0.0.1:5173` talking to the Django API on `http://127.0.0.1:8000`) at a desktop viewport of 912 px width. Booking profile: **Aarav Sharma** (`aarav@example.com`) unless noted.

| # | File | What it shows |
|---|------|---------------|
| 01 | [`01-home-hero.jpg`](01-home-hero.jpg) | **Landing page hero** — dark cinema theme, headline, "Book seats" call to action, the next show ticket and a procedurally drawn movie poster. |
| 02 | [`02-home-showtimes.jpg`](02-home-showtimes.jpg) | **Now showing grid** — every seeded movie card with genre, rating, showtime, price per seat and live seat availability. The past "Midnight Archive" show is listed with its closed state. |
| 03 | [`03-movie-detail.jpg`](03-movie-detail.jpg) | **Movie detail page** — poster, rating, genre, language, runtime, synopsis, showtime (IST), screen and live availability ("18 of 20 seats free" for *Monsoon Express*). |
| 04 | [`04-seat-selection.jpg`](04-seat-selection.jpg) | **Seat layout** — 20 seats (A1–A10, B1–B10); seats **A1–A4** selected in gold, **B5–B6** already booked (dimmed), available seats, screen indicator and legend. |
| 05 | [`05-order-summary.jpg`](05-order-summary.jpg) | **Review & confirm** — selected seat chips (A1 ×, A2 ×, A3 ×, A4 ×), booking profile, price breakdown calculated by the backend: 4 × ₹150 = ₹600, 15% group discount −₹90, **total ₹510**, and the "Confirm booking · ₹510.00" button. |
| 06 | [`06-seat-limit-warning.jpg`](06-seat-limit-warning.jpg) | **Maximum 6 seats** — six seats selected; clicking a 7th seat is blocked and shows "You can select up to 6 seats in one booking. Remove a seat before choosing another." |
| 07 | [`07-conflict-refresh.jpg`](07-conflict-refresh.jpg) | **Reserved-seat conflict** — a rival user booked seat B1 while Aarav was selecting seats; the API answered `409 SEAT_ALREADY_BOOKED`, the selection was cleared, the alert explains the conflict and the seat map was refreshed to show B1 as booked. |
| 08 | [`08-booking-confirmed.jpg`](08-booking-confirmed.jpg) | **Booking confirmation** — success banner and e-ticket for booking `CR-79BAEBF1` (Neon Horizon, seats A1–A4, ₹510, CONFIRMED) with the ticket stub, booking reference and "Cancel booking" action. |
| 09 | [`09-cancel-dialog.jpg`](09-cancel-dialog.jpg) | **Cancellation confirmation dialog** — "Cancel this booking?" explains that seats B5, B6 will be released immediately and cannot be re-booked by someone else until then; "Keep my seats" / "Yes, cancel booking". |
| 10 | [`10-booking-cancelled.jpg`](10-booking-cancelled.jpg) | **Cancelled ticket** — after confirming, the ticket switches to the `CANCELLED` state, a notice confirms "Booking CR-7998793D has been cancelled and its 4 seat(s) are back on sale", and the cancellation time is shown. |
| 11 | [`11-my-bookings.jpg`](11-my-bookings.jpg) | **My bookings (history)** — All (3) / Confirmed (2) / Cancelled (1) filter tabs and booking cards with status badge, showtime, screen, reference, seats, total paid and View / Cancel actions. |
| 12 | [`12-show-closed.jpg`](12-show-closed.jpg) | **Past show is closed** — *Midnight Archive* has already started: the "Booking closed" state, an explanatory banner and all 20 seats disabled (the confirmation button further down is disabled too). |
| 13 | [`13-profile-modal.jpg`](13-profile-modal.jpg) | **Booking profile switcher** — choose which seeded profile bookings and ticket history belong to (Aarav, Diya, Meera, Rohan) or create a new profile. |
| 14 | [`14-empty-bookings.jpg`](14-empty-bookings.jpg) | **Empty history state** — *Diya Patel* has no bookings yet; shows All (0) / Confirmed (0) / Cancelled (0) and the "No bookings yet" panel with a "Browse movies" button. |

## Notes

- Screenshots 06 and 07 were captured on the *Neon Horizon* show before the demo bookings in the database were finalised; 04, 05 and 08 were captured later on *Monsoon Express* / *Neon Horizon* with the same final code.
- All movie posters are drawn as inline SVG in the frontend (`frontend/src/components/Poster.jsx`), so the UI needs no external image assets and works offline.
- The screenshots are JPEG captures of the real browser session; nothing was mocked or edited afterwards.
