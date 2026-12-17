import axios from 'axios'
import { ChevronRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../api/client'
import Button from '../components/ui/Button'

export default function GearPage() {
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState({ attempt: -1, basecamps: [], failed: false })
  const loading = result.attempt !== attempt // derived: the stored answer is for another request

  useEffect(() => {
    const controller = new AbortController()
    api
      .get('/basecamps/', { signal: controller.signal })
      .then(({ data }) => setResult({ attempt, basecamps: data, failed: false }))
      .catch((error) => {
        if (!axios.isCancel(error)) setResult({ attempt, basecamps: [], failed: true })
      })
    return () => controller.abort()
  }, [attempt])

  return (
    <main className="topo-bg min-h-screen px-5 pt-8 pb-6">
      <div className="mx-auto w-full max-w-md space-y-5">
        <header>
          <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-cream">Gear</h1>
          <p className="text-khaki">Choose a basecamp to open its loadout.</p>
        </header>

        {loading && (
          <div aria-busy="true" aria-label="Loading basecamps" className="space-y-3">
            {[0, 1, 2].map((n) => (
              <div key={n} aria-hidden="true" className="h-24 animate-pulse rounded-3xl border border-field-line bg-field/60" />
            ))}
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

        {!loading && !result.failed && result.basecamps.length === 0 && (
          <section className="space-y-4 rounded-3xl border border-field-line bg-field/70 p-6 text-center">
            <p className="text-lg">No basecamps yet — add one to start a gear loadout.</p>
            <Link
              to="/basecamps/new"
              className="block w-full rounded-full bg-olive py-4 text-center font-display text-2xl font-bold uppercase tracking-wide text-cream hover:bg-olive-dark"
            >
              + Add Basecamp
            </Link>
          </section>
        )}

        {!loading && !result.failed && result.basecamps.length > 0 && (
          <ul className="space-y-3">
            {result.basecamps.map((basecamp) => {
              const total = basecamp.gear_total_count
              const packed = basecamp.gear_packed_count
              const percent = total === 0 ? 0 : Math.round((packed / total) * 100)
              return (
                <li key={basecamp.id}>
                  <Link
                    to={`/basecamps/${basecamp.id}/loadout`}
                    className="block rounded-3xl border border-field-line bg-field/80 p-5 transition hover:border-olive focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <h2 className="min-w-0 break-words font-display text-2xl font-semibold text-cream">
                        {basecamp.name}
                      </h2>
                      <ChevronRight aria-hidden="true" className="shrink-0 text-khaki" />
                    </div>
                    <p className="mt-1 text-khaki">
                      {total === 0 ? 'No gear yet' : `${packed} / ${total} packed`}
                    </p>
                    <div aria-hidden="true" className="mt-2 h-2 overflow-hidden rounded-full bg-ink">
                      <div style={{ width: `${percent}%` }} className="h-full rounded-full bg-olive" />
                    </div>
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </main>
  )
}
