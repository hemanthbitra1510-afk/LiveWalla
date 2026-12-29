import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../api/auth'
import { errorText } from '../api/client'
import AuthShell from '../components/AuthShell'
import Icon from '../components/Icon'

const HEAD = {
  login: {
    title: 'Welcome back',
    sub: 'Sign in to your account to watch your cameras and manage your sites.',
  },
  register: {
    title: 'Create your account',
    sub: 'Register your company, then connect your first site with the Camera Setup app.',
  },
  forgot: {
    title: 'Reset your password',
    sub: "Enter the email address on your account and we'll send you a link to choose a new password.",
  },
}

export default function Login() {
  const { login, register, forgotPassword } = useAuth()
  const nav = useNavigate()
  const [mode, setMode] = useState('login')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [note, setNote] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [f, setF] = useState({ email: '', password: '', company: '', name: '', contact: '' })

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
        const res = await register({ company: f.company, name: f.name, email: f.email,
                                     contact: f.contact, password: f.password })
        setNote(`${res.message} Can't see it? Check your spam folder, or press the button again for a new link.`)
      } else {
        const res = await forgotPassword(f.email)
        setNote(res?.message || 'If that email is registered, a reset link is on its way.')
      }
    } catch (ex) {
      setErr(errorText(ex,
        mode === 'forgot' ? 'Unable to send the reset link'
        : mode === 'register' ? 'Unable to create the account'
        : 'Unable to sign in'))
    } finally { setBusy(false) }
  }

  const cta = busy
    ? 'Please wait…'
    : mode === 'login' ? 'Sign in'
    : mode === 'register' ? 'Create account'
    : 'Send reset link'

  return (
    <AuthShell showMonitor>
      <div className={`seg-tabs${mode === 'register' ? ' second' : ''}`} role="tablist">
        <button type="button" role="tab" aria-selected={mode !== 'register'}
          className={mode !== 'register' ? 'on' : ''} onClick={go('login')}>Sign in</button>
        <button type="button" role="tab" aria-selected={mode === 'register'}
          className={mode === 'register' ? 'on' : ''} onClick={go('register')}>Create account</button>
      </div>

      <form className="auth-card" onSubmit={submit}>
        {/* Keyed by panel, so switching tabs cross-fades the form. */}
        <div className="tab-fade" key={mode}>
          <h2>{HEAD[mode].title}</h2>
          <p className="auth-sub">{HEAD[mode].sub}</p>

          <div className="stack">
            {mode === 'register' && (
              <div className="field-pair">
                <div className="field">
                  <label className="form-label" htmlFor="company">Company name</label>
                  <div className="input-icon">
                    <Icon name="building-2" />
                    <input id="company" className="form-control" value={f.company} required
                      onChange={(e) => set('company', e.target.value)} placeholder="Acme Industries" />
                  </div>
                </div>
                <div className="field">
                  <label className="form-label" htmlFor="name">Your name</label>
                  <div className="input-icon">
                    <Icon name="user" />
                    <input id="name" className="form-control" value={f.name} required
                      onChange={(e) => set('name', e.target.value)} placeholder="Hari Krishna" />
                  </div>
                </div>
              </div>
            )}

            <div className="field">
              <label className="form-label" htmlFor="email">Email</label>
              <div className="input-icon">
                <Icon name="mail" />
                <input id="email" className="form-control" type="email" value={f.email} required autoFocus
                  onChange={(e) => set('email', e.target.value)} placeholder="you@company.com" />
              </div>
            </div>

            {mode === 'register' && (
              <div className="field">
                <label className="form-label" htmlFor="contact">Contact number</label>
                <div className="input-icon">
                  <Icon name="phone" />
                  <input id="contact" className="form-control" type="tel" autoComplete="tel" value={f.contact} required
                    maxLength={30} onChange={(e) => set('contact', e.target.value)} placeholder="98765 43210" />
                </div>
              </div>
            )}

            {mode !== 'forgot' && (
              <div className="field">
                <div className="label-row">
                  <label className="form-label" htmlFor="password">Password</label>
                  {mode === 'login' && (
                    <a href="#" className="small" onClick={go('forgot')}>Forgot password?</a>
                  )}
                </div>
                <div className="input-icon has-trail">
                  <Icon name="lock" />
                  <input id="password" className="form-control" type={showPw ? 'text' : 'password'}
                    value={f.password} required
                    onChange={(e) => set('password', e.target.value)}
                    placeholder={mode === 'register' ? 'At least 8 characters' : 'Enter your password'} />
                  <button type="button" className="icon-btn sm trail" onClick={() => setShowPw((s) => !s)}
                    aria-label={showPw ? 'Hide password' : 'Show password'}
                    title={showPw ? 'Hide password' : 'Show password'}>
                    <Icon name={showPw ? 'eye-off' : 'eye'} />
                  </button>
                </div>
              </div>
            )}

            {err && <div className="err">{err}</div>}
            {note && <div className="note">{note}</div>}

            <button className="btn btn-primary btn-lg btn-block" disabled={busy}>{cta}</button>

            {mode === 'forgot' && (
              <div className="center small muted">
                Remembered it? <a href="#" onClick={go('login')}>Back to sign in</a>
              </div>
            )}
          </div>
        </div>
      </form>
    </AuthShell>
  )
}
