import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getCatalogueFilters, getMovies } from '../api'
import { Icon } from '../components/Icons'
import Poster from '../components/Poster'
import { formatDuration, formatINR, formatNumber, formatShowDate, formatShowTime } from '../utils/format'

function MovieCard({ movie }) {
  const open = movie.is_booking_open
  const soldOut = open && movie.available_seats === 0
  const fewLeft = open && !soldOut && movie.available_seats <= 5

  let availability
  if (!open) {
    availability = (
      <span className="seats-note seats-note--closed">
        <Icon name="lock" size={13} /> Show started
      </span>
    )
  } else if (soldOut) {
    availability = <span className="seats-note seats-note--full">Housefull</span>
  } else {
    availability = (
      <span className={`seats-note${fewLeft ? ' seats-note--few' : ''}`}>
        <span className={`dot ${fewLeft ? 'dot--amber' : 'dot--green'}`} />
        {movie.available_seats} of {movie.total_seats} seats available
      </span>
    )
  }

  return (
    <article className={`movie-card${open ? '' : ' movie-card--past'}`}>
      <Link to={`/movies/${movie.id}`} className="movie-card__poster" aria-label={`${movie.title} — view show and seats`}>
        <Poster movie={movie} />
        {!open ? (
          <span className="movie-card__overlay">
            <Icon name="lock" size={18} /> Show started
          </span>
        ) : (
          <span className="rating-badge">
            <Icon name="star" size={13} /> {Number(movie.rating).toFixed(1)}
          </span>
        )}
      </Link>

      <div className="movie-card__body">
        <div className="movie-card__title-row">
          <h3>{movie.title}</h3>
          <span className="cert-chip">{movie.certificate}</span>
        </div>
        <p className="movie-card__meta">
          {movie.genre} · {movie.language} · {formatDuration(movie.duration_minutes)}
        </p>
        <div className="movie-card__show">
          <span className="movie-card__date">
            <Icon name="calendar" size={15} /> {formatShowDate(movie.showtime)}
          </span>
          <span className="movie-card__time">
            <Icon name="clock" size={15} /> {formatShowTime(movie.showtime)} IST
          </span>
        </div>
        <p className="movie-card__screen">{movie.screen}</p>
        <div className="movie-card__footer">
          {availability}
          <Link to={`/movies/${movie.id}`} className={`btn btn--small ${open && !soldOut ? 'btn--primary' : 'btn--dark'}`}>
            {open && !soldOut ? 'Book tickets' : 'View show'}
          </Link>
        </div>
      </div>
    </article>
  )
}

function HomeSkeleton() {
  return (
    <>
      <section className="hero hero--skeleton">
        <div className="container hero__inner">
          <div className="hero__content">
            <span className="skeleton skeleton--line skeleton--w30" />
            <span className="skeleton skeleton--title" />
            <span className="skeleton skeleton--title skeleton--w60" />
            <span className="skeleton skeleton--line skeleton--w80" />
            <span className="skeleton skeleton--line skeleton--w70" />
            <span className="skeleton skeleton--button" />
          </div>
          <div className="hero__visual">
            <div className="skeleton skeleton--poster" />
          </div>
        </div>
      </section>
      <section className="section container">
        <div className="movie-grid">
          {Array.from({ length: 6 }, (_, index) => (
            <div className="movie-card movie-card--skeleton" key={index}>
              <div className="skeleton skeleton--poster-card" />
              <div className="movie-card__body">
                <span className="skeleton skeleton--line skeleton--w70" />
                <span className="skeleton skeleton--line skeleton--w50" />
                <span className="skeleton skeleton--line skeleton--w80" />
              </div>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}

function DiscoverBand() {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [totals, setTotals] = useState(null)

  useEffect(() => {
    let cancelled = false
    getCatalogueFilters()
      .then((payload) => {
        if (!cancelled) setTotals(payload.totals || null)
      })
      .catch(() => {
        // Totals are a nice-to-have; the links still work without them.
      })
    return () => {
      cancelled = true
    }
  }, [])

  function handleSubmit(event) {
    event.preventDefault()
    const trimmed = query.trim()
    navigate(trimmed ? `/catalogue?search=${encodeURIComponent(trimmed)}` : '/catalogue')
  }

  return (
    <section className="discover" aria-label="TMDB catalogue">
      <div className="container discover__inner">
        <div>
          <span className="eyebrow">
            <Icon name="globe" size={14} /> TMDB 5000 catalogue
          </span>
          <h2>Looking for something else?</h2>
          <p>
            Explore the full <strong>TMDB 5000</strong> archive alongside our CineReserve originals —{' '}
            {totals ? (
              <>
                <strong>{formatNumber(totals.all)} films</strong>
              </>
            ) : (
              'thousands of films'
            )}{' '}
            with posters, synopses, ratings and full cast &amp; crew.
            {totals ? (
              <>
                {' '}
                <strong>{formatNumber(totals.bookable)}</strong> titles are booking right now.
              </>
            ) : (
              ' Titles marked Now booking have live showtimes and seats you can reserve right now.'
            )}
          </p>
          <div className="discover__actions">
            <Link to="/catalogue?bookable=true" className="btn btn--primary">
              <Icon name="ticket" size={16} /> Bookable now
            </Link>
            <Link to="/catalogue" className="btn btn--ghost">
              Browse all titles <Icon name="arrowRight" size={16} />
            </Link>
          </div>
        </div>

        <div className="discover__panel">
          <span className="discover__panel-title">
            <Icon name="search" size={14} /> Search the catalogue
          </span>
          <form className="discover-form" role="search" onSubmit={handleSubmit}>
            <div className="discover-form__field">
              <Icon name="search" size={16} />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Try “Interstellar”, “Matrix”, “Toy Story”…"
                aria-label="Search the catalogue"
                maxLength={100}
                autoComplete="off"
              />
            </div>
            <button type="submit" className="btn btn--primary btn--small">
              Search
            </button>
          </form>
          <div className="discover-links" aria-label="Catalogue shortcuts">
            <Link to="/catalogue?sort=rating" className="discover-link">
              <Icon name="star" size={13} /> Highest rated
            </Link>
            <Link to="/catalogue?sort=release_date" className="discover-link">
              <Icon name="calendar" size={13} /> Newest releases
            </Link>
            <Link to="/catalogue?genre=Science%20Fiction" className="discover-link">
              Science Fiction
            </Link>
            <Link to="/catalogue?genre=Animation" className="discover-link">
              Animation
            </Link>
            <Link to="/catalogue?language=hi" className="discover-link">
              Hindi cinema
            </Link>
          </div>
        </div>
      </div>
    </section>
  )
}

export default function HomePage() {
  const [movies, setMovies] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setMovies(await getMovies())
    } catch (err) {
      setError(err.message || 'Could not load movies. Please try again.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) return <HomeSkeleton />

  if (error) {
    return (
      <div className="container page">
        <div className="state-card">
          <span className="state-card__icon state-card__icon--error">
            <Icon name="alert" size={28} />
          </span>
          <h1>We couldn&apos;t load the show list</h1>
          <p>{error}</p>
          <button type="button" className="btn btn--primary" onClick={load}>
            <Icon name="refresh" size={17} /> Try again
          </button>
        </div>
      </div>
    )
  }

  if (movies.length === 0) {
    return (
      <div className="container page">
        <div className="state-card">
          <span className="state-card__icon">
            <Icon name="film" size={28} />
          </span>
          <h1>No shows scheduled yet</h1>
          <p>
            Seed the demo box office from the backend folder with{' '}
            <code>python manage.py seed_data</code> and refresh this page.
          </p>
        </div>
      </div>
    )
  }

  const featured =
    movies.find((movie) => movie.is_booking_open && movie.available_seats > 0) ||
    movies.find((movie) => movie.is_booking_open) ||
    movies[0]
  const otherMovies = movies.filter((movie) => movie.id !== featured.id)
  const canBookFeatured = featured.is_booking_open && featured.available_seats > 0

  return (
    <>
      <section className="hero">
        <div className="container hero__inner">
          <div className="hero__content">
            <span className="eyebrow eyebrow--hero">
              <span className="pulse-dot" /> Now showing at CineReserve
            </span>
            <h1 className="hero__title">{featured.title}</h1>
            {featured.tagline ? <p className="hero__tagline">{featured.tagline}</p> : null}

            <div className="meta-chips">
              <span className="chip chip--gold">
                <Icon name="star" size={13} /> {Number(featured.rating).toFixed(1)}
              </span>
              <span className="chip">{featured.certificate}</span>
              <span className="chip">{featured.genre}</span>
              <span className="chip">{featured.language}</span>
              <span className="chip">
                <Icon name="clock" size={13} /> {formatDuration(featured.duration_minutes)}
              </span>
            </div>

            <p className="hero__description">{featured.description}</p>

            <div className="hero__show">
              <div className="hero__show-item">
                <span className="hero__show-label">Next show (IST)</span>
                <strong>{formatShowDate(featured.showtime)}</strong>
                <span>{formatShowTime(featured.showtime)}</span>
              </div>
              <span className="hero__show-divider" aria-hidden="true" />
              <div className="hero__show-item">
                <span className="hero__show-label">Screen</span>
                <strong>{featured.screen}</strong>
                <span>
                  {featured.is_booking_open
                    ? `${featured.available_seats} of ${featured.total_seats} seats free`
                    : 'This show has started'}
                </span>
              </div>
            </div>

            <div className="hero__actions">
              {canBookFeatured ? (
                <Link to={`/movies/${featured.id}`} className="btn btn--primary btn--large">
                  Book tickets <Icon name="arrowRight" size={18} />
                </Link>
              ) : (
                <Link to={`/movies/${featured.id}`} className="btn btn--ghost btn--large">
                  View show details
                </Link>
              )}
              <a href="#showtimes" className="btn btn--ghost btn--large">
                Explore all shows
              </a>
            </div>
          </div>

          <div className="hero__visual">
            <div className="hero__glow" aria-hidden="true" />
            <div className="hero__poster">
              <Poster movie={featured} />
            </div>
            <div className="hero__ticket">
              <span className="hero__ticket-label">Tickets from</span>
              <strong>{formatINR(featured.price_per_seat)}</strong>
              <span>per seat · 20-seat hall</span>
            </div>
          </div>
        </div>
      </section>

      <section className="perks container" aria-label="Booking perks">
        <div className="perk">
          <span className="perk__icon">
            <Icon name="ticket" size={20} />
          </span>
          <div>
            <strong>Flat ₹150 per seat</strong>
            <span>One simple price for every seat, every show.</span>
          </div>
        </div>
        <div className="perk">
          <span className="perk__icon">
            <Icon name="percent" size={20} />
          </span>
          <div>
            <strong>15% off on 4+ seats</strong>
            <span>Book 4, 5 or 6 seats together and save big.</span>
          </div>
        </div>
        <div className="perk">
          <span className="perk__icon">
            <Icon name="seat" size={20} />
          </span>
          <div>
            <strong>Up to 6 seats per booking</strong>
            <span>Reserved instantly. Cancel anytime to release seats.</span>
          </div>
        </div>
      </section>

      <section className="section container" id="showtimes">
        <div className="section__head">
          <div>
            <span className="eyebrow">Currently playing</span>
            <h2 className="section__title">Pick your next show</h2>
          </div>
          <p className="section__note">
            All showtimes are in IST. Seat counts are live — they update with every booking and cancellation.
          </p>
        </div>

        {otherMovies.length > 0 ? (
          <div className="movie-grid">
            {otherMovies.map((movie) => (
              <MovieCard key={movie.id} movie={movie} />
            ))}
          </div>
        ) : (
          <p className="section__empty">More shows are on the way. Check back soon!</p>
        )}

        <div className="showtimes-more">
          <Link to="/catalogue?bookable=true" className="btn btn--ghost">
            See every bookable show ({movies.length}) <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      </section>

      <DiscoverBand />
    </>
  )
}
