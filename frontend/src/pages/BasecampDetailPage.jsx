import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import api from '../api/client'
import LandDisclaimer from '../components/LandDisclaimer'
import LandStatusBadge from '../components/LandStatusBadge'
import Toast from '../components/ui/Toast'

export default function BasecampDetailPage() {
  const { id } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [basecamp, setBasecamp] = useState(null)
  const [notFound, setNotFound] = useState(false)
  const [toast, setToast] = useState(() => location.state?.toast ?? '')

  // Show the "saved" toast once, then clear the router state so a refresh doesn't repeat it.
  useEffect(() => {
    if (location.state?.toast) navigate(location.pathname, { replace: true, state: null })
  }, [location.pathname, location.state, navigate])

  useEffect(() => {
    api
      .get(`/basecamps/${id}/`)
      .then(({ data }) => setBasecamp(data))
      .catch(() => setNotFound(true))
  }, [id])

  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <div className="mx-auto w-full max-w-md space-y-4">
        <Link to="/basecamps" className="text-khaki underline hover:text-cream">
          ← My Basecamps
        </Link>

        {notFound && <p className="text-lg">Basecamp not found.</p>}

        {basecamp && (
          <>
            <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-cream">
              {basecamp.name}
            </h1>
            <LandStatusBadge status={basecamp.land_status} />
            <p>
              {Number(basecamp.latitude).toFixed(4)}, {Number(basecamp.longitude).toFixed(4)} ·{' '}
              {basecamp.elevation_ft != null
                ? `${basecamp.elevation_ft.toLocaleString()} ft`
                : 'elevation unavailable'}
            </p>
            <p className="text-khaki">
              Clearance: {basecamp.vehicle_clearance} · Cell signal: {basecamp.cell_signal}/4
            </p>
            {basecamp.notes && <p className="whitespace-pre-wrap">{basecamp.notes}</p>}
            <LandDisclaimer />
            <p className="text-khaki">The full detail view with weather arrives in Phase 4.</p>
          </>
        )}
      </div>

      <Toast message={toast} onDone={() => setToast('')} />
    </main>
  )
}
