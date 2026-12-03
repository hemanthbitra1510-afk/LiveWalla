import Modal from './Modal'

// Where the installer lives. Relative by default, so it is served from the
// same domain as the site — upload the file to the web root (the folder that
// holds index.html). Override with VITE_SETUP_URL if it is hosted elsewhere.
export const SETUP_FILE = import.meta.env.VITE_SETUP_URL || '/LiveWalla.exe'
export const SETUP_NAME = 'LiveWalla.exe'

/** The three steps, shown wherever the download appears. */
function Steps() {
  return (
    <ol className="setup-steps">
      <li>Copy the file to the computer at your camera site.</li>
      <li>Right-click it and choose <strong>Run as administrator</strong>.</li>
      <li>Sign in with this account, enter the camera details, and press one button.</li>
    </ol>
  )
}

export function DownloadButton({ label = 'Download setup app', ghost }) {
  return (
    <a className={`btn ${ghost ? 'btn-ghost' : 'btn-primary'}`}
       href={SETUP_FILE} download={SETUP_NAME}>
      <span aria-hidden="true">↓</span>{label}
    </a>
  )
}

/**
 * Card for the dashboard — always available once signed in. Viewers get the
 * watching side only: the app's Live view shows the same cameras as here.
 */
export function DownloadCard({ viewer }) {
  return (
    <div className="card download-card">
      <div className="download-body">
        <div className="grow">
          {viewer ? (
            <>
              <h3 style={{ marginTop: 0 }}>Watch on your Windows PC</h3>
              <p className="muted small" style={{ marginTop: 0, marginBottom: 0 }}>
                Download the Live Walla app and sign in with this account: every
                camera you can see here appears in its <strong>Live view</strong>.
                Windows only.
              </p>
            </>
          ) : (
            <>
              <h3 style={{ marginTop: 0 }}>Camera Setup app</h3>
              <p className="muted small" style={{ marginTop: 0 }}>
                Installs everything needed at a camera site and adds the camera to
                your account automatically. Its <strong>Live view</strong> tab also
                shows all your cameras, on any Windows PC. Windows only.
              </p>
              <Steps />
            </>
          )}
        </div>
        <div className="download-action">
          <DownloadButton label={viewer ? 'Download app' : undefined} />
          <div className="hint center" style={{ marginTop: 8 }}>{SETUP_NAME}</div>
        </div>
      </div>
    </div>
  )
}

/** Shown once, immediately after an account is created. */
export function WelcomeModal({ onClose, company }) {
  return (
    <Modal
      title="Your account is ready"
      onClose={onClose}
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose}>I'll do this later</button>
          <a className="btn btn-primary" href={SETUP_FILE} download={SETUP_NAME}
             onClick={onClose}>
            <span aria-hidden="true">↓</span>Download setup app
          </a>
        </>
      }
    >
      <p style={{ marginTop: 0 }}>
        Welcome{company ? <>, <strong>{company}</strong></> : ''}. One more step
        before you can watch anything: the cameras need connecting.
      </p>
      <p className="muted small">
        The Camera Setup app does that for you. Run it on the computer at your
        site and it installs what it needs, finds your cameras, and adds them
        here — no configuration by hand.
      </p>
      <Steps />
      <p className="hint" style={{ marginBottom: 0 }}>
        You can download it again at any time from the dashboard.
      </p>
    </Modal>
  )
}
