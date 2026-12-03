import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../api/auth'
import { errorText } from '../api/client'

const TAGS = {
  login:    'Sign in to your account',
  register: 'Create your account',
  forgot:   'Reset your password',
}

export default function Login() {
  const { login, register, forgotPassword } = useAuth()
  const nav = useNavigate()
  const [mode, setMode] = useState('login')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [note, setNote] = useState('')
  const [f, setF] = useState({ email: '', password: '', company: '', name: '' })

  const set = (k, v) => setF((s) => ({ ...s, [k]: v }))

  /** Switches panel without carrying over a stale error or notice. */
  const go = (next) => (e) => {
    e.preventDefault()
    setMode(next); setErr(''); setNote('')
  }

  const submit = async (e) => {
    e.preventDefault()
    setErr(''); setNote(''); setBusy(true)
    try {
      if (mode === 'login') {
        await login(f.email, f.password)
        nav('/')
      } else if (mode === 'register') {
        await register({ company: f.company, name: f.name, email: f.email, password: f.password })
        // Picked up by the dashboard, which welcomes them and offers the app.
        sessionStorage.setItem('noris_new_account', f.company)
        nav('/')
      } else {
        const res = await forgotPassword(f.email)
        setNote(res?.message || 'If that email is registered, a reset link is on its way.')
        // Debug builds return the link directly so it can be followed
        // without a mail server configured.
        if (res?.reset_link) console.info('Reset link:', res.reset_link)
      }
    } catch (ex) {
      setErr(errorText(ex, mode === 'forgot' ? 'Unable to send the reset link' : 'Unable to sign in'))
    } finally { setBusy(false) }
  }

  const cta = busy
    ? 'Please wait…'
    : mode === 'login' ? 'Sign in'
    : mode === 'register' ? 'Create account'
    : 'Send reset link'

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit}>
        <div className="auth-logo">
          <img src="/logo.png" alt="Live Walla" className="auth-logo-img" />
          <div className="name">Live Walla</div>    
          {/* <sup>™</sup> */}
          <div className="platform">Secure Video Surveillance Platform</div>
          <div className="tag">{TAGS[mode]}</div>
        </div>

        <div className="stack">
          {mode === 'forgot' && (
            <p className="small muted center" style={{ margin: 0 }}>
              Enter the email address on your account and we'll send you a link to choose a new password.
            </p>
          )}

          {mode === 'register' && (
            <>
              <div className="field">
                <label className="form-label">Company name</label>
                <input className="form-control" value={f.company} required
                  onChange={(e) => set('company', e.target.value)} placeholder="Acme Industries" />
              </div>
              <div className="field">
                <label className="form-label">Your name</label>
                <input className="form-control" value={f.name} required
                  onChange={(e) => set('name', e.target.value)} placeholder="Hari Krishna" />
              </div>
            </>
          )}

          <div className="field">
            <label className="form-label">Email</label>
            <input className="form-control" type="email" value={f.email} required autoFocus
              onChange={(e) => set('email', e.target.value)} placeholder="you@company.com" />
          </div>

          {mode !== 'forgot' && (
            <div className="field">
              <div className="label-row">
                <label className="form-label">Password</label>
                {mode === 'login' && (
                  <a href="#" className="small" onClick={go('forgot')}>Forgot password?</a>
                )}
              </div>
              <input className="form-control" type="password" value={f.password} required
                onChange={(e) => set('password', e.target.value)}
                placeholder={mode === 'register' ? 'At least 8 characters' : '••••••••'} />
            </div>
          )}

          {err && <div className="err">{err}</div>}
          {note && <div className="note">{note}</div>}

          <button className="btn btn-primary" disabled={busy} style={{ width: '100%' }}>
            {cta}
          </button>

          <div className="center small muted">
            {mode === 'login' && (
              <>New here? <a href="#" onClick={go('register')}>Create an account</a></>
            )}
            {mode === 'register' && (
              <>Already registered? <a href="#" onClick={go('login')}>Sign in</a></>
            )}
            {mode === 'forgot' && (
              <>Remembered it? <a href="#" onClick={go('login')}>Back to sign in</a></>
            )}
          </div>
        </div>
      </form>

      <footer className="auth-footer">
        <span className="af-left">Designed &amp; Developed by <strong>Hemanth</strong></span>
        <span className="af-mid">Live Walla 1.0</span>
        <span className="af-right">© 2026 Noris Solutions Pvt. Ltd. All Rights Reserved.</span>
      </footer>
    </div>
  )
}
