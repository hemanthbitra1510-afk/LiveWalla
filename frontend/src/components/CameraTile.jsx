import VideoPlayer from './VideoPlayer'

export default function CameraTile({ camera }) {
  return (
    <div className="tile">
      <div className="live-dot"><i />LIVE</div>
      {camera.hls_url
        ? <VideoPlayer src={camera.hls_url} />
        : (
          <>
            <video />
            <div className="tile-msg">
              <div>Not configured</div>
              <div className="small">This camera has no stream address yet.</div>
            </div>
          </>
        )}
      <div className="tile-bar">
        <div>
          <div className="tile-name">{camera.name}</div>
          <div className="tile-loc">{camera.location || '—'}</div>
        </div>
        <span className="mono small muted">{camera.stream_name}</span>
      </div>
    </div>
  )
}
