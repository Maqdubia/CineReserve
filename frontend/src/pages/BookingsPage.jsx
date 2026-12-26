import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { cancelBooking, getUserBookings } from '../api'
import ConfirmDialog from '../components/ConfirmDialog'
import { Icon } from '../components/Icons'
import Poster from '../components/Poster'
import {
  formatDateTime,
  formatDuration,
  formatINR,
  formatShowDate,
  formatShowTime,
} from '../utils/format'

const FILTERS = [
  { key: 'ALL', label: 'All' },
  { key: 'CONFIRMED', label: 'Confirmed' },
  { key: 'CANCELLED', label: 'Cancelled' },
]

function BookingsSkeleton() {
  return (
    <div className="bookings-list" aria-hidden="true">
      {Array.from({ length: 3 }, (_, index) => (
        <div className="booking-card booking-card--skeleton" key={index}>
          <div className="skeleton skeleton--poster-sm" />
          <div className="booking-card__body">
            <span className="skeleton skeleton--line skeleton--w50" />
            <span className="skeleton skeleton--line skeleton--w70" />
            <span className="skeleton skeleton--line skeleton--w40" />
          </div>
        </div>
      ))}
    </div>
  )
}

export default function BookingsPage({ user, onOpenProfile }) {
  const [bookings, setBookings] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [filter, setFilter] = useState('ALL')
  const [toCancel, setToCancel] = useState(null)
  const [cancelling, setCancelling] = useState(false)
  const [cancelError, setCancelError] = useState(null)

  const load = useCallback(async () => {
    if (!user) {
      setBookings([])
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      setBookings(await getUserBookings(user.id))
    } catch (err) {
      setError(err.message || 'Could not load your bookings. Please try again.')
    } finally {
      setLoading(false)
    }
  }, [user])

  useEffect(() => {
    setNotice(null)
    setFilter('ALL')
    setToCancel(null)
    setCancelError(null)
    load()
  }, [load])

  const counts = useMemo(
    () => ({
      ALL: bookings.length,
      CONFIRMED: bookings.filter((booking) => booking.status === 'CONFIRMED').length,
      CANCELLED: bookings.filter((booking) => booking.status === 'CANCELLED').length,
    }),
    [bookings],
  )

  const visibleBookings = useMemo(
    () => (filter === 'ALL' ? bookings : bookings.filter((booking) => booking.status === filter)),
    [bookings, filter],
  )

  async function handleCancel() {
    if (!toCancel || cancelling) return
    setCancelling(true)
    setCancelError(null)
    try {
      const updated = await cancelBooking(toCancel.id)
      setBookings((previous) => previous.map((b) => (b.id === updated.id ? updated : b)))
      setToCancel(null)
      setNotice({
        type: 'success',
        message: `Booking ${updated.booking_reference} cancelled. Seats ${updated.seat_numbers.join(', ')} are available again.`,
      })
    } catch (err) {
      if (err.code === 'BOOKING_ALREADY_CANCELLED' || err.code === 'BOOKING_NOT_FOUND') {
        // Already cancelled elsewhere: close the dialog, resync history, explain why.
        setToCancel(null)
        setNotice({ type: 'warning', message: err.message })
        load()
      } else {
        setCancelError(err.message || 'Could not cancel the booking. Please try again.')
      }
    } finally {
      setCancelling(false)
    }
  }

  if (!user) {
    return (
      <div className="container page">
        <div className="state-card">
          <span className="state-card__icon">
            <Icon name="user" size={28} />
          </span>
          <h1>Choose a profile to see your bookings</h1>
          <p>Booking history is grouped by profile. Pick one (or create a new one) to continue.</p>
          <button type="button" className="btn btn--primary" onClick={onOpenProfile}>
            <Icon name="user" size={16} /> Choose profile
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="container page">
      <div className="page-head">
        <div>
          <span className="eyebrow">My bookings</span>
          <h1>Your tickets</h1>
          <p>
            Confirmed reservations and past cancellations for <strong>{user.full_name}</strong>.
          </p>
        </div>
        <Link to="/" className="btn btn--primary">
          <Icon name="ticket" size={17} /> Book a show
        </Link>
      </div>

      {notice ? (
        <div
          className={`inline-alert inline-alert--${notice.type === 'warning' ? 'warning' : 'success'}`}
          role="status"
        >
          <Icon name={notice.type === 'warning' ? 'info' : 'check'} size={16} />
          <span>{notice.message}</span>
          <button
            type="button"
            className="inline-alert__close"
            onClick={() => setNotice(null)}
            aria-label="Dismiss message"
          >
            <Icon name="close" size={15} />
          </button>
        </div>
      ) : null}

      <div className="filter-tabs" role="tablist" aria-label="Filter bookings by status">
        {FILTERS.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={filter === item.key}
            className={`filter-tab${filter === item.key ? ' is-active' : ''}`}
            onClick={() => setFilter(item.key)}
          >
            {item.label}
            <span className="filter-tab__count">{counts[item.key]}</span>
          </button>
        ))}
      </div>

      {loading ? (
        <BookingsSkeleton />
      ) : error ? (
        <div className="state-card state-card--inline">
          <span className="state-card__icon state-card__icon--error">
            <Icon name="alert" size={26} />
          </span>
          <h2>We couldn&apos;t load your bookings</h2>
          <p>{error}</p>
          <button type="button" className="btn btn--primary" onClick={load}>
            <Icon name="refresh" size={16} /> Try again
          </button>
        </div>
      ) : bookings.length === 0 ? (
        <div className="state-card state-card--inline">
          <span className="state-card__icon">
            <Icon name="ticket" size={28} />
          </span>
          <h2>No bookings yet</h2>
          <p>
            Your confirmed and cancelled tickets will appear here as soon as you book your first
            show.
          </p>
          <Link to="/" className="btn btn--primary">
            Browse movies <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      ) : visibleBookings.length === 0 ? (
        <div className="state-card state-card--inline">
          <span className="state-card__icon">
            <Icon name="film" size={26} />
          </span>
          <h2>
            No {filter === 'CONFIRMED' ? 'confirmed' : 'cancelled'} bookings
          </h2>
          <p>
            {filter === 'CONFIRMED'
              ? 'Any active reservations you make will show up here.'
              : 'You have not cancelled any bookings yet.'}
          </p>
          <button type="button" className="btn btn--ghost" onClick={() => setFilter('ALL')}>
            Show all bookings
          </button>
        </div>
      ) : (
        <div className="bookings-list">
          {visibleBookings.map((booking) => {
            const isCancelled = booking.status === 'CANCELLED'
            return (
              <article
                key={booking.id}
                className={`booking-card${isCancelled ? ' booking-card--cancelled' : ''}`}
              >
                <Link
                  to={`/bookings/${booking.id}`}
                  className="booking-card__poster"
                  aria-label={`View ticket for ${booking.movie.title}`}
                >
                  <Poster movie={booking.movie} />
                </Link>

                <div className="booking-card__body">
                  <div className="booking-card__top">
                    <div>
                      <h3>
                        <Link to={`/bookings/${booking.id}`}>{booking.movie.title}</Link>
                      </h3>
                      <p className="booking-card__meta">
                        {booking.movie.genre} · {booking.movie.language} ·{' '}
                        {formatDuration(booking.movie.duration_minutes)} · {booking.movie.certificate}
                      </p>
                    </div>
                    <span className={`badge badge--${isCancelled ? 'cancelled' : 'confirmed'}`}>
                      <span className="dot" /> {isCancelled ? 'Cancelled' : 'Confirmed'}
                    </span>
                  </div>

                  <div className="booking-card__details">
                    <span>
                      <Icon name="calendar" size={15} /> {formatShowDate(booking.movie.showtime)} ·{' '}
                      {formatShowTime(booking.movie.showtime)} IST
                    </span>
                    <span>
                      <Icon name="film" size={15} /> {booking.movie.screen}
                    </span>
                    <span>
                      <Icon name="ticket" size={15} /> {booking.booking_reference}
                    </span>
                  </div>

                  <div className="booking-card__seats">
                    <span className="order-label">Seats</span>
                    <div className="seat-chips">
                      {booking.seat_numbers.map((seatNumber) => (
                        <span
                          key={seatNumber}
                          className={`seat-chip seat-chip--static${isCancelled ? ' seat-chip--cancelled' : ''}`}
                        >
                          {seatNumber}
                        </span>
                      ))}
                    </div>
                  </div>

                  <p className="booking-card__booked-on">
                    Booked on {formatDateTime(booking.created_at)}
                    {booking.cancelled_at ? ` · Cancelled on ${formatDateTime(booking.cancelled_at)}` : ''}
                  </p>
                </div>

                <div className="booking-card__side">
                  <div className="booking-card__total">
                    <small>{isCancelled ? 'Booking total' : 'Total paid'}</small>
                    <strong>{formatINR(booking.total_amount)}</strong>
                    {booking.discount_percent ? (
                      <span className="save-pill">
                        {booking.discount_percent}% group discount
                      </span>
                    ) : null}
                  </div>
                  <div className="booking-card__actions">
                    <Link to={`/bookings/${booking.id}`} className="btn btn--ghost btn--small">
                      View ticket
                    </Link>
                    {isCancelled ? (
                      <span className="booking-card__cancelled">Seats released</span>
                    ) : (
                      <button
                        type="button"
                        className="btn btn--danger-ghost btn--small"
                        onClick={() => {
                          setCancelError(null)
                          setToCancel(booking)
                        }}
                      >
                        <Icon name="trash" size={15} /> Cancel
                      </button>
                    )}
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(toCancel)}
        title="Cancel this booking?"
        message={
          toCancel
            ? `Seats ${toCancel.seat_numbers.join(', ')} for ${toCancel.movie.title} will be released immediately and can be booked by someone else. This cannot be undone.`
            : ''
        }
        confirmLabel="Yes, cancel booking"
        cancelLabel="Keep my seats"
        tone="danger"
        busy={cancelling}
        error={cancelError}
        onConfirm={handleCancel}
        onClose={() => {
          if (cancelling) return
          setToCancel(null)
          setCancelError(null)
        }}
      />
    </div>
  )
}
