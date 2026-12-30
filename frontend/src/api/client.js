import axios from 'axios'

const BASE = import.meta.env.VITE_API_BASE || '/backend'

export const api = axios.create({
  baseURL: BASE,
  headers: { 'Content-Type': 'application/json' },
})

export const tokens = {
  get access() { return localStorage.getItem('noris_access') || '' },
  get refresh() { return localStorage.getItem('noris_refresh') || '' },
  set(access, refresh) {
    if (access) localStorage.setItem('noris_access', access)
    if (refresh) localStorage.setItem('noris_refresh', refresh)
  },
  clear() {
    localStorage.removeItem('noris_access')
    localStorage.removeItem('noris_refresh')
    localStorage.removeItem('noris_user')
  },
}

api.interceptors.request.use((cfg) => {
  const t = tokens.access
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  // The web host refuses PUT and DELETE (403) before they reach the backend:
  // send them as POST, naming the real one for backend/index.php.
  const method = (cfg.method || 'get').toUpperCase()
  if (['PUT', 'PATCH', 'DELETE'].includes(method)) {
    cfg.headers['X-HTTP-Method-Override'] = method
    cfg.method = 'post'
  }
  return cfg
})

// On a 401, silently exchange the refresh token once and replay the request.
let refreshing = null
api.interceptors.response.use(
  (r) => r,
  async (error) => {
    const original = error.config
    const status = error.response?.status

    if (status === 401 && !original._retried && tokens.refresh) {
      original._retried = true
      try {
        refreshing = refreshing || axios.post(`${BASE}/refresh`, { refresh_token: tokens.refresh })
        const { data } = await refreshing
        refreshing = null
        tokens.set(data.data.access_token, data.data.refresh_token)
        original.headers.Authorization = `Bearer ${data.data.access_token}`
        return api(original)
      } catch {
        refreshing = null
        tokens.clear()
        if (!location.pathname.startsWith('/login')) location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)

/** Pulls a readable message out of any API error. */
export function errorText(err, fallback = 'Something went wrong') {
  const d = err?.response?.data
  if (!d) return err?.message || fallback
  if (d.errors) {
    const first = Object.entries(d.errors)[0]
    if (first) return `${first[0]} ${first[1][0]}`
  }
  return d.message || fallback
}
