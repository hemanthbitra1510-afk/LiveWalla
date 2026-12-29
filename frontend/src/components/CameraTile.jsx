import { useRef } from 'react'
import { Link } from 'react-router-dom'
import VideoPlayer from './VideoPlayer'
import Icon from './Icon'
import Clock from './Clock'
import { toggleFullscreen, useFullscreen } from './fullscreen'

/** `onFull`, when given, opens the camera in the swipeable full-screen view
 *  instead of making this one tile full screen. `onDelete`, when given (to
 *  owners), adds a button that asks to delete the camera. */
export default function CameraTile({ camera, onFull, onDelete }) {
  const ref = useRef(null)
  const full = useFullscreen(ref)
  const fullLabel = full ? 'Exit full screen' : 'Full screen'
  const toggle = () => (onFull ? onFull(camera) : toggleFullscreen(ref.current))

  return (
    // Click a tile to open that camera full screen (double-click where there
    // is no full-screen viewer to open).
    <div className={`tile${onFull ? ' clickable' : ''}`} ref={ref}
      onClick={onFull ? toggle : undefined}
      onDoubleClick={onFull ? undefined : toggle}
      title={onFull ? `Open ${camera.name}` : undefined}>
      <div className="live-dot"><i />LIVE</div>

      {/* The buttons do their own thing, not also open the camera. */}
      <div className="tile-tools" onClick={(e) => e.stopPropagation()}
        onDoubleClick={(e) => e.stopPropagation()}>
        <Link className="tile-btn" to={`/playback?camera=${camera.id}`}
          title="Play back recorded footage" aria-label={`Play back ${camera.name}`}>
          <Icon name="history" size={16} />
        </Link>
        <button type="button" className="tile-btn" onClick={toggle}
          title={fullLabel} aria-label={`${fullLabel}: ${camera.name}`}>
          <Icon name={full ? 'minimize' : 'maximize'} size={16} />
        </button>
        {onDelete && (
          <button type="button" className="tile-btn danger" onClick={() => onDelete(camera)}
            title="Delete camera" aria-label={`Delete ${camera.name}`}>
            <Icon name="trash" size={16} />
          </button>
        )}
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
