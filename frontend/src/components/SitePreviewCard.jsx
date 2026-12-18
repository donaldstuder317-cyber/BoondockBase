import { Check, Flag, MapPin, Mountain, Truck, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import LandDisclaimer from './LandDisclaimer'
import LandStatusBadge from './LandStatusBadge'
import Button from './ui/Button'

const VEHICLE_TEXT = {
  yes: 'Vehicles allowed',
  no: 'No vehicles',
  unknown: 'Vehicle access unknown',
}

export function Shell({ title, subtitle, onClose, children }) {
  return (
    <section
      aria-label="Selected location"
      className="absolute inset-x-3 bottom-3 z-20 mx-auto max-w-md space-y-3 rounded-3xl border border-field-line bg-field p-4 shadow-2xl"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="break-words font-display text-3xl font-semibold leading-tight text-cream">
            {title}
          </h2>
          {subtitle && <p className="text-sm text-khaki">{subtitle}</p>}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close preview"
          className="shrink-0 cursor-pointer rounded-full p-1.5 text-khaki hover:text-cream focus-visible:outline-2 focus-visible:outline-cream"
        >
          <X aria-hidden="true" size={24} />
        </button>
      </div>
      {children}
    </section>
  )
}

function Fact({ icon: Icon, children }) {
  return (
    <span className="flex items-center gap-1.5">
      <Icon aria-hidden="true" size={18} />
      {children}
    </span>
  )
}

// A campsite pin: shows its details and a one-tap save.
function SiteCard({ site, saveState, savedId, message, onSave, onClose }) {
  return (
    <Shell title={site.name} subtitle="From OpenStreetMap" onClose={onClose}>
      <LandStatusBadge status={site.land_status} />
      {site.land_unit_name && <p className="text-sm text-khaki">{site.land_unit_name}</p>}
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-khaki">
        <Fact icon={Mountain}>
          {site.elevation_ft != null ? `${site.elevation_ft.toLocaleString()} ft` : 'Elevation unavailable'}
        </Fact>
        <Fact icon={MapPin}>{site.distance_mi} mi away</Fact>
        <Fact icon={Truck}>{VEHICLE_TEXT[site.vehicle_access] ?? VEHICLE_TEXT.unknown}</Fact>
      </div>

      {savedId ? (
        <div className="space-y-2">
          <Button type="button" disabled>
            <Check aria-hidden="true" className="mr-2 inline" size={22} strokeWidth={3} />
            Saved
          </Button>
          {typeof savedId === 'number' && (
            <Link to={`/basecamps/${savedId}`} className="block text-center text-khaki underline hover:text-cream">
              View basecamp →
            </Link>
          )}
        </div>
      ) : (
        <Button type="button" onClick={() => onSave(site)} disabled={saveState === 'saving'}>
          {saveState === 'saving' ? 'Saving…' : 'Save Basecamp'}
        </Button>
      )}
      <div aria-live="polite">
        {message && (
          <p role="alert" className="text-center text-danger">
            {message}
          </p>
        )}
      </div>
      <LandDisclaimer />
    </Shell>
  )
}

// A tapped point on empty map: land status and elevation, and a way to turn it into a basecamp.
function PointCard({ point, onAdd, onPin, onClose }) {
  const { info } = point
  return (
    <Shell title="Selected point" subtitle={`${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`} onClose={onClose}>
      <div aria-live="polite" className="space-y-2">
        {point.loading && <p className="text-khaki">Checking this spot…</p>}
        {point.message && (
          <p role="alert" className="text-danger">
            {point.message}
          </p>
        )}
        {info && (
          <>
            <LandStatusBadge status={info.land_status} />
            {info.land_unit_name && <p className="text-sm text-khaki">{info.land_unit_name}</p>}
            <div className="text-khaki">
              <Fact icon={Mountain}>
                {info.elevation_ft != null ? `${info.elevation_ft.toLocaleString()} ft` : 'Elevation unavailable'}
              </Fact>
            </div>
          </>
        )}
      </div>
      <Button type="button" onClick={onAdd} disabled={point.loading}>
        Add as Basecamp
      </Button>
      <Button type="button" variant="secondary" onClick={onPin}>
        <Flag aria-hidden="true" className="mr-2 inline" size={22} />
        Drop a Pin Here
      </Button>
      <LandDisclaimer />
    </Shell>
  )
}

export default function SitePreviewCard(props) {
  return props.point ? <PointCard {...props} /> : <SiteCard {...props} />
}
