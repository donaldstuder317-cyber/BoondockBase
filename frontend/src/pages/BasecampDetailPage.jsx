import axios from 'axios'
import { ArrowLeft, Mountain, Pencil } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import api from '../api/client'
import LandDisclaimer from '../components/LandDisclaimer'
import LandStatusBadge from '../components/LandStatusBadge'
import SevenDayForecastCard from '../components/SevenDayForecastCard'
import SignalBars from '../components/SignalBars'
import WeatherAdvisoryBanner from '../components/WeatherAdvisoryBanner'
import Button from '../components/ui/Button'
import Toast from '../components/ui/Toast'
import useConditions from '../hooks/useConditions'
import useRouterToast from '../hooks/useRouterToast'
import { CLEARANCE } from '../utils/clearance'

export default function BasecampDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { toast, setToast, clearToast } = useRouterToast()
  const [loaded, setLoaded] = useState({ id: null, basecamp: null, failed: false })
  const [reverifying, setReverifying] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    api
      .get(`/basecamps/${id}/`, { signal: controller.signal })
      .then(({ data }) => setLoaded({ id, basecamp: data, failed: false }))
      .catch((error) => {
        if (axios.isCancel(error)) return
        const status = error.response?.status
        if (status === 404 || status === 403) {
          // Someone else's basecamp (or one that no longer exists): back to the dashboard.
          navigate('/basecamps', { replace: true, state: { toast: 'Basecamp not found' } })
        } else {
          setLoaded({ id, basecamp: null, failed: true })
        }
      })
    return () => controller.abort()
  }, [id, navigate])

  const current = loaded.id === id ? loaded : null
  const basecamp = current?.basecamp ?? null
  const weather = useConditions(basecamp?.latitude, basecamp?.longitude)

  // Re-run the elevation and land-status lookups (useful when it was saved as "unavailable").
  const handleReverify = async () => {
    setReverifying(true)
    try {
      const { data } = await api.post(`/basecamps/${id}/reverify/`)
      setLoaded((prev) => ({ ...prev, basecamp: data }))
      setToast(data.land_status === 'unavailable' ? 'Still unavailable — try again later' : 'Land status updated')
    } catch {
      setToast("Couldn't re-check — try again")
    } finally {
      setReverifying(false)
    }
  }

  if (!current) {
    return <main className="topo-bg min-h-screen p-10 text-center text-khaki">Loading…</main>
  }
  if (current.failed) {
    return (
      <main className="topo-bg min-h-screen space-y-4 px-6 py-10 text-center">
        <p className="text-lg text-danger">Couldn't load this basecamp — try again</p>
        <Button type="button" onClick={() => window.location.reload()}>
          Reload
        </Button>
      </main>
    )
  }

  const clearance = CLEARANCE[basecamp.vehicle_clearance]

  return (
    <main className="topo-bg min-h-screen px-5 pt-8 pb-6">
      <div className="mx-auto w-full max-w-md space-y-4">
        <header className="flex items-center gap-3">
          <Link to="/basecamps" aria-label="Back to My Basecamps" className="text-khaki hover:text-cream">
            <ArrowLeft aria-hidden="true" size={28} />
          </Link>
          <h1 className="min-w-0 flex-1 break-words font-display text-3xl font-semibold uppercase leading-tight tracking-wide text-cream">
            {basecamp.name}
          </h1>
          <Link
            to={`/basecamps/${id}/edit`}
            aria-label="Edit basecamp"
            className="text-khaki hover:text-cream"
          >
            <Pencil aria-hidden="true" size={24} />
          </Link>
        </header>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 font-display text-xl uppercase tracking-wide text-khaki">
          <LandStatusBadge status={basecamp.land_status} />
          <span className="flex items-center gap-1.5">
            <Mountain size={18} aria-hidden="true" />
            {basecamp.elevation_ft != null ? `${basecamp.elevation_ft.toLocaleString()} ft` : '— ft'}
          </span>
          <span className="flex items-center gap-1.5">
            {clearance && <clearance.Icon size={18} aria-hidden="true" />}
            {clearance?.label ?? basecamp.vehicle_clearance}
          </span>
          <SignalBars level={basecamp.cell_signal} />
        </div>

        {basecamp.land_status === 'unavailable' && (
          <Button
            type="button"
            variant="secondary"
            onClick={handleReverify}
            disabled={reverifying}
            className="py-2! text-lg!"
          >
            {reverifying ? 'Checking…' : 'Re-check land status'}
          </Button>
        )}

        {weather.loading && (
          <p role="status" className="rounded-3xl border border-field-line bg-field/70 p-4 text-khaki">
            Loading forecast…
          </p>
        )}

        {weather.error && (
          <section className="space-y-3 rounded-3xl border border-field-line bg-field/70 p-4 text-center">
            <p>Weather temporarily unavailable — refresh to retry</p>
            <Button type="button" variant="secondary" onClick={weather.retry} className="py-2! text-lg!">
              Refresh
            </Button>
          </section>
        )}

        {weather.data && (
          <>
            <WeatherAdvisoryBanner advisory={weather.data.advisory} />
            <SevenDayForecastCard days={weather.data.daily} />
          </>
        )}

        <section aria-labelledby="notes-heading" className="rounded-3xl border border-field-line bg-field/70 p-4">
          <h2 id="notes-heading" className="font-display text-2xl font-semibold uppercase tracking-wide text-khaki">
            Site Notes
          </h2>
          <p className="mt-2 whitespace-pre-wrap text-lg">
            {basecamp.notes || <span className="text-khaki">No notes yet.</span>}
          </p>
        </section>

        <LandDisclaimer />

        <Link
          to={`/basecamps/${id}/loadout`}
          className="mt-2 block w-full rounded-full bg-olive py-4 text-center font-display text-2xl font-bold uppercase tracking-wide text-cream hover:bg-olive-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream"
        >
          Open Gear Loadout ({basecamp.gear_packed_count}/{basecamp.gear_total_count})
        </Link>

      </div>

      <Toast message={toast} onDone={clearToast} />
    </main>
  )
}
