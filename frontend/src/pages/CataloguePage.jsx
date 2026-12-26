import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getCatalogue, getCatalogueFilters } from '../api'
import { Icon } from '../components/Icons'
import Poster from '../components/Poster'
import { formatDuration, formatNumber } from '../utils/format'

const PAGE_SIZE = 24
const SEARCH_DEBOUNCE_MS = 380

const FALLBACK_SORTS = [
  { value: 'popularity', label: 'Most popular' },
  { value: 'rating', label: 'Highest rated' },
  { value: 'votes', label: 'Most voted' },
  { value: 'release_date', label: 'Newest releases' },
  { value: 'title', label: 'A to Z' },
  { value: 'showtime', label: 'Next showtime' },
]

const BOOKABLE_OPTIONS = [
  { value: '', label: 'All titles' },
  { value: 'true', label: 'Bookable now' },
  { value: 'false', label: 'Browse only' },
]

function CatalogueCard({ movie }) {
  const bookable = movie.is_bookable
  const open = bookable && movie.is_booking_open
  const available = movie.available_seats ?? 0
  const soldOut = open && available === 0

  let availability
  if (!bookable) {
    availability = (
      <span className="cat-card__note">
        <Icon name="film" size={13} /> Browse only
      </span>
    )
  } else if (!open) {
    availability = (
      <span className="seats-note seats-note--closed">
        <Icon name="lock" size={13} /> Show started
      </span>
    )
  } else if (soldOut) {
    availability = <span className="seats-note seats-note--full">Housefull</span>
  } else {
    const fewLeft = available <= 5
    availability = (
      <span className={`seats-note${fewLeft ? ' seats-note--few' : ''}`}>
        <span className={`dot ${fewLeft ? 'dot--amber' : 'dot--green'}`} />
        {available} of {movie.total_seats} seats free
      </span>
    )
  }

  let ribbon
  if (bookable) {
    ribbon = (
      <span className={`cat-card__ribbon${open ? '' : ' cat-card__ribbon--muted'}`}>
        {open ? 'Now booking' : 'Show started'}
      </span>
    )
  } else {
    ribbon = <span className="cat-card__ribbon cat-card__ribbon--catalogue">Catalogue</span>
  }

  const genres = (movie.genres || [])
    .filter((genre) => genre && genre !== 'Uncategorised')
    .slice(0, 3)
  const meta = [
    movie.duration_minutes ? formatDuration(movie.duration_minutes) : null,
    movie.language,
    movie.vote_count ? `${formatNumber(movie.vote_count)} votes` : null,
  ].filter(Boolean)
  const rating = Number(movie.rating)
  const showRating = movie.vote_count > 0

  return (
    <article className="cat-card">
      <Link
        to={`/movies/${movie.id}`}
        className="cat-card__poster"
        aria-label={`${movie.title} — view details`}
      >
        <Poster movie={movie} />
        {showRating ? (
          <span className="rating-badge">
            <Icon name="star" size={13} /> {rating.toFixed(1)}
          </span>
        ) : null}
      </Link>

      <div className="cat-card__body">
        <div className="cat-card__topline">
          {ribbon}
          {movie.year ? <span className="cat-card__year">{movie.year}</span> : null}
        </div>
        <h3 className="cat-card__title">
          <Link to={`/movies/${movie.id}`}>{movie.title}</Link>
        </h3>
        {movie.original_title && movie.original_title !== movie.title ? (
          <p className="cat-card__original">{movie.original_title}</p>
        ) : null}
        <p className="cat-card__meta">{meta.join(' · ')}</p>
        {genres.length > 0 ? (
          <div className="cat-card__genres">
            {genres.map((genre) => (
              <span className="mini-chip" key={genre}>
                {genre}
              </span>
            ))}
          </div>
        ) : null}
        <p className="cat-card__overview">{movie.description}</p>

        <div className="cat-card__footer">
          {availability}
          <Link
            to={`/movies/${movie.id}`}
            className={`btn btn--small ${open && !soldOut ? 'btn--primary' : 'btn--dark'}`}
          >
            {bookable ? (open && !soldOut ? 'Book tickets' : 'View show') : 'Details'}
          </Link>
        </div>
      </div>
    </article>
  )
}

function CatalogueSkeleton() {
  return (
    <div className="catalogue-grid" aria-hidden="true">
      {Array.from({ length: 12 }, (_, index) => (
        <div className="movie-card movie-card--skeleton" key={index}>
          <div className="skeleton skeleton--poster-card" />
          <div className="movie-card__body">
            <span className="skeleton skeleton--line skeleton--w70" />
            <span className="skeleton skeleton--line skeleton--w50" />
            <span className="skeleton skeleton--line skeleton--w80" />
            <span className="skeleton skeleton--line skeleton--w60" />
          </div>
        </div>
      ))}
    </div>
  )
}

/** Compact page list: 1 … 4 5 6 … 201 */
function paginationItems(current, total) {
  const wanted = new Set([1, total, current - 1, current, current + 1])
  if (current <= 3) [2, 3, 4].forEach((page) => wanted.add(page))
  if (current >= total - 2) [total - 1, total - 2, total - 3].forEach((page) => wanted.add(page))
  const pages = [...wanted].filter((page) => page >= 1 && page <= total).sort((a, b) => a - b)
  const items = []
  let previous = 0
  pages.forEach((page) => {
    if (page - previous > 1) items.push({ type: 'gap', key: `gap-${previous}` })
    items.push({ type: 'page', value: page, key: `page-${page}` })
    previous = page
  })
  return items
}

function Pagination({ page, totalPages, onChange }) {
  if (totalPages <= 1) return null
  const items = paginationItems(page, totalPages)
  return (
    <nav className="catalogue-pagination" aria-label="Catalogue pages">
      <button
        type="button"
        className="page-btn page-btn--nav"
        onClick={() => onChange(page - 1)}
        disabled={page <= 1}
      >
        <Icon name="arrowLeft" size={15} /> Prev
      </button>
      <div className="page-btn-group">
        {items.map((item) =>
          item.type === 'gap' ? (
            <span className="page-gap" key={item.key} aria-hidden="true">
              …
            </span>
          ) : (
            <button
              key={item.key}
              type="button"
              className={`page-btn${item.value === page ? ' is-active' : ''}`}
              onClick={() => onChange(item.value)}
              aria-label={`Page ${item.value}`}
              aria-current={item.value === page ? 'page' : undefined}
            >
              {item.value}
            </button>
          ),
        )}
      </div>
      <button
        type="button"
        className="page-btn page-btn--nav"
        onClick={() => onChange(page + 1)}
        disabled={page >= totalPages}
      >
        Next <Icon name="arrowRight" size={15} />
      </button>
    </nav>
  )
}

export default function CataloguePage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [filters, setFilters] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reloadTick, setReloadTick] = useState(0)
  const [searchInput, setSearchInput] = useState(searchParams.get('search') || '')
  const resultsRef = useRef(null)

  const urlSearch = searchParams.get('search') || ''
  const genre = searchParams.get('genre') || ''
  const language = searchParams.get('language') || ''
  const sort = searchParams.get('sort') || 'popularity'
  const bookable = searchParams.get('bookable') || ''
  const page = Math.max(Number.parseInt(searchParams.get('page') || '1', 10) || 1, 1)
  const queryKey = searchParams.toString()

  const updateParams = useCallback(
    (patch, { replace = false, scroll = false } = {}) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous)
          Object.entries(patch).forEach(([key, value]) => {
            if (value === undefined || value === null || value === '') next.delete(key)
            else next.set(key, String(value))
          })
          return next
        },
        { replace },
      )
      if (scroll) {
        window.setTimeout(
          () => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
          0,
        )
      }
    },
    [setSearchParams],
  )

  // Keep the input in sync with the URL (back/forward, home search box, clear).
  useEffect(() => {
    setSearchInput(urlSearch)
  }, [urlSearch])

  // Debounced search-as-you-type (Enter / the Search button commits immediately).
  useEffect(() => {
    const trimmed = searchInput.trim()
    if (trimmed === urlSearch) return undefined
    const timer = window.setTimeout(() => {
      updateParams({ search: trimmed, page: '' }, { replace: true })
    }, SEARCH_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [searchInput, urlSearch, updateParams])

  // Filter facets (genres, languages, sort options, totals).
  useEffect(() => {
    let cancelled = false
    getCatalogueFilters()
      .then((payload) => {
        if (!cancelled) setFilters(payload)
      })
      .catch(() => {
        // The catalogue itself still works with fallback sort options.
      })
    return () => {
      cancelled = true
    }
  }, [reloadTick])

  // Fetch the current page whenever the URL query changes.
  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    const params = Object.fromEntries(new URLSearchParams(queryKey))
    getCatalogue({ ...params, page_size: PAGE_SIZE })
      .then((payload) => {
        if (!cancelled) setResult(payload)
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message || 'Could not load the catalogue. Please try again.')
          setResult(null)
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [queryKey, reloadTick])

  const sorts = filters?.sorts?.length ? filters.sorts : FALLBACK_SORTS
  const totals = filters?.totals || null
  const quickGenres = useMemo(
    () =>
      (filters?.genres || [])
        .filter((item) => item.name && item.name !== 'Uncategorised')
        .slice()
        .sort((a, b) => b.count - a.count)
        .slice(0, 9),
    [filters],
  )

  const hasActiveFilters = Boolean(
    urlSearch || genre || language || bookable || sort !== 'popularity' || page > 1,
  )

  function handleSearchSubmit(event) {
    event.preventDefault()
    updateParams({ search: searchInput.trim(), page: '' })
  }

  function clearFilters() {
    setSearchInput('')
    setSearchParams(new URLSearchParams())
  }

  function goToPage(nextPage) {
    if (nextPage === page) return
    updateParams({ page: nextPage <= 1 ? '' : nextPage }, { scroll: true })
  }

  const start = result && result.count > 0 ? (result.page - 1) * result.page_size + 1 : 0
  const end = result && result.count > 0 ? start + result.results.length - 1 : 0

  return (
    <div className="catalogue-page">
      <section className="catalogue-hero">
        <div className="container catalogue-hero__inner">
          <span className="eyebrow">
            <Icon name="film" size={14} /> TMDB 5000 catalogue
          </span>
          <h1>Explore every film</h1>
          <p>
            {totals ? (
              <>
                Browse all <strong>{formatNumber(totals.all)}</strong> titles —{' '}
                <strong>{formatNumber(totals.tmdb)}</strong> imported from the TMDB 5000 archive
                plus <strong>{formatNumber(totals.seeded)}</strong> CineReserve originals.{' '}
                <strong>{formatNumber(totals.bookable)}</strong> are booking right now.
              </>
            ) : (
              <>
                Search, filter and sort the TMDB 5000 archive alongside the CineReserve demo
                shows. Titles marked <strong>Now booking</strong> have live seats you can reserve.
              </>
            )}
          </p>
        </div>
      </section>

      <div className="container catalogue-body">
        <section className="catalogue-controls" aria-label="Search and filter the catalogue">
          <form className="catalogue-search" role="search" onSubmit={handleSearchSubmit}>
            <div className="catalogue-search__field">
              <span className="catalogue-search__icon" aria-hidden="true">
                <Icon name="search" size={18} />
              </span>
              <input
                type="search"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="Search movies by title or tagline…"
                aria-label="Search the catalogue"
                maxLength={100}
                autoComplete="off"
              />
              {searchInput ? (
                <button
                  type="button"
                  className="catalogue-search__clear"
                  onClick={() => {
                    setSearchInput('')
                    updateParams({ search: '', page: '' })
                  }}
                  aria-label="Clear search"
                >
                  <Icon name="close" size={15} />
                </button>
              ) : null}
            </div>
            <button type="submit" className="btn btn--primary btn--small">
              Search
            </button>
          </form>

          <div className="catalogue-filters">
            <label className="catalogue-select">
              <span>Genre</span>
              <select
                value={genre}
                onChange={(event) => updateParams({ genre: event.target.value, page: '' })}
              >
                <option value="">All genres</option>
                {(filters?.genres || []).map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.name} ({formatNumber(item.count)})
                  </option>
                ))}
              </select>
            </label>

            <label className="catalogue-select">
              <span>Language</span>
              <select
                value={language}
                onChange={(event) => updateParams({ language: event.target.value, page: '' })}
              >
                <option value="">All languages</option>
                {(filters?.languages || []).map((item) => (
                  <option key={item.code} value={item.code}>
                    {item.name} ({formatNumber(item.count)})
                  </option>
                ))}
              </select>
            </label>

            <label className="catalogue-select">
              <span>Sort by</span>
              <select
                value={sorts.some((item) => item.value === sort) ? sort : 'popularity'}
                onChange={(event) =>
                  updateParams({
                    sort: event.target.value === 'popularity' ? '' : event.target.value,
                    page: '',
                  })
                }
              >
                {sorts.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>

            <div className="catalogue-toggle">
              <span className="catalogue-toggle__label">Show</span>
              <div className="segmented" role="group" aria-label="Filter by booking status">
                {BOOKABLE_OPTIONS.map((option) => (
                  <button
                    key={option.value || 'all'}
                    type="button"
                    className={`segmented__btn${bookable === option.value ? ' is-active' : ''}`}
                    aria-pressed={bookable === option.value}
                    onClick={() => updateParams({ bookable: option.value, page: '' })}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {quickGenres.length > 0 ? (
            <div className="quick-genres" aria-label="Popular genres">
              <span className="quick-genres__label">Popular genres</span>
              {quickGenres.map((item) => (
                <button
                  key={item.name}
                  type="button"
                  className={`quick-genre${genre === item.name ? ' is-active' : ''}`}
                  aria-pressed={genre === item.name}
                  onClick={() =>
                    updateParams({ genre: genre === item.name ? '' : item.name, page: '' })
                  }
                >
                  {item.name}
                </button>
              ))}
            </div>
          ) : null}
        </section>

        <div className="catalogue-results" ref={resultsRef}>
          <div className="catalogue-results__head">
            <p aria-live="polite">
              {loading && !result ? (
                'Loading catalogue…'
              ) : result ? (
                result.count > 0 ? (
                  <>
                    Showing <strong>{formatNumber(start)}–{formatNumber(end)}</strong> of{' '}
                    <strong>{formatNumber(result.count)}</strong> titles
                  </>
                ) : (
                  'No titles found'
                )
              ) : (
                'Catalogue'
              )}
            </p>
            {hasActiveFilters ? (
              <button type="button" className="link-btn" onClick={clearFilters}>
                <Icon name="close" size={14} /> Clear filters
              </button>
            ) : null}
          </div>

          {loading ? (
            <CatalogueSkeleton />
          ) : error ? (
            <div className="state-card">
              <span className="state-card__icon state-card__icon--error">
                <Icon name="alert" size={28} />
              </span>
              <h2>We couldn&apos;t load the catalogue</h2>
              <p>{error}</p>
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => setReloadTick((tick) => tick + 1)}
              >
                <Icon name="refresh" size={16} /> Try again
              </button>
            </div>
          ) : !result || result.results.length === 0 ? (
            <div className="state-card">
              <span className="state-card__icon">
                <Icon name="search" size={26} />
              </span>
              <h2>No movies match these filters</h2>
              <p>Try a different search, or broaden the genre, language or booking filter.</p>
              <button type="button" className="btn btn--primary" onClick={clearFilters}>
                Clear all filters
              </button>
            </div>
          ) : (
            <>
              <div className="catalogue-grid">
                {result.results.map((movie) => (
                  <CatalogueCard key={movie.id} movie={movie} />
                ))}
              </div>
              <Pagination
                page={result.page}
                totalPages={result.total_pages}
                onChange={goToPage}
              />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
