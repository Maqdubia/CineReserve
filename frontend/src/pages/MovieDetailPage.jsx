import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  createBooking,
  getCatalogueCredits,
  getCatalogueMovie,
  getMovieSeats,
  newIdempotencyKey,
} from '../api'
import { Icon } from '../components/Icons'
import Poster from '../components/Poster'
import SeatMap from '../components/SeatMap'
import {
  calculatePrice,
  formatDuration,
  formatINR,
  formatNumber,
  formatReleaseDate,
  formatShowDate,
  formatShowTime,
  formatUsdCompact,
  initials,
} from '../utils/format'

const CAST_PREVIEW = 12
const CREW_DEPT_PREVIEW = 6
const CREW_MEMBER_PREVIEW = 6
const CHIP_PREVIEW = 14

function ChipCloud({ items, limit = CHIP_PREVIEW }) {
  if (!items?.length) return null
  const visible = items.slice(0, limit)
  const remaining = items.length - visible.length
  return (
    <div className="chip-cloud">
      {visible.map((item, index) => (
        <span className="mini-chip" key={`${item}-${index}`}>
          {item}
        </span>
      ))}
      {remaining > 0 ? <span className="chip-cloud__more">+{remaining} more</span> : null}
    </div>
  )
}

function MovieFacts({ movie }) {
  const facts = [
    movie.original_title && movie.original_title !== movie.title
      ? { label: 'Original title', value: movie.original_title }
      : null,
    movie.release_date
      ? { label: 'Release date', value: formatReleaseDate(movie.release_date) }
      : null,
    movie.duration_minutes
      ? { label: 'Runtime', value: formatDuration(movie.duration_minutes) }
      : null,
    movie.tmdb_status ? { label: 'TMDB status', value: movie.tmdb_status } : null,
    movie.language ? { label: 'Original language', value: movie.language } : null,
    Number(movie.budget) > 0
      ? { label: 'Budget', value: formatUsdCompact(movie.budget) }
      : null,
    Number(movie.revenue) > 0
      ? { label: 'Box office', value: formatUsdCompact(movie.revenue) }
      : null,
    movie.vote_count ? { label: 'TMDB votes', value: formatNumber(movie.vote_count) } : null,
    Number(movie.popularity) > 0
      ? { label: 'Popularity', value: Number(movie.popularity).toFixed(1) }
      : null,
    movie.tmdb_id ? { label: 'TMDB id', value: String(movie.tmdb_id) } : null,
  ].filter(Boolean)

  const blocks = [
    movie.keywords?.length
      ? { key: 'keywords', label: 'Keywords', items: movie.keywords }
      : null,
    movie.production_companies?.length
      ? { key: 'companies', label: 'Production companies', items: movie.production_companies }
      : null,
    movie.production_countries?.length
      ? { key: 'countries', label: 'Production countries', items: movie.production_countries }
      : null,
    movie.spoken_languages?.length
      ? { key: 'languages', label: 'Spoken languages', items: movie.spoken_languages }
      : null,
  ].filter(Boolean)

  if (facts.length === 0 && blocks.length === 0 && !movie.homepage) return null

  return (
    <section className="movie-extra" aria-label="Film facts">
      <div className="section__head">
        <div>
          <span className="eyebrow">From the TMDB archive</span>
          <h2 className="section__title">Film facts</h2>
        </div>
        <p className="section__note">
          Metadata imported from the TMDB 5000 dataset. Budgets and box office are in USD.
        </p>
      </div>

      <div className="facts-grid">
        <div className="facts-card">
          <h3>
            <Icon name="info" size={17} /> Details
          </h3>
          {facts.length > 0 ? (
            <dl className="facts-list">
              {facts.map((fact) => (
                <div key={fact.label}>
                  <dt>{fact.label}</dt>
                  <dd>{fact.value}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="order-empty">No extra facts listed for this title.</p>
          )}
          {movie.homepage ? (
            <div className="facts-block">
              <span className="facts-label">Official website</span>
              <a
                className="facts-link"
                href={movie.homepage}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="globe" size={14} /> {movie.homepage.replace(/^https?:\/\//i, '')}
              </a>
            </div>
          ) : null}
        </div>

        <div className="facts-card">
          <h3>
            <Icon name="film" size={17} /> Themes &amp; production
          </h3>
          {blocks.length > 0 ? (
            blocks.map((block) => (
              <div className="facts-block" key={block.key}>
                <span className="facts-label">{block.label}</span>
                <ChipCloud items={block.items} />
              </div>
            ))
          ) : (
            <p className="order-empty">No keywords or production details listed for this title.</p>
          )}
        </div>
      </div>
    </section>
  )
}

function CreditsSection({ summary, credits, loading, error, onRetry }) {
  const [castExpanded, setCastExpanded] = useState(false)
  const [crewExpanded, setCrewExpanded] = useState(false)
  const [openDepts, setOpenDepts] = useState({})

  const directors = credits?.directors ?? summary?.directors ?? []
  const writers = credits?.writers ?? summary?.writers ?? []
  const cast = credits?.cast ?? []
  const departments = credits?.departments ?? []
  const castCount = credits?.cast_count ?? summary?.cast_count ?? cast.length
  const crewCount = credits?.crew_count ?? summary?.crew_count ?? 0
  const starring = (
    cast.length ? cast.slice(0, 4) : (summary?.top_cast ?? []).slice(0, 4)
  )
    .map((member) => member.name)
    .filter(Boolean)

  const visibleCast = castExpanded ? cast : cast.slice(0, CAST_PREVIEW)
  const visibleDepts = crewExpanded ? departments : departments.slice(0, CREW_DEPT_PREVIEW)

  return (
    <section className="credits-section" id="cast-crew" aria-label="Cast and crew">
      <div className="section__head">
        <div>
          <span className="eyebrow">Cast &amp; crew</span>
          <h2 className="section__title">Who made it</h2>
        </div>
        <p className="section__note">
          {formatNumber(castCount)} cast · {formatNumber(crewCount)} crew
        </p>
      </div>

      <div className="credits-lead">
        <div className="credits-lead__item">
          <span className="credits-lead__label">Directed by</span>
          <span className="credits-lead__names">
            {directors.length ? directors.join(', ') : 'Not listed'}
          </span>
        </div>
        <div className="credits-lead__item">
          <span className="credits-lead__label">Written by</span>
          <span className="credits-lead__names">
            {writers.length ? writers.join(', ') : 'Not listed'}
          </span>
        </div>
        <div className="credits-lead__item">
          <span className="credits-lead__label">Starring</span>
          <span className="credits-lead__names">
            {starring.length ? starring.join(', ') : 'Not listed'}
          </span>
        </div>
      </div>

      {loading ? (
        <div className="credits-loading" role="status">
          <span className="spinner spinner--small" /> Loading full cast &amp; crew…
        </div>
      ) : error && cast.length === 0 && departments.length === 0 ? (
        <div className="inline-alert inline-alert--error" role="alert">
          <Icon name="alert" size={16} />
          <span>{error}</span>
          <button type="button" className="link-btn" onClick={onRetry}>
            Try again
          </button>
        </div>
      ) : cast.length === 0 && departments.length === 0 ? (
        <p className="credits-empty">
          Full cast and crew details aren&apos;t listed for this title.
        </p>
      ) : (
        <div className="credits-panel">
          <div className="credits-panel__head">
            <div>
              <span className="eyebrow">On screen</span>
              <h3>Top billed cast</h3>
            </div>
            <span className="credits-panel__note">
              {formatNumber(cast.length)} cast {cast.length === 1 ? 'member' : 'members'}
            </span>
          </div>

          {cast.length === 0 ? (
            <p className="credits-empty">No cast credits were listed for this title.</p>
          ) : (
            <>
              <div className="cast-grid">
                {visibleCast.map((member, index) => (
                  <div
                    className="cast-card"
                    key={member.credit_id || `${member.tmdb_person_id}-${member.order}-${index}`}
                  >
                    <span className="credit-avatar" aria-hidden="true">
                      {initials(member.name)}
                    </span>
                    <div className="cast-card__text">
                      <strong>{member.name}</strong>
                      <small>{member.character ? `as ${member.character}` : 'Cast'}</small>
                    </div>
                  </div>
                ))}
              </div>
              {cast.length > CAST_PREVIEW ? (
                <div className="credits-more">
                  <button
                    type="button"
                    className="btn btn--ghost btn--small"
                    onClick={() => setCastExpanded((value) => !value)}
                  >
                    {castExpanded
                      ? 'Show fewer cast'
                      : `Show all ${formatNumber(cast.length)} cast members`}
                  </button>
                </div>
              ) : null}
            </>
          )}

          {departments.length > 0 ? (
            <>
              <div className="credits-subhead">
                <h4>Full crew</h4>
                <span>
                  {formatNumber(departments.length)} departments · {formatNumber(crewCount)} crew
                </span>
              </div>
              <div className="crew-grid">
                {visibleDepts.map((dept) => {
                  const open = Boolean(openDepts[dept.department])
                  const members = open ? dept.members : dept.members.slice(0, CREW_MEMBER_PREVIEW)
                  return (
                    <div className="crew-dept" key={dept.department}>
                      <h5>
                        {dept.department} <span>{formatNumber(dept.members.length)}</span>
                      </h5>
                      <ul>
                        {members.map((member, index) => (
                          <li
                            key={
                              member.credit_id ||
                              `${member.tmdb_person_id}-${member.job}-${index}`
                            }
                          >
                            <span>{member.name}</span>
                            {member.job ? <small>{member.job}</small> : null}
                          </li>
                        ))}
                      </ul>
                      {dept.members.length > CREW_MEMBER_PREVIEW ? (
                        <button
                          type="button"
                          className="link-btn crew-dept__toggle"
                          onClick={() =>
                            setOpenDepts((previous) => ({
                              ...previous,
                              [dept.department]: !open,
                            }))
                          }
                        >
                          {open ? 'Show fewer' : `Show all ${formatNumber(dept.members.length)}`}
                        </button>
                      ) : null}
                    </div>
                  )
                })}
              </div>
              {departments.length > CREW_DEPT_PREVIEW ? (
                <div className="credits-more">
                  <button
                    type="button"
                    className="btn btn--ghost btn--small"
                    onClick={() => setCrewExpanded((value) => !value)}
                  >
                    {crewExpanded
                      ? 'Show fewer departments'
                      : `Show all ${formatNumber(departments.length)} departments`}
                  </button>
                </div>
              ) : null}
            </>
          ) : null}
        </div>
      )}
    </section>
  )
}

export default function MovieDetailPage({ user, onOpenProfile }) {
  const { movieId } = useParams()
  const navigate = useNavigate()

  const [movie, setMovie] = useState(null)
  const [seatData, setSeatData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const [refreshing, setRefreshing] = useState(false)
  const [selectedIds, setSelectedIds] = useState([])
  const [notice, setNotice] = useState(null) // { type, message }
  const [submitting, setSubmitting] = useState(false)

  const [credits, setCredits] = useState(null)
  const [creditsLoading, setCreditsLoading] = useState(false)
  const [creditsError, setCreditsError] = useState(null)
  const [creditsTick, setCreditsTick] = useState(0)

  // One idempotency key per distinct submission attempt (user + payload).
  // It is kept across retries of the SAME attempt (e.g. after a network error)
  // so a retried request can never create a second booking.
  const submissionRef = useRef(null)

  /**
   * Load the catalogue entry (works for every movie, bookable or browse-only).
   * Bookable shows also load the live 20-seat map from /api/movies/{id}/seats/.
   */
  const loadMovie = useCallback(
    async ({ silent = false } = {}) => {
      if (silent) setRefreshing(true)
      else {
        setLoading(true)
        setLoadError(null)
      }
      try {
        const detail = await getCatalogueMovie(movieId)
        const seatPayload = detail.is_bookable ? await getMovieSeats(movieId) : null
        setMovie(detail)
        setSeatData(seatPayload)
        if (seatPayload) {
          // Drop any selected seats that are no longer available.
          setSelectedIds((previous) =>
            previous.filter((id) =>
              seatPayload.seats.some((seat) => seat.id === id && seat.status === 'available'),
            ),
          )
        } else {
          setSelectedIds([])
        }
        return detail
      } catch (err) {
        if (!silent) setLoadError(err.message || 'Could not load this movie.')
        return null
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
    },
    [movieId],
  )

  useEffect(() => {
    setMovie(null)
    setSeatData(null)
    setSelectedIds([])
    setNotice(null)
    setCredits(null)
    setCreditsError(null)
    setCreditsLoading(false)
    submissionRef.current = null
    loadMovie()
  }, [loadMovie])

  const creditsSummary = movie?.credits ?? null
  const hasCredits = Boolean(
    creditsSummary && (creditsSummary.cast_count > 0 || creditsSummary.crew_count > 0),
  )

  // Full cast & crew (loaded once the summary tells us there is something to show).
  useEffect(() => {
    if (!hasCredits) return undefined
    let cancelled = false
    setCreditsLoading(true)
    setCreditsError(null)
    getCatalogueCredits(movieId)
      .then((payload) => {
        if (!cancelled) setCredits(payload)
      })
      .catch((err) => {
        if (!cancelled) setCreditsError(err.message || 'Could not load cast and crew.')
      })
      .finally(() => {
        if (!cancelled) setCreditsLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [movieId, hasCredits, creditsTick])

  const seats = seatData?.seats ?? []
  const pricing = seatData?.pricing ?? {}
  const seatSummary = seatData?.summary ?? {
    total: movie?.total_seats ?? 0,
    available: movie?.available_seats ?? 0,
    booked: movie?.booked_seats ?? 0,
  }

  const price = useMemo(
    () => calculatePrice(selectedIds.length, pricing),
    [selectedIds.length, pricing],
  )

  const selectedSeats = useMemo(
    () =>
      selectedIds
        .map((id) => seats.find((seat) => seat.id === id))
        .filter(Boolean)
        .sort((a, b) => a.row.localeCompare(b.row) || a.number - b.number),
    [selectedIds, seats],
  )

  function toggleSeat(seat) {
    if (!movie?.is_booking_open || seat.status !== 'available' || submitting) return
    if (selectedIds.includes(seat.id)) {
      setSelectedIds(selectedIds.filter((id) => id !== seat.id))
      setNotice(null)
      return
    }
    if (selectedIds.length >= price.maxSeats) {
      setNotice({
        type: 'warning',
        message: `You can select up to ${price.maxSeats} seats in one booking. Remove a seat before choosing another.`,
      })
      return
    }
    setSelectedIds([...selectedIds, seat.id])
    setNotice(null)
  }

  function removeSeat(seatId) {
    if (submitting) return
    setSelectedIds((previous) => previous.filter((id) => id !== seatId))
    setNotice(null)
  }

  async function handleConfirm() {
    if (submitting || selectedIds.length === 0 || !movie?.is_booking_open) return
    if (!user) {
      onOpenProfile()
      return
    }

    const signature = `${user.id}:${[...selectedIds].sort((a, b) => a - b).join(',')}`
    if (!submissionRef.current || submissionRef.current.signature !== signature) {
      submissionRef.current = { signature, key: newIdempotencyKey() }
    }

    setSubmitting(true)
    setNotice(null)
    try {
      const booking = await createBooking(
        { user_id: user.id, movie_id: movie.id, seat_ids: selectedIds },
        submissionRef.current.key,
      )
      submissionRef.current = null
      navigate(`/bookings/${booking.id}?new=1`)
    } catch (err) {
      const stateChanged =
        err.code === 'SEAT_ALREADY_BOOKED' ||
        err.code === 'SHOW_ALREADY_STARTED' ||
        err.code === 'INVALID_SEATS' ||
        err.code === 'IDEMPOTENCY_KEY_REUSED'

      if (stateChanged) {
        // Seats (or the show) changed while choosing: refresh the map, drop
        // seats that were taken, and start a fresh submission attempt next time.
        submissionRef.current = null
        await loadMovie({ silent: true })
        setNotice({
          type: 'error',
          message:
            err.code === 'SEAT_ALREADY_BOOKED'
              ? `${err.message} The seat map has been refreshed.`
              : err.message,
        })
      } else {
        // Network / server error: keep the same idempotency key so retrying is safe.
        setNotice({ type: 'error', message: err.message || 'Booking failed. Please try again.' })
      }
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="container page">
        <div className="page-loader" role="status">
          <span className="spinner spinner--large" />
          <p>Loading movie details…</p>
        </div>
      </div>
    )
  }

  if (loadError || !movie) {
    return (
      <div className="container page">
        <div className="state-card">
          <span className="state-card__icon state-card__icon--error">
            <Icon name="alert" size={28} />
          </span>
          <h1>We couldn&apos;t open this movie</h1>
          <p>{loadError || 'This movie may no longer be available.'}</p>
          <div className="state-card__actions">
            <Link to="/" className="btn btn--ghost">
              <Icon name="arrowLeft" size={16} /> All movies
            </Link>
            <Link to="/catalogue" className="btn btn--ghost">
              <Icon name="film" size={16} /> Browse catalogue
            </Link>
            <button type="button" className="btn btn--primary" onClick={() => loadMovie()}>
              <Icon name="refresh" size={16} /> Try again
            </button>
          </div>
        </div>
      </div>
    )
  }

  const bookable = Boolean(movie.is_bookable)
  const bookingOpen = Boolean(movie.is_booking_open)
  const soldOut = bookingOpen && seatSummary.available === 0
  const isTmdb = movie.source === 'tmdb'
  const showRating = Number(movie.vote_count) > 0 || movie.source === 'seed'
  const genres = (movie.genres || []).filter((genre) => genre && genre !== 'Uncategorised')
  const posterMovie = { ...movie, genre: movie.genre || genres[0] || 'Feature Film' }

  let confirmLabel
  if (!bookingOpen) confirmLabel = 'Booking closed for this show'
  else if (submitting) confirmLabel = 'Reserving your seats…'
  else if (selectedIds.length === 0) confirmLabel = 'Select seats to continue'
  else
    confirmLabel = (
      <>
        Confirm booking · {formatINR(price.total)} <Icon name="arrowRight" size={18} />
      </>
    )

  return (
    <div className="container page">
      <Link to={bookable ? '/' : '/catalogue'} className="back-link">
        <Icon name="arrowLeft" size={16} /> {bookable ? 'Back to all movies' : 'Back to catalogue'}
      </Link>

      <section className="show-header" aria-label="Movie information">
        <div className="show-header__poster">
          <Poster movie={posterMovie} />
        </div>
        <div className="show-header__info">
          <div className="meta-chips">
            {showRating ? (
              <span className="chip chip--gold">
                <Icon name="star" size={13} /> {Number(movie.rating).toFixed(1)}
              </span>
            ) : null}
            <span className="chip">{movie.certificate || 'NR'}</span>
            <span className="chip">{movie.genre || genres[0] || 'Feature Film'}</span>
            <span className="chip">{movie.language}</span>
            {movie.year ? <span className="chip">{movie.year}</span> : null}
            {movie.duration_minutes > 0 ? (
              <span className="chip">
                <Icon name="clock" size={13} /> {formatDuration(movie.duration_minutes)}
              </span>
            ) : null}
          </div>
          <h1 className="show-header__title">{movie.title}</h1>
          {movie.original_title && movie.original_title !== movie.title ? (
            <p className="show-header__original">{movie.original_title}</p>
          ) : null}
          {movie.tagline ? <p className="show-header__tagline">“{movie.tagline}”</p> : null}
          <p className="show-header__description">{movie.description}</p>

          <div className="show-facts">
            {bookable ? (
              <>
                <div className="show-fact">
                  <span className="show-fact__icon">
                    <Icon name="calendar" size={18} />
                  </span>
                  <div>
                    <small>Showtime (IST)</small>
                    <strong>{formatShowDate(movie.showtime)}</strong>
                    <span className="show-fact__sub">{formatShowTime(movie.showtime)}</span>
                  </div>
                </div>
                <div className="show-fact">
                  <span className="show-fact__icon">
                    <Icon name="film" size={18} />
                  </span>
                  <div>
                    <small>Screen</small>
                    <strong>{movie.screen}</strong>
                  </div>
                </div>
                <div className="show-fact">
                  <span className="show-fact__icon">
                    <Icon name="seat" size={18} />
                  </span>
                  <div>
                    <small>Live availability</small>
                    <strong>
                      {seatSummary.available} of {seatSummary.total} seats free
                    </strong>
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="show-fact">
                  <span className="show-fact__icon">
                    <Icon name="calendar" size={18} />
                  </span>
                  <div>
                    <small>Release date</small>
                    <strong>{formatReleaseDate(movie.release_date) || 'Not listed'}</strong>
                  </div>
                </div>
                <div className="show-fact">
                  <span className="show-fact__icon">
                    <Icon name="clock" size={18} />
                  </span>
                  <div>
                    <small>Runtime</small>
                    <strong>
                      {movie.duration_minutes > 0
                        ? formatDuration(movie.duration_minutes)
                        : 'Not listed'}
                    </strong>
                  </div>
                </div>
                <div className="show-fact">
                  <span className="show-fact__icon">
                    <Icon name="film" size={18} />
                  </span>
                  <div>
                    <small>Availability</small>
                    <strong>Browse only</strong>
                    <span className="show-fact__sub">No showtimes scheduled</span>
                  </div>
                </div>
              </>
            )}
          </div>

          {!bookable ? (
            <div className="catalogue-only-banner">
              <span className="catalogue-only-banner__icon">
                <Icon name="film" size={18} />
              </span>
              <div>
                <strong>This title is in the catalogue, but not on our screens right now.</strong>
                <span>
                  CineReserve features the 50 most popular TMDB films with showtimes and 20
                  bookable seats. Every other title is browse-only — you can still explore its
                  poster, synopsis, cast and crew here.
                </span>
              </div>
            </div>
          ) : null}
        </div>
      </section>

      {bookable ? (
        <div className="booking-layout">
          <section className="panel seat-panel" aria-label="Seat selection">
            <div className="panel__head">
              <div>
                <span className="eyebrow">Step 1</span>
                <h2>Choose your seats</h2>
              </div>
              <span className="live-note">
                {refreshing ? (
                  <>
                    <span className="spinner spinner--small" /> Updating seats…
                  </>
                ) : (
                  <>
                    <span className={`dot ${bookingOpen ? 'dot--green' : 'dot--muted'}`} />{' '}
                    {bookingOpen ? 'Live availability' : 'Booking closed'}
                  </>
                )}
              </span>
            </div>

            {!bookingOpen ? (
              <div className="inline-alert inline-alert--warning" role="status">
                <Icon name="lock" size={16} />
                <span>
                  Booking is closed for this show — it started on {formatShowDate(movie.showtime)} at{' '}
                  {formatShowTime(movie.showtime)} IST. Pick another show to reserve seats.
                </span>
              </div>
            ) : null}

            {soldOut ? (
              <div className="inline-alert inline-alert--warning" role="status">
                <Icon name="info" size={16} />
                <span>
                  This show is housefull — all {seatSummary.total} seats are currently booked. Check
                  back later in case a booking is cancelled.
                </span>
              </div>
            ) : null}

            {notice ? (
              <div
                className={`inline-alert inline-alert--${notice.type === 'error' ? 'error' : 'warning'}`}
                role={notice.type === 'error' ? 'alert' : 'status'}
              >
                <Icon name={notice.type === 'error' ? 'alert' : 'info'} size={16} />
                <span>{notice.message}</span>
              </div>
            ) : null}

            <SeatMap
              seats={seats}
              selectedIds={selectedIds}
              onToggle={toggleSeat}
              disabled={!bookingOpen || submitting}
              maxSeats={price.maxSeats}
            />

            <p className="seat-panel__hint">
              <Icon name="info" size={14} /> Tip: add {price.discountMinSeats} or more seats to a
              single booking to unlock {price.discountPercent}% off.
            </p>
          </section>

          <aside className="panel order-panel" aria-label="Booking summary">
            <div className="panel__head">
              <div>
                <span className="eyebrow">Step 2</span>
                <h2>Review &amp; confirm</h2>
              </div>
            </div>

            <div className="order-block">
              <span className="order-label">Booking as</span>
              {user ? (
                <div className="booking-as">
                  <span className="avatar">{initials(user.full_name)}</span>
                  <div className="booking-as__text">
                    <strong>{user.full_name}</strong>
                    <small>{user.email}</small>
                  </div>
                  <button
                    type="button"
                    className="link-btn"
                    onClick={onOpenProfile}
                    disabled={submitting}
                  >
                    Change
                  </button>
                </div>
              ) : (
                <button type="button" className="btn btn--ghost btn--block" onClick={onOpenProfile}>
                  <Icon name="user" size={16} /> Choose a booking profile
                </button>
              )}
            </div>

            <div className="order-block">
              <div className="order-row-head">
                <span className="order-label">Your seats</span>
                <span className="order-count">
                  {selectedIds.length} / {price.maxSeats}
                </span>
              </div>
              {selectedSeats.length === 0 ? (
                <p className="order-empty">No seats selected yet. Tap seats on the map to begin.</p>
              ) : (
                <div className="seat-chips">
                  {selectedSeats.map((seat) => (
                    <button
                      key={seat.id}
                      type="button"
                      className="seat-chip"
                      onClick={() => removeSeat(seat.id)}
                      disabled={submitting}
                      aria-label={`Remove seat ${seat.seat_number}`}
                      title={`Remove ${seat.seat_number}`}
                    >
                      {seat.seat_number}
                      <Icon name="close" size={12} />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="price-box">
              <div className="price-row">
                <span>
                  Tickets ({selectedSeats.length} × {formatINR(price.pricePerSeat)})
                </span>
                <span>{formatINR(price.subtotal)}</span>
              </div>
              <div className={`price-row${price.appliedDiscountPercent ? ' price-row--discount' : ''}`}>
                <span>
                  Discount
                  {price.appliedDiscountPercent ? ` (${price.appliedDiscountPercent}% off)` : ''}
                </span>
                <span>
                  {price.appliedDiscountPercent ? `− ${formatINR(price.discount)}` : '—'}
                </span>
              </div>
              <div className="price-row price-row--total">
                <span>Total payable</span>
                <strong>{formatINR(price.total)}</strong>
              </div>
            </div>

            {bookingOpen && price.seatsNeededForDiscount > 0 && selectedSeats.length > 0 ? (
              <p className="discount-hint">
                <Icon name="sparkle" size={15} />
                <span>
                  Add {price.seatsNeededForDiscount} more{' '}
                  {price.seatsNeededForDiscount === 1 ? 'seat' : 'seats'} to get{' '}
                  {price.discountPercent}% off your booking.
                </span>
              </p>
            ) : null}

            {price.appliedDiscountPercent > 0 ? (
              <p className="discount-hint discount-hint--success">
                <Icon name="check" size={15} />
                <span>
                  {price.appliedDiscountPercent}% group discount applied — you save{' '}
                  {formatINR(price.discount)}!
                </span>
              </p>
            ) : null}

            <button
              type="button"
              className="btn btn--primary btn--block btn--large"
              onClick={handleConfirm}
              disabled={selectedIds.length === 0 || submitting || !bookingOpen}
            >
              {submitting ? <span className="spinner spinner--small spinner--dark" /> : null}
              <span>{confirmLabel}</span>
            </button>

            <p className="order-fine">
              <Icon name="lock" size={13} /> Seats are reserved atomically in the database when you
              confirm. Final prices are always recalculated on the server.
            </p>
          </aside>
        </div>
      ) : (
        <section className="catalogue-cta" aria-label="Explore bookable shows">
          <div>
            <span className="eyebrow">Now booking</span>
            <h2>Want to see something on the big screen?</h2>
            <p>
              {isTmdb
                ? 'Only the most popular TMDB titles are featured as bookable shows in this demo.'
                : 'This title is in our catalogue without scheduled showtimes.'}{' '}
              Explore the shows that are booking right now — every seat is ₹150, with 15% off when
              you book four or more together.
            </p>
          </div>
          <div className="catalogue-cta__actions">
            <Link to="/catalogue?bookable=true" className="btn btn--primary">
              <Icon name="ticket" size={16} /> Bookable shows
            </Link>
            <Link to="/catalogue" className="btn btn--ghost">
              <Icon name="film" size={16} /> Browse catalogue
            </Link>
          </div>
        </section>
      )}

      {bookable || isTmdb ? <MovieFacts movie={movie} /> : null}

      {hasCredits ? (
        <CreditsSection
          key={movie.id}
          summary={creditsSummary}
          credits={credits}
          loading={creditsLoading}
          error={creditsError}
          onRetry={() => setCreditsTick((tick) => tick + 1)}
        />
      ) : null}
    </div>
  )
}
