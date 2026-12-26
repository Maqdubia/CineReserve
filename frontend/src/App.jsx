import { useCallback, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { getUsers } from './api'
import Footer from './components/Footer'
import { Icon } from './components/Icons'
import Navbar from './components/Navbar'
import ProfileModal from './components/ProfileModal'
import BookingDetailPage from './pages/BookingDetailPage'
import BookingsPage from './pages/BookingsPage'
import CataloguePage from './pages/CataloguePage'
import HomePage from './pages/HomePage'
import MovieDetailPage from './pages/MovieDetailPage'
import NotFoundPage from './pages/NotFoundPage'

const PROFILE_STORAGE_KEY = 'cinereserve.profileId'

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

export default function App() {
  const [users, setUsers] = useState([])
  const [user, setUser] = useState(null)
  const [booting, setBooting] = useState(true)
  const [bootError, setBootError] = useState(null)
  const [profileOpen, setProfileOpen] = useState(false)

  const boot = useCallback(async () => {
    setBooting(true)
    setBootError(null)
    try {
      const list = await getUsers()
      setUsers(list)
      const savedId = Number(window.localStorage.getItem(PROFILE_STORAGE_KEY))
      const chosen = list.find((profile) => profile.id === savedId) || list[0] || null
      setUser(chosen)
      if (chosen) window.localStorage.setItem(PROFILE_STORAGE_KEY, String(chosen.id))
    } catch (err) {
      setBootError(err.message || 'Could not reach the CineReserve API.')
    } finally {
      setBooting(false)
    }
  }, [])

  useEffect(() => {
    boot()
  }, [boot])

  const selectProfile = useCallback((profile) => {
    setUser(profile)
    window.localStorage.setItem(PROFILE_STORAGE_KEY, String(profile.id))
    setProfileOpen(false)
  }, [])

  const handleProfileCreated = useCallback(
    (profile) => {
      setUsers((previous) => {
        if (previous.some((item) => item.id === profile.id)) return previous
        return [...previous, profile].sort((a, b) => a.full_name.localeCompare(b.full_name))
      })
      selectProfile(profile)
    },
    [selectProfile],
  )

  const openProfile = useCallback(() => setProfileOpen(true), [])
  const closeProfile = useCallback(() => setProfileOpen(false), [])

  if (booting) {
    return (
      <div className="boot-screen">
        <div className="boot-card">
          <span className="spinner spinner--large" />
          <h1>CineReserve</h1>
          <p>Opening the box office…</p>
        </div>
      </div>
    )
  }

  if (bootError) {
    return (
      <div className="boot-screen">
        <div className="boot-card boot-card--error">
          <span className="boot-card__icon">
            <Icon name="alert" size={26} />
          </span>
          <h1>The box office is offline</h1>
          <p>{bootError}</p>
          <p className="boot-card__hint">
            Make sure MySQL and the Django server are running (<code>python manage.py runserver</code>{' '}
            in <code>backend/</code>), then retry.
          </p>
          <button type="button" className="btn btn--primary" onClick={boot}>
            <Icon name="refresh" size={16} /> Retry connection
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="app-shell">
      <ScrollToTop />
      <Navbar user={user} onOpenProfile={openProfile} />
      <main className="app-main">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/catalogue" element={<CataloguePage />} />
          <Route
            path="/movies/:movieId"
            element={<MovieDetailPage user={user} onOpenProfile={openProfile} />}
          />
          <Route
            path="/bookings"
            element={<BookingsPage user={user} onOpenProfile={openProfile} />}
          />
          <Route path="/bookings/:bookingId" element={<BookingDetailPage />} />
          <Route path="/home" element={<Navigate to="/" replace />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>
      <Footer />
      <ProfileModal
        open={profileOpen}
        users={users}
        currentUser={user}
        onSelect={selectProfile}
        onCreated={handleProfileCreated}
        onClose={closeProfile}
      />
    </div>
  )
}
