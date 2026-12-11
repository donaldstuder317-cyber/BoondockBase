import { useAuth } from '../context/authContext'

export default function BasecampsPage() {
  const { user } = useAuth()
  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-khaki">
        My Basecamps
      </h1>
      <p className="mt-4 text-lg">
        Welcome, <strong>{user.username}</strong> — vehicle clearance:{' '}
        <strong>{user.default_vehicle_clearance}</strong>
      </p>
      <p className="mt-2 text-khaki">Your saved campsites will appear here (Phase 3).</p>
    </main>
  )
}
