"""Single source of truth for CineReserve business rules."""
from decimal import Decimal

# Seat layout: every movie has exactly 20 seats (A1-A10, B1-B10).
SEAT_ROWS = ("A", "B")
SEATS_PER_ROW = 10
TOTAL_SEATS_PER_MOVIE = len(SEAT_ROWS) * SEATS_PER_ROW  # 20

# Pricing (all amounts in INR, calculated on the backend only).
SEAT_PRICE = Decimal("150.00")
DISCOUNT_THRESHOLD = 4          # 4 or more seats ...
DISCOUNT_RATE = Decimal("0.15")  # ... get a 15% discount
MAX_SEATS_PER_BOOKING = 6
MIN_SEATS_PER_BOOKING = 1
CURRENCY = "INR"

BOOKING_STATUS_CONFIRMED = "CONFIRMED"
BOOKING_STATUS_CANCELLED = "CANCELLED"
