import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../api/auth'
import Tutorial from './Tutorial'
import Icon from './Icon'
import { ThemeToggle } from './Theme'
import { Brand, Avatar, Credit } from './Brand'

// hideForViewer: viewers only get the Dashboard overview and Live View.
const LINKS = [
  { to: '/live',     label: 'Live view' },
  { to: '/playback', label: 'Playback' },
  { to: '/',         label: 'Dashboard', end: true },
  { to: '/dvrs',     label: 'Recorders', hideForViewer: true },
  { to: '/cameras',  label: 'Cameras',   hideForViewer: true },
  { to: '/users',    label: 'Users',     ownerOnly: true },
]

/** The site a camera belongs to, as shown in the Sites menu. */
export const siteOf = (c) => c.location || 'Unassigned'

/* The camera list feeds both the Sites menu and the Live View. */
const CamerasCtx = createContext({ cams: [], loading: true, dropCam: () => {} })
export const useCameras = () => useContext(CamerasCtx)

export default function Layout({ children }) {
  const { user, logout, isOwner, isViewer } = useAuth()
  const nav = useNavigate()
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  const [cams, setCams] = useState([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)          // menu drawer on small screens
  const navRef = useRef(null)
  const [pill, setPill] = useState(null)            // sliding highlight behind the active link

  const signOut = async () => { await logout(); nav('/login') }

  // Refreshed on every page change, so edits on the Cameras page show up.
  useEffect(() => {
    let alive = true
    api.get('/live')
      .then(({ data }) => { if (alive) setCams(data.data || []) })
      .catch(() => {})
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [pathname])

  // Close the drawer after choosing somewhere to go.
  useEffect(() => { setOpen(false) }, [pathname, params])

  // Move the highlight to the active link; CSS eases it there.
  useLayoutEffect(() => {
    const place = () => {
      const a = navRef.current?.querySelector('a.active')
      setPill(a ? { y: a.offsetTop, h: a.offsetHeight } : null)
    }
    place()
    document.fonts?.ready?.then(place)
    window.addEventListener('resize', place)
    return () => window.removeEventListener('resize', place)
  }, [pathname, isOwner, isViewer])

  const sites = useMemo(() => {
    const n = {}
    for (const c of cams) n[siteOf(c)] = (n[siteOf(c)] || 0) + 1
    return Object.entries(n).sort(([a], [b]) => a.localeCompare(b))
  }, [cams])

  // A camera deleted on this page goes at once, without reloading the list.
  const dropCam = useCallback((id) => setCams((cs) => cs.filter((c) => c.id !== id)), [])

  const onLive = pathname === '/live'
  const site = onLive ? params.get('site') || '' : null

  return (
    <CamerasCtx.Provider value={{ cams, loading, dropCam }}>
      <div className={`app-shell${open ? ' nav-open' : ''}`}>
        <aside className="sidebar" aria-label="Menu">
          <div className="sb-brand">
            <Brand sub={user?.company} />
            <button type="button" className="icon-btn sb-close" onClick={() => setOpen(false)} aria-label="Close menu">
              <Icon name="x" size={20} />
            </button>
          </div>

          <nav className="sb-nav" aria-label="Main" ref={navRef}>
            {pill && (
              <span className="sb-pill" aria-hidden="true"
                style={{ transform: `translateY(${pill.y}px)`, height: pill.h }} />
            )}
            {LINKS
              .filter((l) => (!l.ownerOnly || isOwner) && !(l.hideForViewer && isViewer))
              .map((l) => (
                <NavLink key={l.to} to={l.to} end={l.end}
                  className={({ isActive }) => (isActive ? 'active' : '')}>
                  {l.label}
                </NavLink>
              ))}
          </nav>

          {sites.length > 0 && (
            <div className="sb-sites">
              <div className="sb-label">Sites</div>
              <div className="sb-site-list">
                <Link to="/live" className={`sb-site${onLive && !site ? ' on' : ''}`}
                  aria-current={onLive && !site ? 'page' : undefined}>
                  <span>All sites</span><b>{cams.length}</b>
                </Link>
                {sites.map(([name, n]) => (
                  <Link key={name} to={`/live?site=${encodeURIComponent(name)}`}
                    className={`sb-site${site === name ? ' on' : ''}`}
                    aria-current={site === name ? 'page' : undefined}>
                    <span>{name}</span><b>{n}</b>
                  </Link>
                ))}
              </div>
            </div>
          )}

          <div className="sb-foot">
            <div className="sb-user">
              <Avatar name={user?.name} />
              <div className="sb-who" title={user?.email || ''}>
                <strong>{user?.name}</strong>
                <span className="cap">{user?.role}</span>
              </div>
              <ThemeToggle />
              <button type="button" className="icon-btn" onClick={signOut} title="Sign out" aria-label="Sign out">
                <Icon name="log-out" size={19} />
              </button>
            </div>
            <Credit />
          </div>
        </aside>

        <div className="sb-backdrop" onClick={() => setOpen(false)} />

        <div className="main">
          <div className="mobile-bar">
            <button type="button" className="icon-btn" onClick={() => setOpen(true)} aria-label="Open menu">
              <Icon name="menu" size={22} />
            </button>
            <Brand sub={user?.company} />
          </div>
          {/* Keyed by page, so each page eases in when you switch to it. */}
          <main className="content">
            <div className="page-enter" key={pathname}>{children}</div>
          </main>
        </div>

        <Tutorial />
      </div>
    </CamerasCtx.Provider>
  )
}
