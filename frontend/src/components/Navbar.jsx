import { Link, NavLink } from 'react-router-dom'
import { Icon } from './Icons'
import { initials } from '../utils/format'

export default function Navbar({ user, onOpenProfile }) {
  return (
    <header className="navbar">
      <div className="container navbar__inner">
        <Link to="/" className="brand" aria-label="CineReserve home">
          <span className="brand__mark">
            <Icon name="ticket" size={21} />
          </span>
          <span className="brand__text">
            CINE<span>RESERVE</span>
          </span>
        </Link>

        <nav className="navbar__links" aria-label="Primary navigation">
          <NavLink to="/" end className={({ isActive }) => `nav-link${isActive ? ' is-active' : ''}`}>
            Movies
          </NavLink>
          <NavLink to="/catalogue" className={({ isActive }) => `nav-link${isActive ? ' is-active' : ''}`}>
            Catalogue
          </NavLink>
          <NavLink to="/bookings" className={({ isActive }) => `nav-link${isActive ? ' is-active' : ''}`}>
            My Bookings
          </NavLink>
        </nav>

        <button
          type="button"
          className="profile-pill"
          onClick={onOpenProfile}
          aria-label={user ? `Current profile: ${user.full_name}. Click to switch profile` : 'Choose a booking profile'}
        >
          <span className="avatar">{user ? initials(user.full_name) : <Icon name="user" size={15} />}</span>
          <span className="profile-pill__text">
            <strong>{user ? user.full_name : 'Choose profile'}</strong>
            <small>{user ? 'Booking profile' : 'Tap to select'}</small>
          </span>
          <Icon name="chevronDown" size={15} className="profile-pill__chevron" />
        </button>
      </div>
    </header>
  )
}
