import { useEffect, useRef, useState } from 'react'
import Hls from 'hls.js'

/**
 * Continuous live HLS player.
 * Recovers from network/media errors on its own and stays pinned to the
 * live edge, so a camera that blips comes back without user action.
 */
export default function VideoPlayer({ src, muted = true }) {
  const videoRef = useRef(null)
  const hlsRef = useRef(null)
  const retryRef = useRef(null)
  const [state, setState] = useState('loading') // loading | playing | error

  useEffect(() => {
    const video = videoRef.current
    if (!video || !src) { setState('error'); return }

    let dead = false
    let fails = 0          // restarts in a row that never got as far as playing

    const stop = () => {
      clearTimeout(retryRef.current)
      hlsRef.current?.destroy()
      hlsRef.current = null
    }

    // Throw the player away and start again from the camera's address.
    //
    // The stream server gives each viewer a session tied to the network they
    // connected from. After a network change (Wi-Fi to mobile data, another
    // Wi-Fi, a VPN, a router restart) it refuses that session with 401, and
    // retrying the old playlist can never succeed: only a fresh start, which
    // gets a new session, does. The same cure covers a stream that vanished
    // while the site PC reconnects. Retries slow down if it keeps failing,
    // and after a few the tile says so while it keeps trying.
    const restart = () => {
      if (dead) return
      stop()
      fails += 1
      setState(fails > 3 ? 'error' : 'loading')
      retryRef.current = setTimeout(start, Math.min(500 + (fails - 1) * 2000, 10000))
    }

    const start = () => {
      if (dead) return

      if (Hls.isSupported()) {
        const hls = new Hls({
          // Sit a few segments back from the live edge. Chasing the edge too
          // closely is what makes a stream stutter whenever a segment is a
          // fraction late; a small cushion absorbs that.
          lowLatencyMode: false,
          // Three segments back from live (~6 s). Enough cushion to ride out a
          // late segment, without the long delay a bigger buffer would add.
          liveSyncDurationCount: 3,
          liveMaxLatencyDurationCount: 6,
          maxBufferLength: 12,
          maxMaxBufferLength: 24,
          maxBufferHole: 0.5,
          // Start playing as soon as there is something to show.
          startFragPrefetch: true,
          // Never let the browser silently switch to a lower quality mid-stream;
          // there is only one, and the switching logic just adds hitches.
          abrEwmaDefaultEstimate: 5000000,
          // Nudge past tiny gaps rather than stalling on them.
          nudgeMaxRetry: 20,
          nudgeOffset: 0.1,
          highBufferWatchdogPeriod: 1,
          // Keep trying through brief network hiccups.
          fragLoadingMaxRetry: 8,
          fragLoadingRetryDelay: 500,
          manifestLoadingMaxRetry: 6,
          levelLoadingMaxRetry: 6,
          backBufferLength: 10,
          enableWorker: true,
        })
        hlsRef.current = hls
        hls.loadSource(src)
        hls.attachMedia(video)

        hls.on(Hls.Events.MANIFEST_PARSED, () => {
          video.play().then(() => setState('playing')).catch(() => setState('playing'))
        })

        // Video is actually arriving: the stream is healthy again.
        hls.on(Hls.Events.FRAG_BUFFERED, () => {
          if (fails) { fails = 0; setState('playing') }
        })

        // Only jump forward if we have fallen a long way behind. Frequent
        // small corrections are themselves a source of visible stutter.
        hls.on(Hls.Events.LEVEL_UPDATED, () => {
          if (!video.buffered.length) return
          const end = video.buffered.end(video.buffered.length - 1)
          if (end - video.currentTime > 30) video.currentTime = end - 4
        })

        // A 404 on a segment means it was deleted before we asked for it —
        // we have drifted too far behind. Retrying the missing file never
        // succeeds; the only cure is to rejoin at the live edge.
        let missCount = 0
        const rejoinLive = () => {
          missCount = 0
          try {
            hls.stopLoad()
            hls.startLoad(-1)          // -1 = start at the live edge
            if (video.buffered.length) {
              video.currentTime = video.buffered.end(video.buffered.length - 1)
            }
          } catch {
            restart()
          }
        }

        let mediaRecovered = false
        hls.on(Hls.Events.ERROR, (_e, data) => {
          const code = data.response?.code

          // Session refused (see restart): only a fresh start helps.
          if (code === 401 || code === 403) { restart(); return }

          if (data.details === Hls.ErrorDetails.FRAG_LOAD_ERROR && code === 404) {
            if (++missCount >= 3) rejoinLive()
            return
          }

          if (!data.fatal) return

          // A decoding hiccup: hls.js can usually recover in place, once.
          if (data.type === Hls.ErrorTypes.MEDIA_ERROR && !mediaRecovered) {
            mediaRecovered = true
            hls.recoverMediaError()
            return
          }

          // Anything else fatal (the network dropped, the stream went away
          // while the site PC reconnects): start over.
          restart()
        })
      } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
        // Safari plays HLS itself and handles its own sessions.
        video.src = src
        video.addEventListener('loadedmetadata', () => {
          fails = 0
          video.play().then(() => setState('playing')).catch(() => setState('playing'))
        }, { once: true })
        video.addEventListener('error', restart, { once: true })
      } else {
        setState('error')
      }
    }

    // Back online after a drop or a network switch: reconnect straight away
    // rather than waiting for the old connection to time out.
    const onOnline = () => { fails = 0; restart() }
    window.addEventListener('online', onOnline)

    start()
    return () => {
      dead = true
      window.removeEventListener('online', onOnline)
      stop()
    }
  }, [src])

  return (
    <>
      <video ref={videoRef} muted={muted} playsInline autoPlay />
      {state === 'loading' && (
        <div className="tile-msg"><div className="spinner" />Connecting…</div>
      )}
      {state === 'error' && (
        <div className="tile-msg">
          <div>Stream unavailable</div>
          <div className="small">Check that the camera relay is running on the site PC.</div>
        </div>
      )}
    </>
  )
}
