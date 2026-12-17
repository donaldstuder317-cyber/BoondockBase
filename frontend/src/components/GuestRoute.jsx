import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/authContext'

// The mirror of ProtectedRoute: pages only for logged-out visitors (login, register).
export default function GuestRoute() {
  const { user, loading } = useAuth()
  if (loading) {
    return <p className="p-10 text-center font-display text-xl text-khaki">Loading…</p>
  }
  return user ? <Navigate to="/basecamps" replace /> : <Outlet />
}