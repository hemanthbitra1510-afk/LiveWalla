import MonitoringDemo from '../pages/MonitoringDemo'
import Icon from './Icon'
import { ThemeToggle } from './Theme'
import { Brand, Credit } from './Brand'

/*
 * Frame for the signed-out screens (sign in, register, reset password).
 * It fills the window exactly, with no page scrolling: a glass panel with
 * the product overview on the left, the form on the right.
 */
export default function AuthShell({ children, showMonitor = false }) {
  return (
    <div className={showMonitor ? "auth-shell monitor-login" : "auth-shell"}>
      {showMonitor ? <MonitoringDemo /> : <aside className="auth-side">
        <Brand sub="Secure Video Surveillance" />
        <Overview />
        <Credit />
      </aside>}

      <main className="auth-stage">
        <div className="auth-top">
          <Brand sub="Secure Video Surveillance" />
          <span className="pill-badge"><Icon name="shield-check" size={16} />Secure access</span>
          <ThemeToggle />
        </div>
        
        <div className="auth-panel">{children}</div>
        <Credit className="auth-credit" />
      </main>
    </div>
  )
}

const SCENES = ['Main Gate', 'Reception', 'Yard', 'Store Room']

function Overview() {
  return (
    <section className="hero">
      <span className="eyebrow"><Icon name="cctv" size={15} />Secure Video Surveillance Platform</span>
      <h1>All your cameras, one screen.</h1>
      <p className="hero-lead">
        Connect your DVRs and NVRs with the Camera Setup app, then watch live or play
        back recorded footage from any browser — with the right access for everyone on your team.
      </p>

      <div className="hero-preview" aria-hidden="true">
        <div className="mini-wall">
          {SCENES.map((s) => (
            <div key={s} className="mini-cam"><em><i />LIVE</em><span>{s}</span></div>
          ))}
        </div>
      </div>

      <ul className="checklist">
        <li><Icon name="circle-check" />Live view of every site, grouped by location</li>
        <li><Icon name="circle-check" />Playback straight from the recorder — nothing stored</li>
        <li><Icon name="circle-check" />Owner, manager and viewer access levels</li>
      </ul>
    </section>
  )
}
