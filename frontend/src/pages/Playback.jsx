import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Hls from 'hls.js'
import { api } from '../api/client'
import { useToast } from '../components/Toast'
import { PageHead } from '../components/Brand'
import Icon from '../components/Icon'

/* =====================================================================
   Playback — footage recorded on the site PC.

   NorisVue on the site PC records each camera to its own disk, keeping the
   days chosen (1 day = a rolling 24 hours), and every minute tells the
   backend which times it holds (GET /playback/recordings). The timeline
   shades those times.

   Picking a time queues a request; NorisVue plays that moment from its
   recordings (or, for a moment it does not hold, from the recorder) and
   sends it out as HLS under the camera's "_pb" name, which this page plays.
   Times are the site PC's clock, as written: never shifted by time zone.
   ===================================================================== */

const pad = (n) => String(n).padStart(2, '0')
const todayStr = () => {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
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
const longDate = (d) => d.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' })
const stamp = (d) => `${d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })} · ${d.toLocaleTimeString('en-GB', { hour12: false })}`

/* What the site PC has recorded comes as 'YYYY-MM-DD HH:MM:SS' on its own
   clock. Written that way, comparing two as text compares them in time. */
const atOf = (date, time) => `${date} ${time.length === 5 ? `${time}:00` : time}`

/* Footage can be played once it is 5 minutes old. A clip runs 5 minutes from
   the moment chosen, so all of it is then already on the site PC's disk: the
   picture never catches up with the recording, and never stalls waiting for
   it. A camera added at 9:00 pm can be played from 9:05 pm. */
const READY_SECS = 5 * 60
const readyLimit = () => new Date(Date.now() - READY_SECS * 1000)   // the newest moment that can be played
const hhmm = (d) => d.toLocaleTimeString('en-GB', { hour12: false, hour: '2-digit', minute: '2-digit' })
const fromAt = (at) => fromParts(at.slice(0, 10), at.slice(11))
/** The part of a recorded span on `date`, as [from, to] seconds into the day; null if none. */
const spanOnDate = ([a, z], date) => {
  if (z.slice(0, 10) < date || a.slice(0, 10) > date) return null
  return [a.slice(0, 10) < date ? 0 : secsOf(a.slice(11)),
          z.slice(0, 10) > date ? 86400 : secsOf(z.slice(11))]
}
const isRecorded = (spans, at) => spans.some(([a, z]) => a <= at && at < z)
const keepLabel = (days) => (days ? `${days} day${days === 1 ? '' : 's'}` : 'not recorded')
const agoLabel = (s) => (s < 90 ? 'just now'
  : s < 5400 ? `${Math.round(s / 60)} min ago`
  : s < 172800 ? `${Math.round(s / 3600)} h ago`
  : `${Math.round(s / 86400)} days ago`)

/** The site PC's state for one camera, as a badge: [class, text], or null if unknown. */
const pcBadge = (info) => {
  if (!info) return ['badge-off', 'Not reported']
  if (!info.online) return ['badge-bad', `Offline · ${agoLabel(info.reported_ago_s)}`]
  if (info.recording) return ['badge-ok', 'Recording']
  if (info.keep_days) return ['badge-warn', 'Not recording']
  return ['badge-off', 'Not recorded']
}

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

/** 24-hour strip: drag or click to choose the time of day. `spans`, when
 *  known, are the recorded parts of the day, as [from, to] seconds. */
function Timeline({ date, time, onPick, spans }) {
  // Nothing from the last 5 minutes (still being recorded), nor the future.
  const [readyDate, readyTime] = toParts(readyLimit())
  const notReady = date >= readyDate                 // part of this day can't be played yet
  const limit = date > readyDate ? 0 : date === readyDate ? secsOf(readyTime) : 86399
  const pos = (Math.min(secsOf(time), 86399) / 86400) * 100
  const now = (limit / 86400) * 100

  return (
    <div className="tl">
      <div className="tl-track" style={{ '--pos': `${pos}%`, '--now': `${now}%` }}>
        {spans?.map(([a, z]) => (
          <div key={a} className="tl-rec"
            style={{ left: `${(a / 86400) * 100}%`, width: `${Math.max(((z - a) / 86400) * 100, 0.2)}%` }} />
        ))}
        {notReady && <div className="tl-future" title="Not ready for playback yet" />}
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

// How long the player waits for the site PC to start sending: it checks for
// requests every 2 s, then needs a moment to open the recordings.
const WAIT_MS = 700
const WAIT_MAX_MS = 45000
// A picture that stands still this long, with more footage expected, is
// asked for again from where it stopped.
const STALL_MS = 10000
// When a clip has this little left, the next part is asked for, so it is there
// in time. Not sooner: the server would drop its start before it is played.
const NEXT_SECS = 3

/** Which clip an address is sending right now, as { pre, n }: the name its
 *  pieces share and the first one's number. Null while it sends nothing. Every
 *  clip of a camera uses the same address, so this tells a new one from the
 *  one before. */
async function clipAt(url, signal) {
  const read = async (u) => {
    const r = await fetch(u, { cache: 'no-store', signal })
    if (!r.ok) return [null, u]
    const text = await r.text()
    return [text.split('\n').map((l) => l.trim()).find((l) => l && l[0] !== '#') || null, r.url]
  }
  try {
    let [entry, from] = await read(url)
    if (entry && /\.m3u8(\?|$)/.test(entry)) [entry] = await read(new URL(entry, from).href)
    const m = entry && entry.split('?')[0].match(/^(.*?)(\d+)\.\w+$/)
    return m ? { pre: m[1], n: +m[2] } : null
  } catch {
    return null
  }
}
const isNewClip = (now, old) => !!now && (!old || now.pre !== old.pre || now.n < old.n)

/* On-demand HLS player (recorded video — not pinned to the live edge).
   `old` is the clip the address was sending before this one was asked for.
   onTime(seconds) says how far into the clip the picture is, as it plays,
   pauses or is dragged. onSoon(seconds) says where the clip will end, just
   before it does. onEnd(picture) says the clip has played out, or was
   cut off, and gives its last picture. */
function PlaybackPlayer({ src, old, poster, onTime, onSoon, onEnd }) {
  const videoRef = useRef(null)
  const onTimeRef = useRef(onTime)
  const onSoonRef = useRef(onSoon)
  const onEndRef = useRef(onEnd)
  onTimeRef.current = onTime
  onSoonRef.current = onSoon
  onEndRef.current = onEnd
  const [state, setState] = useState('loading')

  useEffect(() => {
    const video = videoRef.current
    if (!video || !src) { setState('error'); return }
    let dead = false
    let hls = null
    let retry = null
    let lost = false                      // the site PC has stopped sending
    const abort = new AbortController()
    setState('loading')

    // The player's timeline starts with the clip: its first position is the
    // moment asked for. Taken once, from where the clip can be played from.
    let base = null
    const tick = () => {
      if (base === null) {
        if (!video.seekable.length) return
        base = video.seekable.start(0)
      }
      onTimeRef.current?.(Math.max(0, video.currentTime - base))
    }
    video.addEventListener('timeupdate', tick)
    video.addEventListener('seeked', tick)

    let over = false
    const finish = () => {
      if (over || dead) return
      over = true
      let picture = null                  // kept on screen until the next part comes
      try {
        const c = document.createElement('canvas')
        c.width = video.videoWidth; c.height = video.videoHeight
        c.getContext('2d').drawImage(video, 0, 0)
        picture = c.toDataURL('image/jpeg', 0.8)
      } catch { /* then there is none */ }
      onEndRef.current?.(picture)
    }
    video.addEventListener('ended', finish)

    // Has the picture stopped although nobody paused it?
    let pos = 0
    let since = Date.now()
    let soon = false
    const watch = setInterval(() => {
      if (lost && !soon && base !== null && !video.paused && video.buffered.length) {
        const end = video.buffered.end(video.buffered.length - 1)
        if (end - video.currentTime <= NEXT_SECS) { soon = true; onSoonRef.current?.(end - base) }
      }
      if (base === null || video.paused || video.currentTime !== pos) {
        pos = video.currentTime; since = Date.now()
      } else if (Date.now() - since > (lost ? 900 : STALL_MS)) finish()
    }, 300)

    const play = () => video.play().catch(() => {}).then(() => { if (!dead) setState('playing') })

    const open = () => {
      if (Hls.isSupported()) {
        hls = new Hls({
          lowLatencyMode: false,
          startPosition: 0,               // from the moment asked for, not near the end
          // The server keeps only the last few seconds: fetch each piece as it
          // comes, even while paused, so a pause never loses its place.
          maxBufferLength: 600,
          maxMaxBufferLength: 600,
          maxBufferSize: 120 * 1000 * 1000,
          fragLoadingMaxRetry: 6,
          manifestLoadingMaxRetry: 8,
          manifestLoadingRetryDelay: 700,
          enableWorker: true,
        })
        hls.loadSource(src)
        hls.attachMedia(video)
        hls.on(Hls.Events.MANIFEST_PARSED, () => { if (!dead) play() })
        hls.on(Hls.Events.LEVEL_LOADED, () => { lost = false })
        hls.on(Hls.Events.ERROR, (_e, data) => {
          if (dead) return
          // No playlist any more: the clip has been sent to its end. What has
          // arrived plays on; `watch` sees when it runs out.
          if (data.details === Hls.ErrorDetails.LEVEL_LOAD_ERROR) lost = true
          if (!data.fatal) return
          if (data.type === Hls.ErrorTypes.MEDIA_ERROR) hls.recoverMediaError()
          else if (data.type === Hls.ErrorTypes.NETWORK_ERROR) {
            clearTimeout(retry)
            retry = setTimeout(() => {
              if (dead) return
              if (base === null) hls.loadSource(src); else hls.startLoad()
            }, 2000)
          } else setState('error')
        })
      } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
        video.src = src
        video.addEventListener('loadedmetadata', play)
        video.addEventListener('error', () => { if (base === null) setState('error'); else lost = true })
      } else {
        setState('error')
      }
    }

    // Until the site PC starts sending, the address answers 404, or still
    // sends the clip before: wait for the new one.
    const asked = Date.now()
    const wait = async () => {
      const now = await clipAt(src, abort.signal)
      if (dead) return
      if (isNewClip(now, old)) open()
      else if (Date.now() - asked > WAIT_MAX_MS) setState('error')
      else retry = setTimeout(wait, WAIT_MS)
    }
    wait()

    return () => {
      dead = true
      abort.abort()
      clearTimeout(retry)
      clearInterval(watch)
      video.removeEventListener('timeupdate', tick)
      video.removeEventListener('seeked', tick)
      video.removeEventListener('ended', finish)
      hls?.destroy()
    }
  }, [src, old])

  return (
    <div className="tile" style={{ aspectRatio: '16 / 9' }}>
      <video ref={videoRef} playsInline controls autoPlay poster={poster || undefined} />
      {state === 'loading' && (
        <div className="tile-msg"><div className="spinner" />{poster ? 'Loading the next part…' : 'Preparing footage…'}</div>
      )}
      {state === 'error' && (
        <div className="tile-msg">
          <div>Footage unavailable</div>
          <div className="small">The site PC may be off, or NorisVue is not open and signed in on it.</div>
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
  const [date, setDate] = useState(() => toParts(readyLimit())[0])
  const [time, setTime] = useState(() => toParts(readyLimit())[1])
  // Re-draw now and then, so what can be played moves on with the clock.
  const [, setTick] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setTick((n) => n + 1), 15000)
    return () => clearInterval(t)
  }, [])

  const [src, setSrc] = useState(null)            // { url, old, poster, no } of the clip asked for
  const [busy, setBusy] = useState(false)
  const [waiting, setWaiting] = useState(false)   // relay is spinning up
  const [playing, setPlaying] = useState(null)    // { name, at } of the clip on screen
  const lastStream = useRef(null)
  const reqId = useRef(0)                         // ignores answers to superseded requests
  const lastAsk = useRef(0)                       // the reqId of the newest request
  const clip = useRef(null)                       // the clip on screen, for the clock
  const shownSec = useRef(-1)                     // the second of it the clock shows
  const urls = useRef({})                         // camera id -> its playback address, once known
  const queued = useRef(null)                     // the next part, asked for early: { when, asked }
  const fails = useRef(0)                         // clips in a row that broke off at once
  const screenRef = useRef(null)                  // the player box
  // What each camera's site PC has recorded, by camera id; null until known,
  // and for ever on a backend that does not report it (the page then works
  // as it did, without the shading).
  const [rec, setRec] = useState(null)

  useEffect(() => {
    let dead = false
    const load = () => api.get('/playback/recordings')
      .then(({ data }) => {
        if (!dead) setRec(Object.fromEntries((data.data || []).map((r) => [String(r.camera_id), r])))
      })
      .catch(() => {})
    load()
    const timer = setInterval(load, 60000)       // the PCs report every minute
    return () => { dead = true; clearInterval(timer) }
  }, [])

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
  const clearClip = () => { reqId.current += 1; clip.current = null; queued.current = null; setSrc(null); setWaiting(false) }

  /** While footage plays, the date and time follow the picture: the
   *  on-screen stamp, the clock above the timeline, its marker, and the
   *  Date and Time boxes, so the skip buttons and “View footage” carry on
   *  from what is on screen. */
  const followClip = (secs) => {
    const c = clip.current
    if (!c) return
    const s = Math.floor(secs)
    if (s === shownSec.current) return
    shownSec.current = s
    const [d, t] = toParts(new Date(c.at.getTime() + s * 1000))
    setDate(d); setTime(t)
  }

  /** On a phone the player sits below the controls: when footage is asked
   *  for, bring it into sight. Nothing moves if it is already in view. */
  const showScreen = () => {
    const el = screenRef.current
    if (!el) return
    const r = el.getBoundingClientRect()
    if (r.top < 0 || r.bottom > window.innerHeight) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  /** Asks the site PC for a clip. Gives its address, and what that address
   *  was sending before, so as not to take that for the new clip. */
  const ask = async (d, t) => {
    stopCurrent()
    const known = urls.current[cameraId]
    let old = known ? await clipAt(known) : null
    const { data } = await api.post('/playback/start', { camera_id: +cameraId, at: atOf(d, t) })
    const url = data?.data?.hls_url
    const stream = data?.data?.stream || null
    if (url && url !== known) old = await clipAt(url)
    if (url) urls.current[cameraId] = url
    return { url, old, stream, message: data?.message }
  }

  /** Asks for the footage from a moment. `next` is set when it carries on
   *  from the clip on screen: { poster, asked }, its last picture and the
   *  request already made for it, if any. */
  const view = async (d = date, t = time, next = null) => {
    if (!cameraId) { push('Pick a camera first', 'error'); return }
    if (!next) fails.current = 0
    const info = rec?.[String(cameraId)]
    const ready = readyLimit()
    // A camera added less than 5 minutes ago: nothing is ready yet.
    if (!next && info?.oldest && ready < fromAt(info.oldest)) {
      const at = new Date(fromAt(info.oldest).getTime() + READY_SECS * 1000)
      push(`Recording started at ${hhmm(fromAt(info.oldest))}. Playback is ready from ${hhmm(at)}.`, 'info')
      return
    }
    // The last 5 minutes are still being recorded: play from just before.
    if (!next && fromParts(d, t) > ready) {
      ;[d, t] = toParts(ready)
      setDate(d); setTime(t)
      push(`The last 5 minutes are not ready for playback yet. Playing from ${t}.`, 'info')
    }
    // Say so when the site PC can't help; it is still asked: the recorder
    // may hold the moment, and a report may simply be late.
    if (next) { /* said when it was first asked for */ }
    else if (info && !info.online) {
      push(`The site PC last reported ${agoLabel(info.reported_ago_s)}. `
        + 'It must be on, with NorisVue open, to play footage.', 'info')
    } else if (info?.spans?.length && !isRecorded(info.spans, atOf(d, t))) {
      push('That moment is not in the site PC\'s recordings. Trying the recorder.', 'info')
    }
    const my = lastAsk.current = ++reqId.current
    if (!next) { setBusy(true); setWaiting(true); setSrc(null); showScreen() }
    queued.current = null
    try {
      const { url, old, stream, message } = await (next?.asked || ask(d, t))
      if (my !== reqId.current) {
        // Called off while it was on its way. When a newer request took its
        // place there is nothing to stop: both use the same stream name.
        if (stream && reqId.current !== lastAsk.current) api.post('/playback/stop', { stream }).catch(() => {})
        return
      }
      lastStream.current = stream
      if (!url) {
        setWaiting(false); setSrc(null)
        push(message || 'Could not start playback for that time', 'error')
        return
      }
      const name = cams.find((c) => String(c.id) === String(cameraId))?.name || 'Camera'
      clip.current = { name, at: fromParts(d, t) }
      shownSec.current = -1
      setSrc({ url, old, poster: next?.poster, no: my }); setWaiting(false); setPlaying(clip.current)
    } catch (e) {
      if (my !== reqId.current) return
      setWaiting(false); setSrc(null)
      push(e?.response?.data?.message || 'Playback request failed', 'error')
    } finally {
      setBusy(false)
    }
  }

  /** Where the footage goes on after `secs` of the clip on screen, across any
   *  gap in the recordings; null if there is none. */
  const nextMoment = (secs) => {
    const when = new Date(clip.current.at.getTime() + secs * 1000)
    const spans = rec?.[String(cameraId)]?.spans
    if (!spans?.length) return when
    const at = atOf(...toParts(when))
    const span = spans.find(([, z]) => z > at)
    if (!span) return null
    return span[0] > at ? fromAt(span[0]) : when
  }

  /** The clip on screen is about to run out: ask for the next part now. */
  const queueNext = (secs) => {
    const when = clip.current && secs >= NEXT_SECS && nextMoment(secs)
    if (!when) return
    const asked = ask(...toParts(when))
    asked.catch(() => {})                 // told when it is needed: see view
    queued.current = { when, asked }
  }

  /** The clip on screen has played out, or was cut off: carry on from where
   *  the picture stopped. */
  const carryOn = (poster) => {
    if (!clip.current) return
    const secs = Math.max(0, shownSec.current)
    fails.current = secs < 3 ? fails.current + 1 : 0
    if (fails.current >= 3) {
      clearClip()
      push('This footage keeps breaking off. Try another time, or try again shortly.', 'error')
      return
    }
    const { when = nextMoment(secs), asked } = queued.current || {}
    if (!when) {
      clearClip()
      push(`No more footage after ${stamp(chosen)}.`, 'info')
      return
    }
    const [d, t] = toParts(when)
    setDate(d); setTime(t)
    view(d, t, { poster, asked })
  }

  /** Sets the date and time from a Date, never later than can be played. */
  const pickMoment = (when) => {
    const ready = readyLimit()
    const [d, t] = toParts(when > ready ? ready : when)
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
  const info = rec ? rec[String(cameraId)] : undefined   // undefined: not known
  const daySpans = info ? info.spans.map((s) => spanOnDate(s, date)).filter(Boolean) : null
  const badge = rec && cam ? pcBadge(info) : null

  if (loading) return <div className="loading"><div className="spinner" />Loading cameras…</div>

  return (
    <>
      <PageHead title="Playback">
        Footage recorded on the site PC, kept for the days chosen in NorisVue.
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
            <div className="pb-screen" ref={screenRef}>
              {src ? (
                <>
                  <PlaybackPlayer key={src.no} src={src.url} old={src.old} poster={src.poster}
                    onTime={followClip} onSoon={queueNext} onEnd={carryOn} />
                  {playing && (
                    <div className="pb-osd">
                      <span className="osd-rec"><i />Playback</span>
                      <span className="osd-text">{playing.name} · {stamp(chosen)}</span>
                    </div>
                  )}
                </>
              ) : (
                <div className="pb-idle">
                  {waiting ? (
                    <>
                      <div className="spinner" />
                      <h3>Requesting footage…</h3>
                      <p>Asking the site PC for {cam?.name || 'this camera'} at {stamp(chosen)}.</p>
                    </>
                  ) : (
                    <>
                      <div className="empty-ico"><Icon name="play" size={24} /></div>
                      <h3>Pick a time and tap “View footage”</h3>
                      <p>{daySpans
                        ? 'The shaded parts of the timeline are recorded on the site PC.'
                        : 'Footage is played from the site PC’s recordings for the moment you choose.'}</p>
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
              <Timeline date={date} time={time} spans={daySpans}
                onPick={(secs) => { setTime(hms(secs)); clearClip() }} />
              {daySpans && (
                <div className="tl-legend">
                  <span className="tl-key" aria-hidden="true" />
                  {daySpans.length
                    ? 'Recorded on the site PC'
                    : `Nothing recorded on the site PC on ${longDate(chosen)}`}
                </div>
              )}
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
                    min={info?.oldest ? info.oldest.slice(0, 10) : undefined}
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
              {badge && (
                <div className="pb-meta">
                  <span className="muted small">Site PC</span>
                  <span className={`badge ${badge[0]}`}>{badge[0] === 'badge-ok' && <i />}{badge[1]}</span>
                </div>
              )}
              {info && (
                <div className="pb-meta">
                  <span className="muted small">Keeps {keepLabel(info.keep_days)}</span>
                  <span className="small">
                    {!info.oldest ? 'Nothing recorded yet'
                      : readyLimit() < fromAt(info.oldest)
                        ? `Ready for playback at ${hhmm(new Date(fromAt(info.oldest).getTime() + READY_SECS * 1000))}`
                        : <>From {stamp(fromAt(info.oldest))}</>}
                  </span>
                </div>
              )}
              <p className="hint" style={{ margin: 0 }}>
                Footage comes from the site PC’s recordings. NorisVue must be open and
                signed in on that PC. Footage can be played once it is 5 minutes old.
                A moment it did not record is asked of the recorder.
              </p>
            </div>
          </aside>
        </div>
      )}
    </>
  )
}
