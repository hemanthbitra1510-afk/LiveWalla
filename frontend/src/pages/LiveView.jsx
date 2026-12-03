import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../api/auth'
import CameraTile from '../components/CameraTile'

const SIZES = [
  { n: 1, cls: 'g1' }, { n: 4, cls: 'g2' },
  { n: 9, cls: 'g3' }, { n: 16, cls: 'g4' },
]

export default function LiveView() {
  const { isViewer } = useAuth()
  const [cams, setCams] = useState([])
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')
  const [size, setSize] = useState(SIZES[2])

  useEffect(() => {
    api.get('/live')
      .then(({ data }) => setCams(data.data || []))
      .catch(() => setCams([]))
      .finally(() => setLoading(false))
  }, [])

  const groups = useMemo(() => {
    const text = q.trim().toLowerCase()
    const list = text
      ? cams.filter((c) =>
          c.name.toLowerCase().includes(text) ||
          (c.location || '').toLowerCase().includes(text))
      : cams
    const by = {}
    for (const c of list) {
      const k = c.location || 'Unassigned'
      ;(by[k] = by[k] || []).push(c)
    }
    return Object.entries(by).sort(([a], [b]) => a.localeCompare(b))
  }, [cams, q])

  const shown = groups.reduce((n, [, list]) => n + list.length, 0)

  if (loading) return <div className="loading"><div className="spinner" />Loading cameras…</div>

  return (
    <>
      <div className="spread page-head">
        <div>
          <h1>Live View</h1>
          <p>{cams.length} camera{cams.length === 1 ? '' : 's'}{q && ` · showing ${shown}`}</p>
        </div>
        <div className="row">
          <input className="form-control" style={{ width: 220 }} placeholder="Search cameras…"
            value={q} onChange={(e) => setQ(e.target.value)} />
          <div className="row" style={{ gap: 6 }}>
            {SIZES.map((s) => (
              <button key={s.n}
                className={`btn btn-sm ${size.n === s.n ? 'btn-primary' : 'btn-ghost'}`}
                onClick={() => setSize(s)}>{s.n}</button>
            ))}
          </div>
        </div>
      </div>

      {cams.length === 0 ? (
        <div className="card empty">
          <div className="big">▣</div>
          <h3>No cameras yet</h3>
          <p className="muted">
            {isViewer
              ? 'No cameras have been shared with you yet — ask an owner to add them.'
              : 'Add a recorder and its cameras to start streaming.'}
          </p>
          {!isViewer && (
            <Link className="btn btn-primary" to="/dvrs" style={{ marginTop: 10 }}>Add a recorder</Link>
          )}
        </div>
      ) : groups.map(([location, list]) => (
        <CameraWall key={location} location={location} list={list} size={size} />
      ))}
    </>
  )
}

function CameraWall({ location, list, size }) {
  const [page, setPage] = useState(0)
  const pages = Math.max(1, Math.ceil(list.length / size.n))

  useEffect(() => { if (page > pages - 1) setPage(0) }, [pages, page])

  const start = Math.min(page, pages - 1) * size.n
  const shown = list.slice(start, start + size.n)

  return (
    <section>
      <div className="group-head">
        {location}
        <span className="muted small">{list.length}</span>
        {pages > 1 && (
          <div className="wall-nav">
            <button className="btn btn-sm btn-ghost" title="Previous cameras"
              onClick={() => setPage((p) => (p - 1 + pages) % pages)}>‹</button>
            <span className="mono small muted">{Math.min(page, pages - 1) + 1} / {pages}</span>
            <button className="btn btn-sm btn-ghost" title="Next cameras"
              onClick={() => setPage((p) => (p + 1) % pages)}>›</button>
          </div>
        )}
      </div>
      <div className={`wall ${size.cls}`}>
        {shown.map((c) => <CameraTile key={c.id} camera={c} />)}
      </div>
    </section>
  )
}
