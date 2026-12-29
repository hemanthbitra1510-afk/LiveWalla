import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Link, useSearchParams } from 'react-router-dom'
import { api, errorText } from '../api/client'
import { useAuth } from '../api/auth'
import { useToast } from '../components/Toast'
import Confirm from '../components/Confirm'
import CameraTile from '../components/CameraTile'
import CameraStage from '../components/CameraStage'
import { PageHead } from '../components/Brand'
import Icon from '../components/Icon'
import { useCameras, siteOf } from '../components/Layout'
import {
  enterFullscreen, exitFullscreen, fullscreenElement, toggleFullscreen, useFullscreen,
} from '../components/fullscreen'

const SIZES = [
  { n: 1, k: 1, cls: 'g1' }, { n: 4, k: 2, cls: 'g2' },
  { n: 9, k: 3, cls: 'g3' }, { n: 16, k: 4, cls: 'g4' },
]

export default function LiveView() {
  const { isViewer, isOwner } = useAuth()
  const { cams, loading, dropCam } = useCameras()
  const { push } = useToast()
  const [params] = useSearchParams()
  const site = params.get('site') || ''          // chosen in the Sites menu; '' = every site
  const [q, setQ] = useState('')
  const [size, setSize] = useState(SIZES[2])
  const [showAct, setShowAct] = useState(false)   // activity panel: only when asked for
  const wallRef = useRef(null)
  const wallFull = useFullscreen(wallRef)

  // Ease the wall in when the site or grid changes. The players stay mounted,
  // so streams keep running instead of reloading.
  const settled = useRef(false)
  useEffect(() => {
    if (!settled.current) { settled.current = true; return }
    wallRef.current?.animate?.(
      [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }],
      { duration: 340, easing: 'cubic-bezier(.2, .7, .2, 1)' })
  }, [site, size, showAct])

  const inSite = useMemo(() => cams.filter((c) => !site || siteOf(c) === site), [cams, site])

  const groups = useMemo(() => {
    const text = q.trim().toLowerCase()
    const by = {}
    for (const c of inSite) {
      if (text && !c.name.toLowerCase().includes(text) &&
          !(c.location || '').toLowerCase().includes(text)) continue
      ;(by[siteOf(c)] = by[siteOf(c)] || []).push(c)
    }
    return Object.entries(by).sort(([a], [b]) => a.localeCompare(b))
  }, [inSite, q])

  const shown = groups.reduce((n, [, list]) => n + list.length, 0)
  const siteCount = new Set(cams.map(siteOf)).size

  // One camera full screen, sliding through every camera on the wall in order.
  const stageRef = useRef(null)
  const [stageId, setStageId] = useState(null)
  const order = useMemo(() => groups.flatMap(([, list]) => list), [groups])

  const openStage = useCallback((cam) => {
    flushSync(() => setStageId(cam.id))       // on screen before it goes full screen
    // Inside the click, as browsers require. When the whole wall is already
    // full screen, the camera simply covers it.
    if (!fullscreenElement()) enterFullscreen(stageRef.current)
  }, [])

  const closeStage = useCallback(() => {
    if (fullscreenElement() === stageRef.current) exitFullscreen()
    setStageId(null)
  }, [])

  // Esc (or the browser's own control) left full screen: close the camera too.
  const stageOpen = stageId != null
  useEffect(() => {
    if (!stageOpen) return
    const sync = () => { if (!fullscreenElement()) setStageId(null) }
    document.addEventListener('fullscreenchange', sync)
    document.addEventListener('webkitfullscreenchange', sync)
    return () => {
      document.removeEventListener('fullscreenchange', sync)
      document.removeEventListener('webkitfullscreenchange', sync)
    }
  }, [stageOpen])

  // Deleting, as on the Cameras page: owners only, and only once confirmed.
  const [doomed, setDoomed] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const askDelete = useCallback((cam) => {
    if (fullscreenElement()) exitFullscreen()   // the question opens outside it
    setDoomed(cam)
  }, [])
  const remove = async () => {
    setDeleting(true)
    try {
      await api.delete(`/cameras/${doomed.id}`)
      push('Camera deleted'); dropCam(doomed.id); setDoomed(null)
    } catch (e) { push(errorText(e), 'error') } finally { setDeleting(false) }
  }

  if (loading) return <div className="loading"><div className="spinner" />Loading cameras…</div>

  const summary = (
    <>
      <i className="live-pip" />
      {inSite.length} camera{inSite.length === 1 ? '' : 's'}
      {!site && siteCount > 1 && ` · ${siteCount} sites`}
      {q && ` · ${shown} match${shown === 1 ? '' : 'es'}`}
    </>
  )

  const actions = cams.length > 0 && (
    <>
      <div className="input-icon head-search">
        <Icon name="search" size={17} />
        <input className="form-control" placeholder="Search cameras" aria-label="Search cameras"
          value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="grid-pick" role="group" aria-label="Cameras per page">
        {SIZES.map((s) => (
          <button key={s.n} type="button" className={size.n === s.n ? 'on' : ''}
            aria-pressed={size.n === s.n} title={`${s.n} camera${s.n === 1 ? '' : 's'} per page`}
            onClick={() => setSize(s)}>
            {s.k} × {s.k}
          </button>
        ))}
      </div>
      {!isViewer && (
        <button type="button" className={`icon-btn boxed${showAct ? ' on' : ''}`}
          onClick={() => setShowAct((v) => !v)} aria-pressed={showAct}
          title={showAct ? 'Hide recent activity' : 'Show recent activity'}
          aria-label={showAct ? 'Hide recent activity' : 'Show recent activity'}>
          <Icon name="activity" size={18} />
        </button>
      )}
      <button type="button" className="icon-btn boxed" onClick={() => toggleFullscreen(wallRef.current)}
        title={wallFull ? 'Exit full screen' : 'Full screen'}
        aria-label={wallFull ? 'Exit full screen' : 'Show the cameras full screen'}>
        <Icon name={wallFull ? 'minimize' : 'maximize'} size={18} />
      </button>
    </>
  )

  return (
    <div className="page-stack">
      <PageHead title={site || 'All sites'} actions={actions}>{summary}</PageHead>

      {cams.length === 0 ? (
        <div className="card empty">
          <div className="empty-ico"><Icon name="cctv" size={26} /></div>
          <h3>No cameras yet</h3>
          <p className="muted">
            {isViewer
              ? 'No cameras have been shared with you yet — ask an owner to add them.'
              : 'Add a recorder and its cameras to start streaming.'}
          </p>
          {!isViewer && (
            <Link className="btn btn-primary" to="/dvrs" style={{ marginTop: 14 }}>Add a recorder</Link>
          )}
        </div>
      ) : (
        <div className={`live-layout${showAct && !isViewer ? '' : ' solo'}`}>
          <div className="live-wall" ref={wallRef}>
            {groups.length === 0 ? (
              <div className="card empty">
                <div className="empty-ico"><Icon name="search" size={24} /></div>
                <h3>No cameras match</h3>
                <p className="muted">
                  {inSite.length ? 'Try a different search.' : 'This site has no cameras any more.'}
                </p>
                {site && <Link className="btn btn-ghost" to="/live" style={{ marginTop: 14 }}>Show all sites</Link>}
              </div>
            ) : groups.map(([location, list]) => (
              <CameraWall key={location} location={location} list={list} size={size}
                showHead={!site} onFull={openStage} onDelete={isOwner ? askDelete : undefined} />
            ))}
            {/* Inside the wall, so it can also cover the wall when that is full screen. */}
            <CameraStage ref={stageRef} cams={order} id={stageId}
              onChange={setStageId} onClose={closeStage} />
          </div>

          {!isViewer && showAct && <ActivityPanel onClose={() => setShowAct(false)} />}
        </div>
      )}

      {doomed && (
        <Confirm title="Delete camera?"
          message={`"${doomed.name}" will be removed from your account. To also stop the site PC sending it, remove it in NorisVue on that PC instead.`}
          onConfirm={remove} onClose={() => setDoomed(null)} busy={deleting} />
      )}
    </div>
  )
}

function CameraWall({ location, list, size, showHead, onFull, onDelete }) {
  const [page, setPage] = useState(0)
  const pages = Math.max(1, Math.ceil(list.length / size.n))

  useEffect(() => { if (page > pages - 1) setPage(0) }, [pages, page])

  const at = Math.min(page, pages - 1)
  const shown = list.slice(at * size.n, at * size.n + size.n)

  const pager = pages > 1 && (
    <div className="wall-nav">
      <button className="icon-btn sm boxed" title="Previous cameras" aria-label="Previous cameras"
        onClick={() => setPage((p) => (p - 1 + pages) % pages)}><Icon name="chevron-left" size={16} /></button>
      <span className="mono small muted">{at + 1} / {pages}</span>
      <button className="icon-btn sm boxed" title="Next cameras" aria-label="Next cameras"
        onClick={() => setPage((p) => (p + 1) % pages)}><Icon name="chevron-right" size={16} /></button>
    </div>
  )

  return (
    <section className="live-group">
      {(showHead || pager) && (
        <div className="group-head">
          {showHead && <>{location}<span className="count">{list.length}</span></>}
          {pager}
        </div>
      )}
      <div className={`wall ${size.cls}`}>
        {shown.map((c) => <CameraTile key={c.id} camera={c} onFull={onFull} onDelete={onDelete} />)}
      </div>
    </section>
  )
}

/* ---------------- Recent activity (owners and managers) ---------------- */

const ACTIONS = {
  login:              ['Signed in', 'blue'],
  register:           ['Account created', 'ok'],
  view_live:          ['Live view opened', 'blue'],
  playback:           ['Playback viewed', 'violet'],
  download_recording: ['Recording downloaded', 'violet'],
  add_camera:         ['Camera added', 'ok'],
  add_dvr:            ['Recorder added', 'ok'],
  add_user:           ['User added', 'ok'],
  edit_camera:        ['Camera updated', 'warn'],
  edit_dvr:           ['Recorder updated', 'warn'],
  edit_user:          ['User updated', 'warn'],
  delete_camera:      ['Camera removed', 'bad'],
  delete_dvr:         ['Recorder removed', 'bad'],
  delete_user:        ['User removed', 'bad'],
}

function describe(action) {
  if (ACTIONS[action]) return ACTIONS[action]
  const words = action.replace(/_/g, ' ')
  return [words.charAt(0).toUpperCase() + words.slice(1), 'blue']
}

function ago(iso) {
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return ''
  const m = Math.floor(Math.max(0, Date.now() - t) / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h} hr ago`
  const d = Math.floor(h / 24)
  if (d < 7) return `${d} day${d === 1 ? '' : 's'} ago`
  return new Date(t).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

function ActivityPanel({ onClose }) {
  const [items, setItems] = useState(null)

  useEffect(() => {
    let alive = true
    const load = () => api.get('/dashboard')
      .then(({ data }) => { if (alive) setItems(data.data?.recent || []) })
      .catch(() => { if (alive) setItems((s) => s || []) })
    load()
    const id = setInterval(load, 60000)            // also keeps "x min ago" fresh
    return () => { alive = false; clearInterval(id) }
  }, [])

  return (
    <aside className="activity" aria-label="Recent activity">
      <div className="act-head">
        <h3>Recent activity</h3>
        <button type="button" className="icon-btn sm" onClick={onClose}
          title="Hide recent activity" aria-label="Hide recent activity">
          <Icon name="x" size={18} />
        </button>
      </div>
      {items === null ? (
        <div className="loading"><div className="spinner" /></div>
      ) : items.length ? (
        <ul className="act-list">
          {items.slice(0, 7).map((r) => {
            const [label, tone] = describe(r.action)
            const sub = [r.detail, r.user_name, ago(r.created_at)].filter(Boolean).join(' · ')
            return (
              <li key={r.id} className="act-item" title={new Date(r.created_at).toLocaleString()}>
                <i className={`act-dot ${tone}`} />
                <div>
                  <strong>{label}</strong>
                  <span>{sub}</span>
                </div>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="muted small act-empty">Nothing yet — sign-ins, playback and changes show up here.</p>
      )}
      <Link to="/" className="btn btn-ghost btn-block">View all activity</Link>
    </aside>
  )
}
