import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../api/auth'
import { DownloadCard, WelcomeModal } from '../components/SetupDownload'

export default function Dashboard() {
  const { isViewer } = useAuth()
  const [d, setD] = useState(null)
  const [loading, setLoading] = useState(true)
  const [welcome, setWelcome] = useState(null)

  // Shown once, right after the account is created.
  useEffect(() => {
    const fresh = sessionStorage.getItem('noris_new_account')
    if (fresh !== null) {
      setWelcome(fresh)
      sessionStorage.removeItem('noris_new_account')
    }
  }, [])

  useEffect(() => {
    api.get('/dashboard')
      .then(({ data }) => setD(data.data))
      .catch(() => setD(null))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="loading"><div className="spinner" />Loading…</div>

  return (
    <>
      <div className="page-head">
        <h1>Dashboard</h1>
        <p>An overview of your sites and cameras.</p>
      </div>

      {welcome !== null && (
        <WelcomeModal company={welcome} onClose={() => setWelcome(null)} />
      )}

      <div className="stats">
        <div className="stat"><div className="n">{d?.cameras ?? 0}</div><div className="l">Cameras</div></div>
        <div className="stat"><div className="n">{d?.cameras_enabled ?? 0}</div><div className="l">Enabled</div></div>
        <div className="stat"><div className="n">{d?.dvrs ?? 0}</div><div className="l">Recorders</div></div>
        <div className="stat"><div className="n">{d?.users ?? 0}</div><div className="l">Users</div></div>
      </div>

      {/* Viewers get the overview, the app download and the Sites card only. */}
      {!isViewer && <>
      {(!d || d.cameras === 0) && (
        <div className="card" style={{ marginTop: 18 }}>
          <h3>Getting started</h3>
          <p className="muted small" style={{ marginTop: 0 }}>
            Three steps to see your first camera live:
          </p>
          <ol className="small" style={{ margin: 0, paddingLeft: 18, lineHeight: 2 }}>
            <li>Download the <strong>Camera Setup app</strong> below and run it on the PC at your camera site.</li>
            <li>Sign in, choose <strong>+ New site</strong>, enter the camera's details and press <strong>Set up and start</strong> — it adds the site and camera here for you.</li>
            <li>Watch it in <Link to="/live">Live View</Link>, or in the app's <strong>Live view</strong> tab.</li>
          </ol>
        </div>
      )}

      <div style={{ marginTop: 18 }}><DownloadCard /></div>
      </>}

      {/* Viewers can also watch in the desktop app, which opens on Live view. */}
      {isViewer && <div style={{ marginTop: 18 }}><DownloadCard viewer /></div>}

      <div className="card" style={{ marginTop: 18 }}>
        <h3>Sites</h3>
        {d?.locations?.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Location</th><th>Cameras</th></tr></thead>
              <tbody>
                {d.locations.map((l, i) => (
                  <tr key={i}><td>{l.location || '—'}</td><td>{l.cameras}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="muted small">No sites yet.</p>}
      </div>

      {!isViewer && (
      <div className="card" style={{ marginTop: 18 }}>
        <h3>Recent activity</h3>
        {d?.recent?.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Detail</th></tr></thead>
              <tbody>
                {d.recent.map((r) => (
                  <tr key={r.id}>
                    <td className="small muted">{new Date(r.created_at).toLocaleString()}</td>
                    <td className="small">{r.user_name || '—'}</td>
                    <td className="small">{r.action.replace(/_/g, ' ')}</td>
                    <td className="small muted">{r.detail || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="muted small">Nothing yet.</p>}
      </div>
      )}
    </>
  )
}
