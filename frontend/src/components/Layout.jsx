import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../api/auth'
import Tutorial from './Tutorial'

// hideForViewer: viewers only get the Dashboard overview and Live View.
const LINKS = [
  { to: '/',        label: 'Dashboard', icon: '▤', end: true },
  { to: '/live',    label: 'Live View', icon: '◉' },
  { to: '/playback', label: 'Playback', icon: '◷' },
  { to: '/dvrs',    label: 'Recorders', icon: '▤', hideForViewer: true },
  { to: '/cameras', label: 'Cameras',   icon: '▣', hideForViewer: true },
  { to: '/users',   label: 'Users',     icon: '☰', ownerOnly: true },
]

export default function Layout({ children }) {
  const { user, logout, isOwner, isViewer } = useAuth()
  const nav = useNavigate()

  const signOut = async () => { await logout(); nav('/login') }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/logo.png" alt="Live Walla" className="brand-logo" />
          <span className="brand-name">Live Walla</span>
        </div>
        <div className="company">{user?.company}</div>
        <nav className="nav">
          {LINKS
            .filter((l) => (!l.ownerOnly || isOwner) && !(l.hideForViewer && isViewer))
            .map((l) => (
              <NavLink key={l.to} to={l.to} end={l.end}
                className={({ isActive }) => (isActive ? 'active' : '')}>
                <span className="ico">{l.icon}</span>{l.label}
              </NavLink>
            ))}
        </nav>
        <div className="sidebar-foot">
          <div className="small muted">
            Signed in as<br /><strong style={{ color: 'var(--text)' }}>{user?.name}</strong>
          </div>
          <div className="credit">
            Designed &amp; Developed by <strong>Hemanth</strong>
            <span>© 2026 Noris Solutions Pvt. Ltd.</span>
            <span>All Rights Reserved.</span>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="small muted">
            {user?.name} <span className="badge badge-gold" style={{ marginLeft: 6 }}>{user?.role}</span>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={signOut}>Sign out</button>
        </header>
        <main className="content">{children}</main>
      </div>

      <Tutorial />
    </div>
  )
}
