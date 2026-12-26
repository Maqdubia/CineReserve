import { useCallback, useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { cancelBooking, getBooking } from '../api'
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

export default function BookingDetailPage() {
  const { bookingId } = useParams()
  const [searchParams] = useSearchParams()
  const justBooked = searchParams.get('new') === '1'

  const [booking, setBooking] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null) // { message, code, status }
  const [notice, setNotice] = useState(null) // { type, message }
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [cancelError, setCancelError] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      setBooking(await getBooking(bookingId))
    } catch (err) {
      setLoadError({
        message: err.message || 'Could not load this booking.',
        code: err.code,
        status: err.status,
      })
    } finally {
      setLoading(false)
    }
  }, [bookingId])

  useEffect(() => {
    setBooking(null)
    setNotice(null)
    setConfirmOpen(false)
    setCancelError(null)
    load()
  }, [load])

  async function handleCancel() {
    if (!booking || cancelling) return
    setCancelling(true)
    setCancelError(null)
    try {
      const updated = await cancelBooking(booking.id)
      setBooking(updated)
      setConfirmOpen(false)
      setNotice({
        type: 'success',
        message: `Booking ${updated.booking_reference} has been cancelled and its ${updated.seat_count} seat(s) are back on sale.`,
      })
    } catch (err) {
      if (err.code === 'BOOKING_ALREADY_CANCELLED' || err.code === 'BOOKING_NOT_FOUND') {
        // Someone (or another tab) already cancelled it: resync with the server.
        setConfirmOpen(false)
        setNotice({ type: 'warning', message: err.message })
        try {
          setBooking(await getBooking(booking.id))
        } catch {
          /* keep the current view */
        }
      } else {
        setCancelError(err.message || 'Could not cancel the booking. Please try again.')
      }
    } finally {
      setCancelling(false)
    }
  }

  if (loading) {
    return (
      <div className="container container--narrow page">
        <div className="page-loader" role="status">
          <span className="spinner spinner--large" />
          <p>Loading your booking…</p>
        </div>
      </div>
    )
  }

  if (loadError || !booking) {
    const notFound = loadError?.code === 'BOOKING_NOT_FOUND' || loadError?.status === 404
    const invalid = loadError?.code === 'INVALID_ID'
    const title = notFound
      ? 'Booking not found'
      : invalid
        ? 'That doesn’t look like a valid booking ID'
        : 'We couldn’t load this booking'
    return (
      <div className="container container--narrow page">
        <div className="state-card">
          <span className="state-card__icon state-card__icon--error">
            <Icon name="alert" size={28} />
          </span>
          <h1>{title}</h1>
          <p>{loadError?.message || 'Please check the booking link and try again.'}</p>
          <div className="state-card__actions">
            <Link to="/bookings" className="btn btn--primary">
              <Icon name="arrowLeft" size={16} /> View my bookings
            </Link>
            {!notFound && !invalid ? (
              <button type="button" className="btn btn--ghost" onClick={load}>
                <Icon name="refresh" size={16} /> Try again
              </button>
            ) : null}
          </div>
        </div>
      </div>
    )
  }

  const isCancelled = booking.status === 'CANCELLED'
  const unitPrice = booking.seats?.[0]?.unit_price ?? 150
  const hasDiscount = Number(booking.discount_amount) > 0

  return (
    <div className="container container--narrow page">
      <Link to="/bookings" className="back-link">
        <Icon name="arrowLeft" size={16} /> Back to my bookings
      </Link>

      {justBooked && !isCancelled && !notice ? (
        <div className="success-banner" role="status">
          <span className="success-banner__icon">
            <Icon name="check" size={24} />
          </span>
          <div>
            <h2>Booking confirmed!</h2>
            <p>
              Your seats are reserved. Show the booking reference{' '}
              <strong>{booking.booking_reference}</strong> at the cinema entrance.
            </p>
          </div>
        </div>
      ) : null}

      {notice ? (
        <div
          className={`inline-alert inline-alert--${notice.type === 'warning' ? 'warning' : 'success'}`}
          role="status"
        >
          <Icon name={notice.type === 'warning' ? 'info' : 'check'} size={16} />
          <span>{notice.message}</span>
        </div>
      ) : null}

      <article className={`ticket${isCancelled ? ' ticket--cancelled' : ''}`}>
        <div className="ticket__main">
          <div className="ticket__poster">
            <Poster movie={booking.movie} />
          </div>

          <div className="ticket__info">
            <div className="ticket__topline">
              <span className="eyebrow">
                {isCancelled ? 'Cancelled ticket' : justBooked ? 'Your e-ticket' : 'Booking details'}
              </span>
              <span className={`badge badge--${isCancelled ? 'cancelled' : 'confirmed'}`}>
                <span className="dot" /> {isCancelled ? 'Cancelled' : 'Confirmed'}
              </span>
            </div>

            <h1>{booking.movie.title}</h1>
            <p className="ticket__meta">
              {booking.movie.genre} · {booking.movie.language} ·{' '}
              {formatDuration(booking.movie.duration_minutes)} · {booking.movie.certificate}
            </p>

            <div className="ticket__facts">
              <div>
                <small>Showtime (IST)</small>
                <strong>
                  {formatShowDate(booking.movie.showtime)} · {formatShowTime(booking.movie.showtime)}
                </strong>
              </div>
              <div>
                <small>Screen</small>
                <strong>{booking.movie.screen}</strong>
              </div>
              <div>
                <small>Booked by</small>
                <strong>{booking.user.full_name}</strong>
                <span>{booking.user.email}</span>
              </div>
            </div>

            <div className="ticket__seats">
              <small>Seats ({booking.seat_count})</small>
              <div className="seat-chips">
                {booking.seats.map((line) => (
                  <span
                    key={line.seat_id}
                    className={`seat-chip seat-chip--static${isCancelled ? ' seat-chip--cancelled' : ''}`}
                  >
                    {line.seat_number}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="ticket__stub">
          <div className="ticket__ref">
            <small>Booking reference</small>
            <strong>{booking.booking_reference}</strong>
          </div>

          <div className="ticket__prices">
            <div className="price-row">
              <span>
                Tickets ({booking.seat_count} × {formatINR(unitPrice)})
              </span>
              <span>{formatINR(booking.subtotal)}</span>
            </div>
            <div className={`price-row${hasDiscount ? ' price-row--discount' : ''}`}>
              <span>
                Group discount{booking.discount_percent ? ` (${booking.discount_percent}% off)` : ''}
              </span>
              <span>{hasDiscount ? `− ${formatINR(booking.discount_amount)}` : '—'}</span>
            </div>
            <div className="price-row price-row--total">
              <span>{isCancelled ? 'Original total' : 'Total paid'}</span>
              <strong>{formatINR(booking.total_amount)}</strong>
            </div>
          </div>

          <div className="ticket__dates">
            <span>Booked on {formatDateTime(booking.created_at)}</span>
            {booking.cancelled_at ? (
              <span className="ticket__cancelled-at">
                Cancelled on {formatDateTime(booking.cancelled_at)}
              </span>
            ) : null}
          </div>

          <div className="ticket__actions">
            {isCancelled ? (
              <p className="ticket__note">
                <Icon name="info" size={15} /> This booking is cancelled. Its seats have been
                released for other guests.
              </p>
            ) : (
              <button
                type="button"
                className="btn btn--danger-ghost btn--block"
                onClick={() => {
                  setCancelError(null)
                  setConfirmOpen(true)
                }}
              >
                <Icon name="trash" size={16} /> Cancel booking
              </button>
            )}
          </div>
        </div>
      </article>

      {!isCancelled ? (
        <p className="ticket__hint">
          <Icon name="info" size={14} /> Changed your mind? Cancel to release your seats immediately.
          Cancelled tickets stay in your booking history.
        </p>
      ) : null}

      <div className="ticket__links">
        <Link to="/bookings" className="btn btn--ghost">
          View all my bookings
        </Link>
        <Link to="/" className="btn btn--primary">
          Book another show <Icon name="arrowRight" size={16} />
        </Link>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        title="Cancel this booking?"
        message={`Seats ${booking.seat_numbers.join(', ')} will be released immediately and can be booked by someone else. This cannot be undone.`}
        confirmLabel="Yes, cancel booking"
        cancelLabel="Keep my seats"
        tone="danger"
        busy={cancelling}
        error={cancelError}
        onConfirm={handleCancel}
        onClose={() => {
          if (cancelling) return
          setConfirmOpen(false)
          setCancelError(null)
        }}
      />
    </div>
  )
}
