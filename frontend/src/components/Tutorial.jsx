import { useEffect, useState } from 'react'
import { useAuth } from '../api/auth'
import { SETUP_FILE, SETUP_NAME } from './SetupDownload'
import Icon from './Icon'

/*
 * Guided, step-by-step tutorial.
 *
 * Behaviour asked for:
 *  - Shows every time the website is opened or reloaded. (The component only
 *    mounts on a full page load, so moving between pages does not re-trigger
 *    it.)
 *  - Walks through the app one step at a time (Back / Next / Finish).
 *  - Step 2 is the Setup app, the only way recorders and cameras are added:
 *    the user downloads & installs it and the tour exits.
 *  - Ticking "Don't show this again" permanently stops it — once chosen, it
 *    never appears again on this device.
 */

const DISABLED_KEY = 'noris_tutorial_disabled'   // localStorage — permanent opt-out

const STEPS = [
  {
    icon: 'sparkles',
    title: 'Welcome to Live Walla',
    body: (
      <>
        <p style={{ marginTop: 0 }}>
          This quick tour shows you how to get your cameras online and watch
          them live. It only takes a minute.
        </p>
        <p className="muted small" style={{ marginBottom: 0 }}>
          Use <strong>Next</strong> to move through the steps, or close it any
          time — it will greet you again next time you open the app.
        </p>
      </>
    ),
  },
  {
    icon: 'layout-dashboard',
    title: 'Step 1 — The Dashboard',
    body: (
      <>
        <p style={{ marginTop: 0 }}>
          The <strong>Dashboard</strong> is your home base. It shows how many
          cameras, recorders and users you have, plus your sites and recent
          activity.
        </p>
        <p className="muted small" style={{ marginBottom: 0 }}>
          You can always come back to it from the menu on the left.
        </p>
      </>
    ),
  },
  {
    icon: 'download',
    title: 'Step 2 — Install the Setup app',
    // Final step: download & install, then the tour exits.
    branch: true,
    body: (
      <>
        <p style={{ marginTop: 0 }}>
          The quickest way to get going: download the
          <strong> Camera Setup app</strong> and run it on the computer at your
          camera site. It installs everything and adds your recorder and cameras
          <strong> automatically</strong>.
        </p>
        <ol className="setup-steps">
          <li>Copy the file to the computer at your camera site.</li>
          <li>Right-click it and choose <strong>Run as administrator</strong>.</li>
          <li>Sign in, enter the camera details, and press one button.</li>
        </ol>
        <p className="muted small" style={{ marginBottom: 0 }}>
          Press <strong>Download &amp; install</strong> below and you're done.
          Once a camera is streaming, open <strong>Live View</strong> to watch it,
          here or in the app's <strong>Live view</strong> tab.
        </p>
      </>
    ),
  },
]

/*
 * Viewers can only reach the Dashboard overview and Live View, so the setup /
 * recorder / camera steps do not apply to them — they get a short tour.
 */
const VIEWER_STEPS = [
  {
    icon: 'sparkles',
    title: 'Welcome to Live Walla',
    body: (
      <>
        <p style={{ marginTop: 0 }}>
          This quick tour shows you around. It only takes a moment.
        </p>
        <p className="muted small" style={{ marginBottom: 0 }}>
          Your account is set up to <strong>watch cameras</strong> — everything
          is ready for you already.
        </p>
      </>
    ),
  },
  {
    icon: 'video',
    title: 'Watch Live',
    body: (
      <>
        <p style={{ marginTop: 0 }}>
          Open <strong>Live View</strong> from the menu on the left to watch your cameras
          in real time. Arrange several on one wall and keep an eye on every
          site at once.
        </p>
        <p className="muted small" style={{ marginBottom: 0 }}>
          The <strong>Dashboard</strong> shows a quick overview of your sites
          and cameras. On a Windows PC you can also watch in the Live Walla
          app — download it from the Dashboard. That's it — you're ready to go! 🎉
        </p>
      </>
    ),
  },
]

export default function Tutorial() {
  const { isViewer } = useAuth()
  const [step, setStep] = useState(0)
  const [open, setOpen] = useState(false)
  const [dontShow, setDontShow] = useState(false)
  const [installing, setInstalling] = useState(false)

  // Show on every website open/reload, unless permanently turned off.
  useEffect(() => {
    const disabled = localStorage.getItem(DISABLED_KEY) === '1'
    if (!disabled) setOpen(true)
  }, [])

  // Escape closes the tour for this session (it will show again next open).
  useEffect(() => {
    if (!open) return
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', esc)
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', esc)
      document.body.style.overflow = ''
    }
  }, [open])

  if (!open) return null

  const steps = isViewer ? VIEWER_STEPS : STEPS
  const isFirst = step === 0
  const isLast = step === steps.length - 1
  const s = steps[step]

  // Closing (× / Esc / Finish / backdrop) respects the checkbox: if it is
  // ticked, the tour is permanently disabled and will not show again.
  const close = () => {
    if (dontShow) localStorage.setItem(DISABLED_KEY, '1')
    setOpen(false)
  }

  // Accepting the Setup app: start the download, show the installing screen.
  const startInstall = () => setInstalling(true)

  // ---- Installing screen: shown after the user accepts the Setup app ----
  if (installing) {
    return (
      <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && close()}>
        <div className="modal tour">
          <div className="modal-head">
            <h2 style={{ margin: 0 }}>
              <span className="ico-chip"><Icon name="download" /></span>
              Installing the Setup app
            </h2>
            <button type="button" className="icon-btn" onClick={close} aria-label="Close">
              <Icon name="x" size={20} />
            </button>
          </div>

          <div className="modal-body">
            <div className="spinner" />
            <p style={{ marginTop: 0, textAlign: 'center' }}>
              Your download of <strong>{SETUP_NAME}</strong> has started.
            </p>
            <p className="muted small" style={{ textAlign: 'center' }}>
              On the computer at your camera site, run it as administrator and
              sign in. It installs everything and adds your recorder and cameras
              automatically — nothing more to do here.
            </p>
            <p className="hint center" style={{ marginBottom: 0 }}>
              Download didn't start?{' '}
              <a href={SETUP_FILE} download={SETUP_NAME}>Click here</a>.
            </p>
          </div>

          <div className="modal-foot tour-foot">
            <label className="tour-dontshow small">
              <input type="checkbox" checked={dontShow}
                onChange={(e) => setDontShow(e.target.checked)} />
              Don't show this again
            </label>
            <div className="tour-nav">
              <button className="btn btn-primary" onClick={close}>Exit</button>
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && close()}>
      <div className="modal tour">
        <div className="modal-head">
          <h2 style={{ margin: 0 }}>
            <span className="ico-chip"><Icon name={s.icon} /></span>
            {s.title}
          </h2>
          <button type="button" className="icon-btn" onClick={close} aria-label="Close">
              <Icon name="x" size={20} />
            </button>
        </div>

        <div className="modal-body">
          {s.body}

          {/* Progress dots */}
          <div className="tour-dots" aria-hidden="true">
            {steps.map((_, i) => (
              <span key={i} className={`tour-dot${i === step ? ' on' : ''}${i < step ? ' done' : ''}`} />
            ))}
          </div>
          <div className="tour-count muted small">Step {step + 1} of {steps.length}</div>
        </div>

        <div className="modal-foot tour-foot">
          <label className="tour-dontshow small">
            <input
              type="checkbox"
              checked={dontShow}
              onChange={(e) => setDontShow(e.target.checked)}
            />
            Don't show this again
          </label>
          <div className="tour-nav">
            {!isFirst && (
              <button className="btn btn-ghost" onClick={() => setStep((n) => n - 1)}>Back</button>
            )}
            {s.branch ? (
              <a className="btn btn-primary" href={SETUP_FILE} download={SETUP_NAME}
                 onClick={startInstall}>
                <Icon name="download" size={17} />Download &amp; install
              </a>
            ) : isLast ? (
              <button className="btn btn-primary" onClick={close}>Finish</button>
            ) : (
              <button className="btn btn-primary" onClick={() => setStep((n) => n + 1)}>Next →</button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
