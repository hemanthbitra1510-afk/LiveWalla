import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import { useAuth } from '../api/auth'
import { errorText } from '../api/client'
import AuthShell from '../components/AuthShell'
import Icon from '../components/Icon'

/* Where the link in the "verify your email" message lands. */
export default function VerifyEmail() {
  const { ready, verifyEmail } = useAuth()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const token = params.get('token') || params.get('Token') || ''
  const [err, setErr] = useState('')
  const sent = useRef(false)   // the link works once, so only ever ask once

  // Waits for `ready`, so a check of an older session cannot undo this sign-in.
  useEffect(() => {
    if (!ready || sent.current) return
    sent.current = true
    if (!token) { setErr('This verification link is missing its token.'); return }
    verifyEmail(token)
      .then((user) => {
        // Picked up by the dashboard, which welcomes them and offers the app.
        sessionStorage.setItem('noris_new_account', user.company || '')
        nav('/', { replace: true })
      })
      .catch((ex) => setErr(errorText(ex, 'Unable to verify your email')))
  }, [ready, token])

  return (
    <AuthShell>
      <div className="auth-card">
        <span className="ico-chip lg"><Icon name="mail" size={22} /></span>
        <h2>Verify your email</h2>
        {err ? (
          <div className="stack">
            <div className="err">{err}</div>
            <p className="small muted" style={{ margin: 0 }}>
              Already verified? Just sign in. Otherwise create your account again
              and we'll send you a new link.
            </p>
            <Link className="btn btn-primary btn-lg btn-block" to="/login">Go to sign in</Link>
          </div>
        ) : (
          <div className="loading" style={{ padding: '10px 0' }}>
            <div className="spinner" />Setting up your account…
          </div>
        )}
      </div>
    </AuthShell>
  )
}
