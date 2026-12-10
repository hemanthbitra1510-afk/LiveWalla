import Icon from './Icon'

/** Brand mark + product name, shown at the top left of every screen. */
export function Brand({ sub }) {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true"><Icon name="video" size={22} /></span>
      <span className="brand-text">
        <strong>Live Walla</strong>
        {sub && <span>{sub}</span>}
      </span>
    </div>
  )
}

/** Attribution — quiet, but present on every screen. */
export function Credit({ className = '' }) {
  return (
    <div className={`credit ${className}`}>
      Designed &amp; Developed by <strong>Hemanth</strong>
      <span>© 2026 Noris Solutions Pvt. Ltd. All Rights Reserved.</span>
    </div>
  )
}

/** Two-letter initials in a round badge. */
export function Avatar({ name, size }) {
  const initials = (name || '?')
    .trim().split(/\s+/).slice(0, 2)
    .map((w) => w[0]).join('').toUpperCase()
  return <span className={`avatar${size ? ` ${size}` : ''}`} aria-hidden="true">{initials}</span>
}

/** Glass title bar at the top of each page: title, one-line summary, actions. */
export function PageHead({ title, children, actions }) {
  return (
    <div className="page-head">
      <div className="page-title">
        <h1>{title}</h1>
        {children && <p>{children}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  )
}
