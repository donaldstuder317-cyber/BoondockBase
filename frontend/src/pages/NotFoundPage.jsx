import { Link } from 'react-router-dom'
import { useAuth } from '../context/authContext'

export default function NotFoundPage() {
  const { user } = useAuth()
  return (
    <main className="topo-bg flex min-h-screen flex-col items-center justify-center gap-6 px-6 text-center">
      <p aria-hidden="true" className="font-display text-8xl font-bold text-khaki">
        404
      </p>
      <h1 className="font-display text-4xl uppercase tracking-wide text-cream">Off the map</h1>
      <p className="max-w-sm text-lg text-khaki">
        That page doesn&rsquo;t exist. You may have followed an old link or mistyped the address.
      </p>
      <Link
        to={user ? '/basecamps' : '/login'}
        className="rounded-full bg-olive px-8 py-3 font-display text-2xl uppercase tracking-wide text-cream hover:bg-olive-dark focus:outline-none focus-visible:ring-2 focus-visible:ring-cream"
      >
        {user ? 'Back to my basecamps' : 'Go to sign in'}
      </Link>
    </main>
  )
}
