import { useEffect, useState } from 'react'

/* Full-screen helpers for camera tiles and the camera wall. */

const current = () => document.fullscreenElement || document.webkitFullscreenElement || null

/** Enters full screen on `el`, or leaves it if something is already full screen. */
export function toggleFullscreen(el) {
  if (!el) return
  if (current()) {
    const exit = document.exitFullscreen || document.webkitExitFullscreen
    exit?.call(document)
    return
  }
  const enter = el.requestFullscreen || el.webkitRequestFullscreen
  if (enter) {
    enter.call(el)?.catch?.(() => {})
    return
  }
  // iPhone Safari only lets a <video> itself go full screen.
  el.querySelector('video')?.webkitEnterFullscreen?.()
}

/** True while the element behind `ref` is the one shown full screen. */
export function useFullscreen(ref) {
  const [on, setOn] = useState(false)

  useEffect(() => {
    const sync = () => setOn(!!ref.current && current() === ref.current)
    document.addEventListener('fullscreenchange', sync)
    document.addEventListener('webkitfullscreenchange', sync)
    return () => {
      document.removeEventListener('fullscreenchange', sync)
      document.removeEventListener('webkitfullscreenchange', sync)
    }
  }, [ref])

  return on
}
