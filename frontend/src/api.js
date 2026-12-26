/**
 * Tiny fetch wrapper around the CineReserve REST API.
 *
 * In development Vite proxies "/api" to http://127.0.0.1:8000, so the default
 * base URL works without CORS. For a separately hosted backend set
 * VITE_API_BASE_URL (e.g. http://127.0.0.1:8000/api) in frontend/.env.
 */
const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '')

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'REQUEST_FAILED', details = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function request(path, { method = 'GET', body, headers = {} } = {}) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(
      'Unable to reach the CineReserve server. Please check that the backend is running and try again.',
      { code: 'NETWORK_ERROR' },
    )
  }

  const text = await response.text()
  let payload = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = null
    }
  }

  if (!response.ok) {
    const apiError = payload?.error
    throw new ApiError(apiError?.message || `Request failed with status ${response.status}.`, {
      status: response.status,
      code: apiError?.code || 'REQUEST_FAILED',
      details: apiError?.details || null,
    })
  }
  return payload
}

// --- Movies & seats --------------------------------------------------------
export const getMovies = () => request('/movies/')
export const getMovie = (movieId) => request(`/movies/${movieId}/`)
export const getMovieSeats = (movieId) => request(`/movies/${movieId}/seats/`)

// --- Catalogue (TMDB 5000 + demo shows) ------------------------------------
export const getCatalogueFilters = () => request('/catalogue/filters/')
export const getCatalogueMovie = (movieId) => request(`/catalogue/${movieId}/`)
export const getCatalogueCredits = (movieId) => request(`/catalogue/${movieId}/credits/`)

/** Build a query string for GET /api/catalogue/ (omits empty values). */
export function getCatalogue(params = {}) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  })
  const qs = query.toString()
  return request(`/catalogue/${qs ? `?${qs}` : ''}`)
}

// --- Users -----------------------------------------------------------------
export const getUsers = () => request('/users/')
export const createUser = (profile) => request('/users/', { method: 'POST', body: profile })

// --- Bookings --------------------------------------------------------------
export const createBooking = (payload, idempotencyKey) =>
  request('/bookings/', {
    method: 'POST',
    body: payload,
    // One key per distinct submission attempt: retries of the same attempt
    // (e.g. after a network error) reuse it, so the server never double-books.
    headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {},
  })

export const getBooking = (bookingId) => request(`/bookings/${bookingId}/`)
export const cancelBooking = (bookingId) =>
  request(`/bookings/${bookingId}/cancel/`, { method: 'POST' })
export const getUserBookings = (userId) => request(`/users/${userId}/bookings/`)

/** Generates a unique idempotency key for one booking submission attempt. */
export function newIdempotencyKey() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
}
