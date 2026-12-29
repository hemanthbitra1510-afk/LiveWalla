import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './api/auth'
import { ToastProvider } from './components/Toast'
import Layout from './components/Layout'
import Login from './pages/Login'
import ResetPassword from './pages/ResetPassword'
import VerifyEmail from './pages/VerifyEmail'
import Dashboard from './pages/Dashboard'
import LiveView from './pages/LiveView'
import Playback from './pages/Playback'
import DvrManagement from './pages/DvrManagement'
import CameraManagement from './pages/CameraManagement'
import Users from './pages/Users'

function Private({ children, ownerOnly, hideForViewer }) {
  const { user, ready, isOwner, isViewer } = useAuth()
  if (!ready) return <div className="loading"><div className="spinner" />Loading…</div>
  if (!user) return <Navigate to="/login" replace />
  if (ownerOnly && !isOwner) return <Navigate to="/" replace />
  // Viewers may only reach the Dashboard overview and Live View.
  if (hideForViewer && isViewer) return <Navigate to="/live" replace />
  return <Layout>{children}</Layout>
}

function PublicOnly({ children }) {
  const { user, ready } = useAuth()
  if (!ready) return <div className="loading"><div className="spinner" />Loading…</div>
  return user ? <Navigate to="/" replace /> : children
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <Routes>
            <Route path="/landing" element={<Navigate to="/login" replace />} />
            <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
            {/* Reachable while signed in too — the link may be opened anywhere. */}
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/verify-email" element={<VerifyEmail />} />
            <Route path="/"        element={<Private><Dashboard /></Private>} />
            <Route path="/live"    element={<Private><LiveView /></Private>} />
            <Route path="/playback" element={<Private><Playback /></Private>} />
            <Route path="/dvrs"    element={<Private hideForViewer><DvrManagement /></Private>} />
            <Route path="/cameras" element={<Private hideForViewer><CameraManagement /></Private>} />
            <Route path="/users"   element={<Private ownerOnly><Users /></Private>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}
