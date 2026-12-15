import { Link } from 'react-router-dom'
import { useAuth } from '../context/authContext'

export default function BasecampsPage() {
  const { user } = useAuth()
  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <header className="flex items-center justify-between gap-4">
        <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-khaki">
          My Basecamps
        </h1>
        <div className="flex items-center gap-4">
          <Link
            to="/profile"
            className="font-display text-lg uppercase tracking-wide text-cream underline"
          >
            Profile
          </Link>
          <Link
            to="/basecamps/new"
            aria-label="Add basecamp"
            className="grid h-12 w-12 place-items-center rounded-xl bg-olive text-3xl font-bold text-cream hover:bg-olive-dark"
          >
            +
          </Link>
        </div>
      </header>
      <p className="mt-4 text-lg">
        Welcome, <strong>{user.display_name || user.username}</strong>. You have{' '}
        <strong>{user.basecamp_count}</strong> saved{' '}
        {user.basecamp_count === 1 ? 'basecamp' : 'basecamps'}.
      </p>
      <p className="mt-2 text-khaki">The list, filters and weather arrive in Phase 4.</p>
    </main>
  )
}
