import { createContext, useContext, useEffect, useState } from 'react'
import { api, tokens } from './client'

const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem('noris_user') || 'null') } catch { return null }
  })
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!tokens.access) { setUser(null); setReady(true); return }
    api.get('/me')
      .then(({ data }) => {
        setUser(data.data)
        localStorage.setItem('noris_user', JSON.stringify(data.data))
      })
      .catch(() => { tokens.clear(); setUser(null) })
      .finally(() => setReady(true))
  }, [])

  const login = async (email, password) => {
    const { data } = await api.post('/login', { email, password })
    tokens.set(data.data.access_token, data.data.refresh_token)
    localStorage.setItem('noris_user', JSON.stringify(data.data.user))
    setUser(data.data.user)
    return data.data.user
  }

  /** Starts a sign-up. The account is created once the emailed link is opened. */
  const register = async (payload) => {
    const { data } = await api.post('/register', payload)
    return data
  }

  /** Redeems the emailed link: creates the account and signs in. */
  const verifyEmail = async (token) => {
    const { data } = await api.post('/verify-email', { token })
    tokens.set(data.data.access_token, data.data.refresh_token)
    localStorage.setItem('noris_user', JSON.stringify(data.data.user))
    setUser(data.data.user)
    return data.data.user
  }

  /** Asks the API to email a reset link. Resolves with the API's message. */
  const forgotPassword = async (email) => {
    const { data } = await api.post('/forgot-password', { email })
    return data
  }

  /** Checks a reset link before showing the form. Throws if it is stale. */
  const verifyResetToken = async (token) => {
    const { data } = await api.post('/reset-password/verify', { token })
    return data.data
  }

  const resetPassword = async (token, password, passwordConfirmation) => {
    const { data } = await api.post('/reset-password', {
      token,
      password,
      password_confirmation: passwordConfirmation,
    })
    return data
  }

  const logout = async () => {
    try { await api.post('/logout', { refresh_token: tokens.refresh }) } catch { /* ignore */ }
    tokens.clear()
    setUser(null)
  }

  const isOwner  = user?.role === 'owner'
  const isViewer = user?.role === 'viewer'
  // Owners and managers may add and edit; deleting stays owner-only.
  const canManage = isOwner || user?.role === 'manager'

  return (
    <AuthCtx.Provider value={{ user, ready, isOwner, isViewer, canManage, login, register, verifyEmail, logout,
                             forgotPassword, verifyResetToken, resetPassword }}>
      {children}
    </AuthCtx.Provider>
  )
}
