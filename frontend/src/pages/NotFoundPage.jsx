import { Link } from 'react-router-dom'
import { Icon } from '../components/Icons'

export default function NotFoundPage() {
  return (
    <div className="container page">
      <div className="state-card not-found">
        <span className="not-found__code">404</span>
        <span className="eyebrow">Lost in the multiplex</span>
        <h1>This screen doesn&apos;t exist</h1>
        <p>The page you were looking for has left the building. Let&apos;s get you back to the movies.</p>
        <Link to="/" className="btn btn--primary">
          <Icon name="arrowLeft" size={16} /> Back to movies
        </Link>
      </div>
    </div>
  )
}
