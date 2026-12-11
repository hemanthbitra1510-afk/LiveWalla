import { useRef } from 'react'
import { Link } from 'react-router-dom'
import VideoPlayer from './VideoPlayer'
import Icon from './Icon'
import Clock from './Clock'
import { toggleFullscreen, useFullscreen } from './fullscreen'

export default function CameraTile({ camera }) {
  const ref = useRef(null)
  const full = useFullscreen(ref)
  const fullLabel = full ? 'Exit full screen' : 'Full screen'

  return (
    // Double-click a tile to watch that camera full screen.
    <div className="tile" ref={ref} onDoubleClick={() => toggleFullscreen(ref.current)}>
      <div className="live-dot"><i />LIVE</div>

      <div className="tile-tools" onDoubleClick={(e) => e.stopPropagation()}>
        <Link className="tile-btn" to={`/playback?camera=${camera.id}`}
          title="Play back recorded footage" aria-label={`Play back ${camera.name}`}>
          <Icon name="history" size={16} />
        </Link>
        <button type="button" className="tile-btn" onClick={() => toggleFullscreen(ref.current)}
          title={fullLabel} aria-label={`${fullLabel}: ${camera.name}`}>
          <Icon name={full ? 'minimize' : 'maximize'} size={16} />
        </button>
      </div>

      {camera.hls_url
        ? <VideoPlayer src={camera.hls_url} />
        : (
          <>
            <video />
            <div className="tile-msg">
              <Icon name="video-off" size={26} />
              <div>Not configured</div>
              <div className="small">This camera has no stream address yet.</div>
            </div>
          </>
        )}

      <div className="tile-bar">
        <span className="tile-name"
          title={[camera.name, camera.location, camera.stream_name].filter(Boolean).join(' · ')}>
          {camera.name}
        </span>
        <Clock className="tile-time" />
      </div>
    </div>
  )
}
