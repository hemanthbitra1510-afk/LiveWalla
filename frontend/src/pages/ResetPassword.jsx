import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import { useAuth } from '../api/auth'
import { errorText } from '../api/client'

export default function ResetPassword() {
  const { verifyResetToken, resetPassword } = useAuth()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const token = params.get('token') || ''

  const [state, setState] = useState('checking')   // checking | ready | invalid | done
  const [account, setAccount] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [f, setF] = useState({ password: '', confirm: '' })

  const set = (k, v) => setF((s) => ({ ...s, [k]: v }))

  // Check the link up front so a stale one says so before anything is typed.
  useEffect(() => {
    if (!token) { setErr('This reset link is missing its token.'); setState('invalid'); return }
    let alive = true
    verifyResetToken(token)
      .then((data) => { if (alive) { setAccount(data); setState('ready') } })
      .catch((ex) => {
        if (!alive) return
        setErr(errorText(ex, 'This reset link has expired or has already been used'))
        setState('invalid')
      })
    return () => { alive = false }
  }, [token])

  const submit = async (e) => {
    e.preventDefault()
    if (f.password !== f.confirm) { setErr('The two passwords do not match'); return }
    setErr(''); setBusy(true)
    try {
      await resetPassword(token, f.password, f.confirm)
      setState('done')
      // Give them a moment to read the confirmation, then on to sign in.
      setTimeout(() => nav('/login', { replace: true }), 2500)
    } catch (ex) {
      setErr(errorText(ex, 'Unable to reset your password'))
    } finally { setBusy(false) }
  }

  return (
    <div className="auth-wrap">
      <div className="auth-card">
        <div className="auth-logo">
          <img src="/logo.png" alt="Live Walla" className="auth-logo-img" />
          <div className="name">Live Walla</div>
          <div className="platform">Secure Video Surveillance Platform</div>
          <div className="tag">
            {state === 'done' ? 'Password changed' : 'Choose a new password'}
          </div>
        </div>

        {state === 'checking' && (
          <div className="loading" style={{ padding: '10px 0' }}>
            <div className="spinner" />Checking your link…
          </div>
        )}

        {state === 'invalid' && (
          <div className="stack">
            <div className="err center">{err}</div>
            <p className="small muted center" style={{ margin: 0 }}>
              Reset links are single-use and expire after a short while.
              Request a fresh one and try again.
            </p>
            <Link className="btn btn-primary" to="/login" style={{ width: '100%' }}>
              Back to sign in
            </Link>
          </div>
        )}

        {state === 'done' && (
          <div className="stack">
            <div className="note center">
              Your password has been changed. You've been signed out on all devices.
            </div>
            <Link className="btn btn-primary" to="/login" style={{ width: '100%' }}>
              Sign in
            </Link>
          </div>
        )}

        {state === 'ready' && (
          <form className="stack" onSubmit={submit}>
            {account?.email && (
              <p className="small muted center" style={{ margin: 0 }}>
                Setting a new password for <strong>{account.email}</strong>
              </p>
            )}

            <div className="field">
              <label className="form-label">New password</label>
              <input className="form-control" type="password" value={f.password} required autoFocus
                minLength={8} onChange={(e) => set('password', e.target.value)}
                placeholder="At least 8 characters" />
            </div>

            <div className="field">
              <label className="form-label">Confirm new password</label>
              <input className="form-control" type="password" value={f.confirm} required
                minLength={8} onChange={(e) => set('confirm', e.target.value)}
                placeholder="Type it once more" />
            </div>

            {err && <div className="err">{err}</div>}

            <button className="btn btn-primary" disabled={busy} style={{ width: '100%' }}>
              {busy ? 'Please wait…' : 'Change password'}
            </button>

            <div className="center small muted">
              <Link to="/login">Back to sign in</Link>
            </div>
          </form>
        )}
      </div>

      <footer className="auth-footer">
        <span className="af-left">Designed &amp; Developed by <strong>Hemanth</strong></span>
        <span className="af-mid">Live Walla 1.0</span>
        <span className="af-right">© 2026 Noris Solutions Pvt. Ltd. All Rights Reserved.</span>
      </footer>
    </div>
  )
}
