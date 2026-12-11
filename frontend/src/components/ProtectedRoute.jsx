import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/authContext'

export default function ProtectedRoute() {
  const { user, loading } = useAuth()
  if (loading) {
    return <p className="p-10 text-center font-display text-xl text-khaki">Loading…</p>
  }
  return user ? <Outlet /> : <Navigate to="/login" replace />
}
