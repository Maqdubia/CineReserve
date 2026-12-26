/** Formatting + pricing display helpers (all times shown in IST, like the cinema). */
const IST = 'Asia/Kolkata'

const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

/** 510 -> "₹510.00" */
export function formatINR(value) {
  return inrFormatter.format(Number(value) || 0).replace(/\u00a0/g, ' ')
}

const dateFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: IST,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})

const timeFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: IST,
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
})

const dateTimeFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: IST,
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
})

/** "2026-12-27T18:30:00+05:30" -> "Sun, 27 Dec" (or "Sun 27 Dec" depending on ICU) */
export function formatShowDate(value) {
  return dateFormatter.format(new Date(value))
}

/** "6:30 pm" -> "6:30 PM" */
export function formatShowTime(value) {
  return timeFormatter.format(new Date(value)).replace(/\s?(am|pm)$/i, (match) => match.toUpperCase())
}

/** "Sun, 27 Dec · 6:30 PM" */
export function formatShowtime(value) {
  return `${formatShowDate(value)} · ${formatShowTime(value)}`
}

/** "27 Dec 2026, 10:30 AM" */
export function formatDateTime(value) {
  return dateTimeFormatter.format(new Date(value)).replace(/\s?(am|pm)$/i, (match) => match.toUpperCase())
}

/** 142 -> "2h 22m" */
export function formatDuration(minutes) {
  const total = Number(minutes) || 0
  const hours = Math.floor(total / 60)
  const mins = total % 60
  if (!hours) return `${mins}m`
  return mins ? `${hours}h ${mins}m` : `${hours}h`
}

/** "2009-12-18" -> "18 Dec 2009" (release dates have no timezone; format as UTC) */
const releaseDateFormatter = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'UTC',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

export function formatReleaseDate(value) {
  if (!value) return ''
  const date = new Date(`${value}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) return ''
  return releaseDateFormatter.format(date)
}

const numberFormatter = new Intl.NumberFormat('en-IN')

/** 12345 -> "12,345" */
export function formatNumber(value) {
  return numberFormatter.format(Number(value) || 0)
}

const compactUsdFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  notation: 'compact',
  maximumFractionDigits: 1,
})

/** 2370000000 -> "$2.4B"; returns null for zero / unknown amounts. */
export function formatUsdCompact(value) {
  const amount = Number(value) || 0
  if (amount <= 0) return null
  return compactUsdFormatter.format(amount)
}

/** "Aarav Sharma" -> "AS" */
export function initials(name = '') {
  return (
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() || '')
      .join('') || '?'
  )
}

/**
 * Mirrors the backend pricing rules for the live preview only.
 * The backend always recalculates and is the source of truth.
 * Uses integer paise so there are no floating point surprises.
 */
export function calculatePrice(seatCount, pricing = {}) {
  const pricePerSeat = Number(pricing.price_per_seat ?? 150)
  const discountPercent = Number(pricing.discount_percent ?? 15)
  const discountMinSeats = Number(pricing.discount_min_seats ?? 4)

  const unitPaise = Math.round(pricePerSeat * 100)
  const subtotalPaise = unitPaise * seatCount
  const qualifies = seatCount >= discountMinSeats
  const discountPaise = qualifies ? Math.round((subtotalPaise * discountPercent) / 100) : 0

  return {
    pricePerSeat,
    discountPercent,
    discountMinSeats,
    maxSeats: Number(pricing.max_seats_per_booking ?? 6),
    subtotal: subtotalPaise / 100,
    discount: discountPaise / 100,
    total: (subtotalPaise - discountPaise) / 100,
    appliedDiscountPercent: qualifies ? discountPercent : 0,
    seatsNeededForDiscount: qualifies ? 0 : Math.max(discountMinSeats - seatCount, 0),
  }
}
