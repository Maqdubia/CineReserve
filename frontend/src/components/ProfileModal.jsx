import { useEffect, useState } from 'react'
import { createUser } from '../api'
import { initials } from '../utils/format'
import { Icon } from './Icons'

/**
 * Lightweight profile switcher. CineReserve's demo API has no passwords:
 * a booking is attached to whichever profile is selected here.
 */
export default function ProfileModal({ open, users, currentUser, onSelect, onCreated, onClose }) {
  const [mode, setMode] = useState('list') // 'list' | 'create'
  const [form, setForm] = useState({ full_name: '', email: '', phone: '' })
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!open) return undefined
    setMode('list')
    setForm({ full_name: '', email: '', phone: '' })
    setSubmitting(false)
    setError(null)
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKeyDown)
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [open, onClose])

  if (!open) return null

  function updateField(field) {
    return (event) => setForm((previous) => ({ ...previous, [field]: event.target.value }))
  }

  async function handleCreate(event) {
    event.preventDefault()
    if (submitting) return
    setError(null)
    if (form.full_name.trim().length < 2) {
      setError('Please enter your full name (at least 2 characters).')
      return
    }
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) {
      setError('Please enter a valid email address.')
      return
    }
    setSubmitting(true)
    try {
      const created = await createUser({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
      })
      onCreated(created)
    } catch (err) {
      setError(err.message || 'Could not create the profile. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="modal profile-modal" role="dialog" aria-modal="true" aria-labelledby="profile-modal-title">
        <div className="modal__head">
          <div>
            <span className="eyebrow">Booking profile</span>
            <h2 id="profile-modal-title">{mode === 'list' ? "Who's booking?" : 'Create a profile'}</h2>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close profile dialog">
            <Icon name="close" size={18} />
          </button>
        </div>

        {mode === 'list' ? (
          <>
            <p className="modal__lead">
              Choose the profile that bookings and ticket history should belong to.
            </p>
            <ul className="profile-list">
              {users.map((profile) => {
                const isCurrent = currentUser?.id === profile.id
                return (
                  <li key={profile.id}>
                    <button
                      type="button"
                      className={`profile-option${isCurrent ? ' is-selected' : ''}`}
                      onClick={() => onSelect(profile)}
                    >
                      <span className="avatar avatar--large">{initials(profile.full_name)}</span>
                      <span className="profile-option__text">
                        <strong>{profile.full_name}</strong>
                        <small>{profile.email}</small>
                      </span>
                      {isCurrent ? (
                        <span className="profile-option__check">
                          <Icon name="check" size={16} />
                        </span>
                      ) : (
                        <Icon name="arrowRight" size={16} className="profile-option__arrow" />
                      )}
                    </button>
                  </li>
                )
              })}
              {users.length === 0 ? (
                <li className="profile-list__empty">No profiles yet. Create the first one below.</li>
              ) : null}
            </ul>
            <button type="button" className="btn btn--ghost btn--block" onClick={() => { setMode('create'); setError(null) }}>
              + New profile
            </button>
          </>
        ) : (
          <form className="profile-form" onSubmit={handleCreate} noValidate>
            <p className="modal__lead">No passwords or OTPs — just the details we print on your ticket.</p>
            <label className="field">
              <span>Full name</span>
              <input
                type="text"
                name="full_name"
                value={form.full_name}
                onChange={updateField('full_name')}
                placeholder="e.g. Ananya Verma"
                maxLength={120}
                autoComplete="name"
                autoFocus
                required
              />
            </label>
            <label className="field">
              <span>Email</span>
              <input
                type="email"
                name="email"
                value={form.email}
                onChange={updateField('email')}
                placeholder="you@example.com"
                maxLength={254}
                autoComplete="email"
                required
              />
            </label>
            <label className="field">
              <span>
                Phone <em>(optional)</em>
              </span>
              <input
                type="tel"
                name="phone"
                value={form.phone}
                onChange={updateField('phone')}
                placeholder="10-digit mobile number"
                maxLength={20}
                autoComplete="tel"
              />
            </label>
            {error ? (
              <div className="inline-alert inline-alert--error" role="alert">
                <Icon name="alert" size={16} />
                <span>{error}</span>
              </div>
            ) : null}
            <div className="profile-form__actions">
              <button type="button" className="btn btn--ghost" onClick={() => { setMode('list'); setError(null) }} disabled={submitting}>
                Back to profiles
              </button>
              <button type="submit" className="btn btn--primary" disabled={submitting}>
                {submitting ? 'Creating…' : 'Create & select'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
