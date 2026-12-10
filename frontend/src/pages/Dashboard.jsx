import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../api/auth'
import { DownloadCard, WelcomeModal } from '../components/SetupDownload'
import { PageHead } from '../components/Brand'
import Icon from '../components/Icon'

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

  const stats = [
    { n: d?.cameras ?? 0,         l: 'Cameras',   icon: 'cctv',         tone: '' },
    { n: d?.cameras_enabled ?? 0, l: 'Enabled',   icon: 'circle-check', tone: 't-ok' },
    { n: d?.dvrs ?? 0,            l: 'Recorders', icon: 'server',       tone: 't-violet' },
    { n: d?.users ?? 0,           l: 'Users',     icon: 'users',        tone: 't-rec' },
  ]
  const siteCount = d?.locations?.length ?? 0

  return (
    <div className="page-stack">
      <PageHead title="Dashboard">
        An overview of your sites and cameras.
      </PageHead>

      {welcome !== null && (
        <WelcomeModal company={welcome} onClose={() => setWelcome(null)} />
      )}

      <div className="stats">
        {stats.map((s) => (
          <div key={s.l} className="stat">
            <div className="stat-top">
              <span className={`ico-chip ${s.tone}`}><Icon name={s.icon} /></span>{s.l}
            </div>
            <div className="n">{s.n}</div>
          </div>
        ))}
      </div>

      {/* The two things people come here for, one click away. */}
      <div className="launch-grid">
        <Link to="/live" className="launch">
          <span className="launch-ico live"><Icon name="video" size={24} /></span>
          <span className="launch-text">
            <strong>Watch live</strong>
            <span>
              {d?.cameras ?? 0} camera{d?.cameras === 1 ? '' : 's'}
              {siteCount > 0 && ` across ${siteCount} site${siteCount === 1 ? '' : 's'}`}
            </span>
          </span>
          <Icon name="arrow-right" size={20} />
        </Link>
        <Link to="/playback" className="launch">
          <span className="launch-ico rec"><Icon name="history" size={24} /></span>
          <span className="launch-text">
            <strong>Playback</strong>
            <span>Review recorded footage straight from the recorder</span>
          </span>
          <Icon name="arrow-right" size={20} />
        </Link>
      </div>

      {/* Viewers get the overview, the app download and the Sites card only. */}
      {!isViewer && <>
      {(!d || d.cameras === 0) && (
        <div className="card">
          <div className="card-head">
            <h3 className="card-title"><span className="ico-chip"><Icon name="sparkles" /></span>Getting started</h3>
          </div>
          <p className="muted small" style={{ marginTop: 0 }}>
            Three steps to see your first camera live:
          </p>
          <ol className="setup-steps">
            <li>Download the <strong>Camera Setup app</strong> below and run it on the PC at your camera site.</li>
            <li>Sign in, choose <strong>+ New site</strong>, enter the camera's details and press <strong>Set up and start</strong> — it adds the site and camera here for you.</li>
            <li>Watch it in <Link to="/live">Live View</Link>, or in the app's <strong>Live view</strong> tab.</li>
          </ol>
        </div>
      )}

      <DownloadCard />
      </>}

      {/* Viewers can also watch in the desktop app, which opens on Live view. */}
      {isViewer && <DownloadCard viewer />}

      <div className="dash-grid">
        <div className="card">
          <div className="card-head">
            <h3 className="card-title"><span className="ico-chip"><Icon name="map-pin" /></span>Sites</h3>
            {!!d?.locations?.length && (
              <span className="badge badge-brand">
                {d.locations.length} location{d.locations.length === 1 ? '' : 's'}
              </span>
            )}
          </div>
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
          ) : <p className="muted small" style={{ margin: 0 }}>No sites yet.</p>}
        </div>

        {!isViewer && (
        <div className="card">
          <div className="card-head">
            <h3 className="card-title"><span className="ico-chip"><Icon name="activity" /></span>Recent activity</h3>
          </div>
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
          ) : <p className="muted small" style={{ margin: 0 }}>Nothing yet.</p>}
        </div>
        )}
      </div>
    </div>
  )
}
