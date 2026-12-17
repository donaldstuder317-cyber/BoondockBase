import axios from 'axios'
import { Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../api/client'
import BasecampCard from '../components/BasecampCard'
import FilterChips from '../components/FilterChips'
import Button from '../components/ui/Button'
import Toast from '../components/ui/Toast'
import useRouterToast from '../hooks/useRouterToast'

// Each chip maps to the query parameters the API validates (single select, like the mockup).
const FILTERS = [
  { key: 'all', label: 'All', params: {} },
  { key: '4x4', label: '4x4', params: { vehicle_clearance: '4x4' } },
  { key: 'public', label: 'BLM / USFS', params: { land_status: 'public' } },
  { key: 'signal', label: 'Cell Signal', params: { min_signal: 1 } },
]

function SkeletonCard() {
  return <div aria-hidden="true" className="h-36 animate-pulse rounded-3xl border border-field-line bg-field/60" />
}

export default function BasecampsPage() {
  const { toast, clearToast } = useRouterToast()
  const [filterKey, setFilterKey] = useState('all')
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState({ requestKey: '', basecamps: [], failed: false })

  const requestKey = `${filterKey}:${attempt}`
  const loading = result.requestKey !== requestKey // derived: the stored answer is for another request

  useEffect(() => {
    const filter = FILTERS.find((item) => item.key === filterKey)
    const controller = new AbortController()
    api
      .get('/basecamps/', { params: filter.params, signal: controller.signal })
      .then(({ data }) => setResult({ requestKey, basecamps: data, failed: false }))
      .catch((error) => {
        if (!axios.isCancel(error)) setResult({ requestKey, basecamps: [], failed: true })
      })
    return () => controller.abort()
  }, [filterKey, requestKey])

  const filterActive = filterKey !== 'all'

  return (
    <main className="topo-bg min-h-screen px-5 pt-8 pb-6">
      <div className="mx-auto w-full max-w-md space-y-5">
        <header className="flex items-center justify-between gap-4">
          <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-cream">
            My Basecamps
          </h1>
          <Link
            to="/basecamps/new"
            aria-label="Add basecamp"
            className="grid h-12 w-12 place-items-center rounded-xl bg-olive text-cream hover:bg-olive-dark"
          >
            <Plus aria-hidden="true" size={28} />
          </Link>
        </header>

        <FilterChips filters={FILTERS} value={filterKey} onChange={setFilterKey} />

        {loading && (
          <div aria-busy="true" aria-label="Loading basecamps" className="space-y-4">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
        )}

        {!loading && result.failed && (
          <section role="alert" className="space-y-4 rounded-3xl border border-danger p-6 text-center">
            <p className="text-lg text-danger">Couldn't load basecamps — retry</p>
            <Button type="button" onClick={() => setAttempt((n) => n + 1)}>
              Retry
            </Button>
          </section>
        )}

        {!loading && !result.failed && result.basecamps.length === 0 && !filterActive && (
          <section className="space-y-4 rounded-3xl border border-field-line bg-field/70 p-6 text-center">
            <h2 className="font-display text-3xl font-semibold uppercase tracking-wide text-cream">
              No basecamps saved yet
            </h2>
            <p className="text-khaki">Log your first off-grid spot to see its land status and forecast.</p>
            <Link
              to="/basecamps/new"
              className="block w-full rounded-full bg-olive py-4 text-center font-display text-2xl font-bold uppercase tracking-wide text-cream hover:bg-olive-dark"
            >
              + Add Basecamp
            </Link>
            <Link
              to="/scout"
              className="block w-full rounded-full border border-field-line py-4 text-center font-display text-2xl font-bold uppercase tracking-wide text-cream hover:bg-ink"
            >
              Scout public land
            </Link>

          </section>
        )}

        {!loading && !result.failed && result.basecamps.length === 0 && filterActive && (
          <section className="space-y-4 rounded-3xl border border-field-line bg-field/70 p-6 text-center">
            <p className="text-lg">No basecamps match this filter</p>
            <Button type="button" variant="secondary" onClick={() => setFilterKey('all')}>
              Clear Filter
            </Button>
          </section>
        )}

        {!loading && !result.failed && result.basecamps.length > 0 && (
          <ul className="space-y-4">
            {result.basecamps.map((basecamp) => (
              <li key={basecamp.id}>
                <BasecampCard basecamp={basecamp} />
              </li>
            ))}
          </ul>
        )}
      </div>

      <Toast message={toast} onDone={clearToast} />
    </main>
  )
}
