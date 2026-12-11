import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import VideoPlayer from './VideoPlayer'
import Icon from './Icon'
import Clock from './Clock'
import { toggleFullscreen, useFullscreen } from './fullscreen'

export default function CameraTile({ camera }) {
  const ref = useRef(null)
  const full = useFullscreen(ref)
  const [zoom, setZoom] = useState(1)
  const fullLabel = full ? 'Exit full screen' : 'Full screen'
  const changeZoom = (next) => setZoom(Math.max(1, Math.min(4, Number(next.toFixed(1)))))
  const zoomIn = () => changeZoom(zoom + 0.25)
  const zoomOut = () => changeZoom(zoom - 0.25)
  const resetZoom = () => setZoom(1)

  return (
    // Double-click a tile to watch that camera full screen.
    <div className="tile" ref={ref}
      style={{ '--camera-zoom': zoom }}
      onDoubleClick={() => toggleFullscreen(ref.current)}
      onWheel={(e) => {
        if (e.ctrlKey || e.metaKey) {
          e.preventDefault()
          changeZoom(zoom + (e.deltaY < 0 ? 0.25 : -0.25))
        }
      }}>
      <div className="live-dot"><i />LIVE</div>

      <div className="tile-tools" onDoubleClick={(e) => e.stopPropagation()}>
        <button type="button" className="tile-btn" onClick={zoomOut}
          disabled={zoom <= 1} title="Zoom out" aria-label={`Zoom out: ${camera.name}`}>
          −
        </button>
        <button type="button" className="tile-btn zoom-reset" onClick={resetZoom}
          disabled={zoom <= 1} title="Reset zoom" aria-label={`Reset zoom: ${camera.name}`}>
          {zoom.toFixed(1)}×
        </button>
        <button type="button" className="tile-btn" onClick={zoomIn}
          disabled={zoom >= 4} title="Zoom in" aria-label={`Zoom in: ${camera.name}`}>
          <Icon name="plus" size={16} />
        </button>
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
