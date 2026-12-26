import { Icon } from './Icons'

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container footer__inner">
        <div className="footer__brand">
          <span className="brand__mark brand__mark--small">
            <Icon name="ticket" size={17} />
          </span>
          <span className="brand__text brand__text--small">
            CINE<span>RESERVE</span>
          </span>
        </div>
        <p className="footer__note">
          Flat <strong>₹150</strong> per seat · <strong>15% off</strong> on 4 or more seats · up to{' '}
          <strong>6 seats</strong> per booking · every show has 20 seats
        </p>
        <p className="footer__fine">
          Demo project · React + Vite · Django REST Framework · MySQL 8.4
        </p>
      </div>
    </footer>
  )
}
