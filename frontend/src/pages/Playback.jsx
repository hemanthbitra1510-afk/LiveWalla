import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Hls from 'hls.js'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { PageHead } from '../components/Brand'
import Icon from '../components/Icon'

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

/** Date → ['YYYY-MM-DD', 'HH:MM:SS'] in local time. */
const toParts = (d) => [
  `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`,
  `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`,
]
/** 'YYYY-MM-DD' + 'HH:MM[:SS]' → Date in local time. */
const fromParts = (date, time) => {
  const [y, m, d] = date.split('-').map(Number)
  const [hh = 0, mm = 0, ss = 0] = time.split(':').map(Number)
  return new Date(y, m - 1, d, hh, mm, ss)
}
const secsOf = (time) => {
  const [hh = 0, mm = 0, ss = 0] = time.split(':').map(Number)
  return hh * 3600 + mm * 60 + ss
}
const hms = (secs) => `${pad(Math.floor(secs / 3600))}:${pad(Math.floor(secs / 60) % 60)}:${pad(secs % 60)}`
const secsNow = () => { const d = new Date(); return d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds() }
const longDate = (d) => d.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' })
const stamp = (d) => `${d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })} · ${d.toLocaleTimeString('en-GB', { hour12: false })}`

const QUICK = [
  { label: '15 min ago', secs: 15 * 60 },
  { label: '1 hour ago', secs: 60 * 60 },
  { label: '3 hours ago', secs: 3 * 60 * 60 },
  { label: 'Yesterday', secs: 24 * 60 * 60 },
]
const JUMPS = [
  { label: '10 min', secs: -600, icon: 'skip-back' },
  { label: '1 min', secs: -60, icon: 'skip-back' },
  { label: '1 min', secs: 60, icon: 'skip-forward' },
  { label: '10 min', secs: 600, icon: 'skip-forward' },
]
const HOURS = [0, 3, 6, 9, 12, 15, 18, 21, 24]

/** 24-hour strip: drag or click to choose the time of day. */
function Timeline({ date, time, onPick }) {
  const isToday = date === todayStr()
  const limit = isToday ? secsNow() : 86399          // no footage from the future
  const pos = (Math.min(secsOf(time), 86399) / 86400) * 100
  const now = (limit / 86400) * 100

  return (
    <div className="tl">
      <div className="tl-track" style={{ '--pos': `${pos}%`, '--now': `${now}%` }}>
        {isToday && <div className="tl-future" />}
        <input type="range" min={0} max={86399} step={60} value={Math.min(secsOf(time), 86399)}
          aria-label="Time of day" aria-valuetext={time}
          onChange={(e) => onPick(Math.min(+e.target.value, limit))} />
      </div>
      <div className="tl-labels" aria-hidden="true">
        {HOURS.map((h) => (
          <span key={h} style={{ left: `${(h / 24) * 100}%` }}>{pad(h)}:00</span>
        ))}
      </div>
    </div>
  )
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
  const [params] = useSearchParams()
  const [cams, setCams] = useState([])
  const [loading, setLoading] = useState(true)

  const [cameraId, setCameraId] = useState('')
  const [date, setDate] = useState(todayStr())
  const [time, setTime] = useState(nowHm())

  const [src, setSrc] = useState(null)
  const [busy, setBusy] = useState(false)
  const [waiting, setWaiting] = useState(false)   // relay is spinning up
  const [playing, setPlaying] = useState(null)    // { name, at } of the clip on screen
  const lastStream = useRef(null)
  const reqId = useRef(0)                         // ignores answers to superseded requests

  useEffect(() => {
    api.get('/live')
      .then(({ data }) => {
        const list = data.data || []
        setCams(list)
        // Opened from a Live View tile: start on that camera.
        const wanted = list.find((c) => String(c.id) === params.get('camera'))
        const first = wanted || list[0]
        if (first) setCameraId(String(first.id))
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

  /** Takes the clip off screen; any request still in flight is ignored. */
  const clearClip = () => { reqId.current += 1; setSrc(null); setWaiting(false) }

  const view = async (d = date, t = time) => {
    if (!cameraId) { push('Pick a camera first', 'error'); return }
    const my = ++reqId.current
    setBusy(true); setWaiting(true); setSrc(null); stopCurrent()
    try {
      const at = `${d} ${t.length === 5 ? `${t}:00` : t}`
      const { data } = await api.post('/playback/start', { camera_id: +cameraId, at })
      const url = data?.data?.hls_url
      const stream = data?.data?.stream || null
      if (my !== reqId.current) {
        // A newer request replaced this one while it was on its way.
        if (stream) api.post('/playback/stop', { stream }).catch(() => {})
        return
      }
      lastStream.current = stream
      if (!url) {
        setWaiting(false)
        push(data?.message || 'Could not start playback for that time', 'error')
        return
      }
      const name = cams.find((c) => String(c.id) === String(cameraId))?.name || 'Camera'
      // Give the relay a moment to spin up ffmpeg and write first segments.
      setTimeout(() => {
        if (my !== reqId.current) return
        setSrc(url); setWaiting(false); setPlaying({ name, at: fromParts(d, t) })
      }, 1500)
    } catch (e) {
      if (my === reqId.current) setWaiting(false)
      push(e?.response?.data?.message || 'Playback request failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  /** Sets the date and time from a Date, never later than now. */
  const pickMoment = (when) => {
    const now = new Date()
    const [d, t] = toParts(when > now ? now : when)
    setDate(d); setTime(t)
    return [d, t]
  }

  // Quick picks start playing straight away.
  const quick = (secs) => view(...pickMoment(new Date(Date.now() - secs * 1000)))

  // Skip buttons move the chosen time; if footage is on screen it follows.
  const jump = (secs) => {
    const next = pickMoment(new Date(fromParts(date, time).getTime() + secs * 1000))
    if (src || waiting) view(...next)
    else clearClip()
  }

  const cam = cams.find((c) => String(c.id) === String(cameraId))
  const chosen = fromParts(date, time)

  if (loading) return <div className="loading"><div className="spinner" />Loading cameras…</div>

  return (
    <>
      <PageHead title="Playback">
        Footage streamed straight from the recorder — nothing is stored.
      </PageHead>

      {cams.length === 0 ? (
        <div className="card empty">
          <div className="empty-ico"><Icon name="cctv" size={26} /></div>
          <h3>No cameras yet</h3>
          <p className="muted">Add a recorder and its cameras first.</p>
          <Link className="btn btn-primary" to="/dvrs" style={{ marginTop: 14 }}>Add a recorder</Link>
        </div>
      ) : (
        <div className="pb-layout">
          <section className="pb-stage">
            <div className="pb-screen">
              {src ? (
                <>
                  <PlaybackPlayer src={src} />
                  {playing && (
                    <div className="pb-osd">
                      <span className="osd-rec"><i />Playback</span>
                      <span className="osd-text">{playing.name} · {stamp(playing.at)}</span>
                    </div>
                  )}
                </>
              ) : (
                <div className="pb-idle">
                  {waiting ? (
                    <>
                      <div className="spinner" />
                      <h3>Requesting footage…</h3>
                      <p>Asking the recorder for {cam?.name || 'this camera'} at {stamp(chosen)}.</p>
                    </>
                  ) : (
                    <>
                      <div className="empty-ico"><Icon name="play" size={24} /></div>
                      <h3>Pick a time and tap “View footage”</h3>
                      <p>Playback is pulled live from the recorder for the moment you choose.</p>
                    </>
                  )}
                </div>
              )}
            </div>

            <div className="timeline-card">
              <div className="tl-head">
                <span className="tl-date"><Icon name="calendar" size={16} />{longDate(chosen)}</span>
                <span className="tl-time">{time.length === 5 ? `${time}:00` : time}</span>
                <div className="tl-jumps" role="group" aria-label="Skip">
                  {JUMPS.map((j) => (
                    <button key={j.secs} type="button" className="btn btn-ghost btn-sm" disabled={busy}
                      title={`${j.secs < 0 ? 'Back' : 'Forward'} ${j.label}`} onClick={() => jump(j.secs)}>
                      {j.secs < 0 && <Icon name={j.icon} size={14} />}
                      {j.secs < 0 ? '−' : '+'}{j.label}
                      {j.secs > 0 && <Icon name={j.icon} size={14} />}
                    </button>
                  ))}
                </div>
              </div>
              <Timeline date={date} time={time}
                onPick={(secs) => { setTime(hms(secs)); clearClip() }} />
            </div>
          </section>

          <aside className="card pb-panel">
            <div className="card-head">
              <h3 className="card-title">
                <span className="ico-chip t-rec"><Icon name="history" /></span>Choose footage
              </h3>
            </div>

            <div className="stack">
              <div className="field">
                <label className="form-label" htmlFor="pb-cam">Camera</label>
                <select id="pb-cam" className="form-control" value={cameraId}
                  onChange={(e) => { setCameraId(e.target.value); clearClip() }}>
                  {cams.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}{c.location ? ` — ${c.location}` : ''}
                    </option>
                  ))}
                </select>
              </div>
              <div className="pb-when">
                <div className="field">
                  <label className="form-label" htmlFor="pb-date">Date</label>
                  <input id="pb-date" className="form-control" type="date" value={date} max={todayStr()}
                    onChange={(e) => { setDate(e.target.value); clearClip() }} />
                </div>
                <div className="field">
                  <label className="form-label" htmlFor="pb-time">Time</label>
                  <input id="pb-time" className="form-control" type="time" step="1" value={time}
                    onChange={(e) => { setTime(e.target.value); clearClip() }} />
                </div>
              </div>

              <div className="field">
                <span className="form-label"><Icon name="zap" size={15} /> Quick view</span>
                <div className="quick-grid">
                  {QUICK.map((p) => (
                    <button key={p.label} type="button" className="chip-btn" disabled={busy}
                      onClick={() => quick(p.secs)}>{p.label}</button>
                  ))}
                </div>
              </div>

              <button className="btn btn-primary btn-lg btn-block" disabled={busy} onClick={() => view()}>
                <Icon name="play" size={16} />{busy ? 'Requesting…' : 'View footage'}
              </button>

              {cam && (
                <div className="pb-meta">
                  <span className="muted small">Stream</span>
                  <span className="badge badge-off mono">{cam.stream_name}</span>
                </div>
              )}
              <p className="hint" style={{ margin: 0 }}>
                Works with recorders that support playback by time (Dahua, Hikvision, CP Plus, Uniview).
              </p>
            </div>
          </aside>
        </div>
      )}
    </>
  )
}
