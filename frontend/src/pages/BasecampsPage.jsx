import { Link } from 'react-router-dom'
import { useAuth } from '../context/authContext'

export default function BasecampsPage() {
  const { user } = useAuth()
  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <header className="flex items-center justify-between">
        <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-khaki">
          My Basecamps
        </h1>
        <Link to="/profile" className="font-display text-lg uppercase tracking-wide text-cream underline">
          Profile
        </Link>
      </header>
      <p className="mt-4 text-lg">
        Welcome, <strong>{user.display_name || user.username}</strong> — vehicle clearance:{' '}
        <strong>{user.default_vehicle_clearance}</strong>
      </p>
      <p className="mt-2 text-khaki">Your saved campsites will appear here (Phase 3).</p>
    </main>
  )
}
