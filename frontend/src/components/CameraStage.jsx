import { forwardRef, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import VideoPlayer from './VideoPlayer'
import Icon from './Icon'
import Clock from './Clock'

/*
 * One camera full screen. Swipe or drag sideways, swipe two fingers on a
 * touchpad, turn the mouse wheel, press ← / →, or use the side arrows to
 * slide to the next camera.
 *
 * The cameras either side are already playing, just off screen, so the next
 * picture slides in live rather than starting with "Connecting…". Each slide
 * is keyed by camera, so the one sliding into view keeps its player.
 */

const SWIPE_SHARE = 0.18     // drag this share of the width to change camera…
const FLICK_SPEED = 0.45     // …or flick faster than this (px per ms)
const EDGE_GIVE   = 0.3      // pull past the first or last camera: it gives a little
const IDLE_MS     = 2600     // hide the controls and pointer after this long
const PAD_SHARE   = 0.12     // a touchpad swipe this share of the width (…
const PAD_MAX_PX  = 180      // …or this many pixels) changes camera
const WHEEL_STEP  = 50       // mouse wheel travel that moves one camera
const WHEEL_REST  = 180      // a pause this long ends one touchpad swipe

const CameraStage = forwardRef(function CameraStage({ cams, id, onChange, onClose }, ref) {
  const open = id != null
  const n = cams.length
  const index = open ? cams.findIndex((c) => c.id === id) : -1
  // Every way round, left or right, from the last camera back to the first.
  // With two cameras the one before and the one after are the same camera:
  // it waits on the side it will slide in from (`side`), moved there off
  // screen just before it does.
  const two = n === 2
  const [side, setSide] = useState(1)
  const prev = index < 0 || n < 2 ? -1 : (index - 1 + n) % n
  const next = index < 0 || n < 2 ? -1 : (index + 1) % n

  const slides = index < 0 ? [] : two
    ? [{ cam: cams[index], off: 0 }, { cam: cams[next], off: side }]
    : [
      prev >= 0 && { cam: cams[prev], off: -1 },
      { cam: cams[index], off: 0 },
      next >= 0 && { cam: cams[next], off: 1 },
    ].filter(Boolean)

  // A slide that moves two places (with three cameras, the one before
  // becomes the one after) goes behind the scenes, not across the picture.
  const lastOff = useRef({})
  useLayoutEffect(() => {
    lastOff.current = Object.fromEntries(slides.map((s) => [s.cam.id, s.off]))
  })

  const trackRef = useRef(null)
  const drag = useRef(null)

  const bump = (dir) => trackRef.current?.animate?.(
    [{ transform: 'none' }, { transform: `translateX(${-dir * 28}px)` }, { transform: 'none' }],
    { duration: 320, easing: 'cubic-bezier(.3, .7, .3, 1)' })

  // Two cameras: put the other one, off screen, on the side it comes in from.
  const sideFor = (dir) => {
    if (!two || side === dir) return
    flushSync(() => setSide(dir))
    trackRef.current?.getBoundingClientRect()   // settled there before it slides
  }

  const go = (dir) => {
    const j = dir > 0 ? next : prev
    if (j < 0) { bump(dir); return }
    sideFor(dir)
    if (two) setSide(-dir)      // the camera leaving goes out the other side
    onChange(cams[j].id)
  }
  const goRef = useRef(go)
  goRef.current = go
  const navRef = useRef(null)
  navRef.current = { prev, next, sideFor }

  // Double-click closes, but not the double-click that opened it: its second
  // click lands here, on the camera that just opened.
  const openedAt = useRef(0)
  useEffect(() => { if (open) openedAt.current = performance.now() }, [open])
  const onDoubleClick = () => {
    if (performance.now() - openedAt.current > 700) onClose()
  }

  // The camera went away (deleted, or no longer shared): leave full screen.
  useEffect(() => { if (open && index < 0) onClose() }, [open, index, onClose])

  useEffect(() => {
    if (!open) return
    const onKey = (e) => {
      if (e.key === 'ArrowRight') { e.preventDefault(); goRef.current(1) }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); goRef.current(-1) }
      else if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  // Controls fade away while the video is just being watched.
  const [idle, setIdle] = useState(false)
  const idleTimer = useRef(null)
  const wake = () => {
    setIdle(false)
    clearTimeout(idleTimer.current)
    idleTimer.current = setTimeout(() => setIdle(true), IDLE_MS)
  }
  const wakeRef = useRef(wake)
  wakeRef.current = wake
  useEffect(() => {
    if (open) wake()
    return () => clearTimeout(idleTimer.current)
  }, [open])

  /* ---- swipe / drag: moves the slides directly, without re-rendering ---- */

  const setDrag = (px) => trackRef.current?.style.setProperty('--drag', `${px}px`)

  // Touchpad (two fingers sideways) and mouse wheel. Listened to directly,
  // not through React, so the page neither scrolls nor swipes "back".
  useEffect(() => {
    const track = trackRef.current
    if (!open || !track) return
    const w = { dx: 0, dy: 0, until: 0, timer: null }
    const drag = (px) => track.style.setProperty('--drag', `${px}px`)

    // Lifted short of a change: glide back.
    const settle = () => {
      w.dx = 0
      w.dy = 0
      delete track.dataset.drag
      drag(0)
    }
    const change = (dir, now) => {
      w.dx = 0
      w.dy = 0
      w.until = now + 400
      delete track.dataset.drag
      drag(0)
      flushSync(() => goRef.current(dir))   // glide from where the fingers left it
    }

    const onWheel = (e) => {
      if (e.ctrlKey) return                   // pinch to zoom
      e.preventDefault()
      wakeRef.current()
      clearTimeout(w.timer)
      const now = performance.now()
      // Just changed: the rest of that swipe's momentum is not a new swipe.
      if (now < w.until) { w.until = Math.max(w.until, now + WHEEL_REST); return }

      const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? track.clientWidth : 1
      const x = e.deltaX * unit
      const y = e.deltaY * unit

      if (Math.abs(x) >= Math.abs(y)) {
        // Sideways: the picture follows the fingers, like a drag.
        w.dx -= x
        const { prev: p, next: q, sideFor } = navRef.current
        if (w.dx) sideFor(w.dx < 0 ? 1 : -1)
        const blocked = (w.dx > 0 && p < 0) || (w.dx < 0 && q < 0)
        if (!blocked && Math.abs(w.dx) > Math.min(track.clientWidth * PAD_SHARE, PAD_MAX_PX)) {
          change(w.dx < 0 ? 1 : -1, now)
          return
        }
        track.dataset.drag = ''
        drag(blocked ? w.dx * EDGE_GIVE : w.dx)
      } else {
        // Up / down: each notch of a mouse wheel is one camera.
        w.dy += y
        if (Math.abs(w.dy) >= WHEEL_STEP) {
          change(w.dy > 0 ? 1 : -1, now)
          return
        }
      }
      w.timer = setTimeout(settle, WHEEL_REST)
    }

    track.addEventListener('wheel', onWheel, { passive: false })
    return () => {
      track.removeEventListener('wheel', onWheel)
      clearTimeout(w.timer)
    }
  }, [open])

  const onPointerDown = (e) => {
    if (e.pointerType === 'mouse' && e.button !== 0) return
    drag.current = { pid: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, on: false,
                     lastX: e.clientX, lastT: e.timeStamp, v: 0 }
  }

  const onPointerMove = (e) => {
    const d = drag.current
    if (!d || d.pid !== e.pointerId) return
    const dx = e.clientX - d.x
    if (!d.on) {
      // Only a mostly sideways movement is a swipe.
      if (Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(e.clientY - d.y)) return
      d.on = true
      trackRef.current.setPointerCapture?.(e.pointerId)
      trackRef.current.dataset.drag = ''
    }
    if (dx) navRef.current.sideFor(dx < 0 ? 1 : -1)
    const dt = e.timeStamp - d.lastT
    if (dt > 0) d.v = 0.8 * ((e.clientX - d.lastX) / dt) + 0.2 * d.v
    d.lastX = e.clientX
    d.lastT = e.timeStamp
    const blocked = (dx > 0 && prev < 0) || (dx < 0 && next < 0)
    d.dx = blocked ? dx * EDGE_GIVE : dx
    setDrag(d.dx)
  }

  const onPointerEnd = (e) => {
    const d = drag.current
    if (!d || d.pid !== e.pointerId) return
    drag.current = null
    if (!d.on) return
    // Let go: the slides glide from where the finger left them.
    delete trackRef.current.dataset.drag
    setDrag(0)
    const far = Math.abs(d.dx) > trackRef.current.clientWidth * SWIPE_SHARE
    const flick = Math.abs(d.v) > FLICK_SPEED && Math.abs(d.dx) > 24
    if (e.type === 'pointerup' && (far || flick)) {
      const dir = d.dx < 0 ? 1 : -1
      if ((dir > 0 ? next : prev) >= 0) go(dir)
    }
  }

  const cam = index >= 0 ? cams[index] : null

  return (
    <div ref={ref} className={`stage${open ? ' open' : ''}${idle ? ' idle' : ''}`}
      onPointerMove={wake} onPointerDown={wake} aria-hidden={!open}>
      {open && cam && (
        <>
          <div className="stage-track" ref={trackRef}
            onPointerDown={onPointerDown} onPointerMove={onPointerMove}
            onPointerUp={onPointerEnd} onPointerCancel={onPointerEnd}
            onDoubleClick={onDoubleClick}>
            {slides.map(({ cam: c, off }) => {
              const was = lastOff.current[c.id]
              const jump = was !== undefined && Math.abs(was - off) > 1
              return (
                <div key={c.id} className="stage-slide" aria-hidden={off !== 0}
                  style={{
                    transform: `translate3d(calc(${off * 100}% + var(--drag, 0px)), 0, 0)`,
                    ...(jump && { transition: 'none' }),
                  }}>
                  <div className="live-dot"><i />LIVE</div>
                  {c.hls_url
                    ? <VideoPlayer src={c.hls_url} />
                    : (
                      <div className="tile-msg">
                        <Icon name="video-off" size={26} />
                        <div>Not configured</div>
                        <div className="small">This camera has no stream address yet.</div>
                      </div>
                    )}
                  <div className="tile-bar">
                    <span className="tile-name">
                      {[c.name, c.location].filter(Boolean).join(' · ')}
                    </span>
                    <Clock className="tile-time" />
                  </div>
                </div>
              )
            })}
          </div>

          {prev >= 0 && (
            <button type="button" className="stage-nav prev" onClick={() => go(-1)}
              title="Previous camera (←)" aria-label="Previous camera">
              <Icon name="chevron-left" size={26} />
            </button>
          )}
          {next >= 0 && (
            <button type="button" className="stage-nav next" onClick={() => go(1)}
              title="Next camera (→)" aria-label="Next camera">
              <Icon name="chevron-right" size={26} />
            </button>
          )}

          <div className="stage-ui">
            {n > 1 && <span className="stage-count">{index + 1} / {n}</span>}
            <button type="button" className="tile-btn" onClick={onClose}
              title="Exit full screen" aria-label={`Exit full screen: ${cam.name}`}>
              <Icon name="minimize" size={16} />
            </button>
          </div>
        </>
      )}
    </div>
  )
})

export default CameraStage
