import { ChevronRight, Mountain, TriangleAlert, Wind } from 'lucide-react'
import { Link } from 'react-router-dom'
import useConditions from '../hooks/useConditions'
import { CLEARANCE } from '../utils/clearance'
import LandStatusBadge from './LandStatusBadge'
import SignalBars from './SignalBars'

export default function BasecampCard({ basecamp }) {
  // Each card asks for its own weather, so one slow or failing lookup never blocks the others.
  const { data, error, rateLimited, loading } = useConditions(basecamp.latitude, basecamp.longitude)
  const clearance = CLEARANCE[basecamp.vehicle_clearance]

  return (
    <Link
      to={`/basecamps/${basecamp.id}`}
      className="block rounded-3xl border border-field-line bg-field/80 p-5 shadow-lg transition hover:border-olive focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <h2 className="break-words font-display text-3xl font-semibold leading-tight text-cream">
            {basecamp.name}
          </h2>
          <LandStatusBadge status={basecamp.land_status} />
        </div>
        <ChevronRight aria-hidden="true" className="mt-1 shrink-0 text-khaki" />
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-khaki">
        <span className="flex items-center gap-1.5">
          <Mountain size={18} aria-hidden="true" />
          {basecamp.elevation_ft != null ? `${basecamp.elevation_ft.toLocaleString()} ft` : '— ft'}
        </span>
        <span className="flex items-center gap-1.5">
          {clearance && <clearance.Icon size={18} aria-hidden="true" />}
          {clearance?.label ?? basecamp.vehicle_clearance}
        </span>
        <SignalBars level={basecamp.cell_signal} />
        <span className="flex items-center gap-1.5">
          <Wind size={18} aria-hidden="true" />
          {loading && (
            <span
              role="status"
              aria-label="Loading weather"
              className="inline-block h-4 w-20 animate-pulse rounded bg-field-line"
            />
          )}
          {error && (rateLimited ? 'Too many weather requests — retry shortly' : 'Weather unavailable')}
          {data && `${data.current.temp_f}°F · ${data.current.wind_mph} mph`}
        </span>
        {data?.advisory.active && (
          <span className="flex items-center gap-1 text-restricted">
            <TriangleAlert size={18} aria-hidden="true" />
            <span className="text-sm font-bold uppercase">Advisory</span>
          </span>
        )}
      </div>
    </Link>
  )
}
