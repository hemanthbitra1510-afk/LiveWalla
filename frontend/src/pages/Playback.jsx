import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import Hls from 'hls.js'
import { api } from '../api/client'
import { useToast } from '../components/Toast'

/* =====================================================================
   Playback — footage straight from the recorder, nothing stored.

   Same pipeline as live view, only the recorder's stream is time-seeked:
   backend builds the playback RTSP URL, the on-site relay serves it as
   rolling HLS (segments deleted as they play), and this page plays it.

   Works on recorders that support RTSP playback-by-time (Dahua, Hikvision,
   CP Plus, Uniview). A recorder that ignores the time will play live —
   that's a firmware limit.
   ===================================================================== */

const pad = (n) => String(n).padStart(2, '0')
const todayStr = () => {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
const nowHm = () => {
  const d = new Date()
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/* On-demand HLS player (recorded video — not pinned to the live edge). */
function PlaybackPlayer({ src }) {
  const videoRef = useRef(null)
  const hlsRef = useRef(null)
  const [state, setState] = useState('loading')

  useEffect(() => {
    const video = videoRef.current
    if (!video || !src) { setState('error'); return }
    let dead = false
    setState('loading')

    if (Hls.isSupported()) {
      const hls = new Hls({
        lowLatencyMode: false,
        maxBufferLength: 30,
        fragLoadingMaxRetry: 6,
        manifestLoadingMaxRetry: 8,
        manifestLoadingRetryDelay: 700,
        enableWorker: true,
      })
      hlsRef.current = hls
      hls.loadSource(src)
      hls.attachMedia(video)
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        if (dead) return
        video.play().then(() => setState('playing')).catch(() => setState('playing'))
      })
      hls.on(Hls.Events.ERROR, (_e, data) => {
        if (!data.fatal) return
        if (data.type === Hls.ErrorTypes.MEDIA_ERROR) hls.recoverMediaError()
        else if (data.type === Hls.ErrorTypes.NETWORK_ERROR) hls.startLoad()
        else setState('error')
      })
    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = src
      video.addEventListener('loadedmetadata', () =>
        video.play().then(() => setState('playing')).catch(() => setState('playing')))
      video.addEventListener('error', () => setState('error'))
    } else {
      setState('error')
    }

    return () => { dead = true; hlsRef.current?.destroy(); hlsRef.current = null }
  }, [src])

  return (
    <div className="tile" style={{ aspectRatio: '16 / 9' }}>
      <video ref={videoRef} playsInline controls autoPlay />
      {state === 'loading' && (
        <div className="tile-msg"><div className="spinner" />Preparing footage…</div>
      )}
      {state === 'error' && (
        <div className="tile-msg">
          <div>Footage unavailable</div>
          <div className="small">The recorder may not support playback by time, or the site relay isn't running.</div>
        </div>
      )}
    </div>
  )
}

export default function Playback() {
  const { push } = useToast()
  const [cams, setCams] = useState([])
  const [loading, setLoading] = useState(true)

  const [cameraId, setCameraId] = useState('')
  const [date, setDate] = useState(todayStr())
  const [time, setTime] = useState(nowHm())

  const [src, setSrc] = useState(null)
  const [busy, setBusy] = useState(false)
  const lastStream = useRef(null)

  useEffect(() => {
    api.get('/live')
      .then(({ data }) => {
        const list = data.data || []
        setCams(list)
        if (list[0]) setCameraId(String(list[0].id))
      })
      .catch(() => setCams([]))
      .finally(() => setLoading(false))
  }, [])

  const stopCurrent = () => {
    if (lastStream.current) {
      api.post('/playback/stop', { stream: lastStream.current }).catch(() => {})
      lastStream.current = null
    }
  }

  // Tell the relay to stop when leaving the page.
  useEffect(() => () => stopCurrent(), [])

  const view = async () => {
    if (!cameraId) { push('Pick a camera first', 'error'); return }
    setBusy(true); setSrc(null); stopCurrent()
    try {
      const at = `${date} ${time.length === 5 ? `${time}:00` : time}`
      const { data } = await api.post('/playback/start', { camera_id: +cameraId, at })
      const url = data?.data?.hls_url
      lastStream.current = data?.data?.stream || null
      if (!url) {
        push(data?.message || 'Could not start playback for that time', 'error')
        return
      }
      // Give the relay a moment to spin up ffmpeg and write first segments.
      setTimeout(() => setSrc(url), 1500)
    } catch (e) {
      push(e?.response?.data?.message || 'Playback request failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  const cam = cams.find((c) => String(c.id) === String(cameraId))

  if (loading) return <div className="loading"><div className="spinner" />Loading cameras…</div>

  return (
    <>
      <div className="page-head">
        <h1>Playback</h1>
        <p>Footage streamed straight from the recorder — nothing is stored.</p>
      </div>

      {cams.length === 0 ? (
        <div className="card empty">
          <div className="big">▣</div>
          <h3>No cameras yet</h3>
          <p className="muted">Add a recorder and its cameras first.</p>
          <Link className="btn btn-primary" to="/dvrs" style={{ marginTop: 10 }}>Add a recorder</Link>
        </div>
      ) : (
        <>
          <div className="card" style={{ marginBottom: 16 }}>
            <div className="form-grid">
              <div className="field">
                <label className="form-label">Camera</label>
                <select className="form-control" value={cameraId}
                  onChange={(e) => { setCameraId(e.target.value); setSrc(null) }}>
                  {cams.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}{c.location ? ` — ${c.location}` : ''}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="form-label">Date</label>
                <input className="form-control" type="date" value={date} max={todayStr()}
                  onChange={(e) => { setDate(e.target.value); setSrc(null) }} />
              </div>
              <div className="field">
                <label className="form-label">Time</label>
                <input className="form-control" type="time" step="1" value={time}
                  onChange={(e) => { setTime(e.target.value); setSrc(null) }} />
              </div>
            </div>
            <div className="row" style={{ marginTop: 12, gap: 10, alignItems: 'center' }}>
              <button className="btn btn-primary" disabled={busy} onClick={view}>
                {busy ? 'Requesting…' : 'View footage'}
              </button>
              {cam && <span className="mono small muted">{cam.stream_name}</span>}
            </div>
          </div>

          {src
            ? <PlaybackPlayer src={src} />
            : (
              <div className="card empty">
                <div className="big">◷</div>
                <h3>Pick a time and tap “View footage”</h3>
                <p className="muted">Playback is pulled live from the recorder for the moment you choose.</p>
              </div>
            )}
        </>
      )}
    </>
  )
}
