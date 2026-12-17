import 'leaflet/dist/leaflet.css'
import { Fragment, useEffect } from 'react'
import { CircleMarker, MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'

// The same colors as LandStatusBadge, so a pin and its card always agree.
const PIN_COLORS = {
  public_blm: '#8aa05a',
  public_usfs: '#8aa05a',
  restricted: '#d99a3b',
  unverified: '#d8645a',
  unavailable: '#9aa3ad',
}
const pinColor = (status) => PIN_COLORS[status] ?? PIN_COLORS.unavailable

const DEFAULT_VIEW = { center: [39.5, -98.35], zoom: 4, key: 0 } // the continental US

// The map only reads `center` / `zoom` when it first appears, so a new `view.key` flies to a new place.
function Recenter({ view }) {
  const map = useMap()
  useEffect(() => {
    if (view.key <= 0) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      map.setView(view.center, view.zoom, { animate: false }) // jump, don't glide
    } else {
      map.flyTo(view.center, view.zoom, { duration: 0.8 })
    }
  }, [map, view])
  return null
}

function ClickCatcher({ onMapClick }) {
  useMapEvents({
    click: (event) => onMapClick?.({ lat: event.latlng.lat, lng: event.latlng.lng }),
  })
  return null
}

/**
 * Reusable map. pins = [{ id, name, lat, lng, status }] where status is a land status
 * ("public_usfs", "restricted", "unverified", "unavailable"). `picked` is a tapped point.
 * The parent must give it a height (the default is to fill its container).
 */
export default function TopoMap({
  view = DEFAULT_VIEW,
  pins = [],
  selectedId = null,
  picked = null,
  onPinClick,
  onMapClick,
  className = 'h-full w-full',
}) {
  return (
    <MapContainer center={view.center} zoom={view.zoom} scrollWheelZoom className={className}>
      <TileLayer
        attribution='Map data: &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, <a href="http://viewfinderpanoramas.org">SRTM</a> | Map style: &copy; <a href="https://opentopomap.org">OpenTopoMap</a>'
        url="https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png"
        maxZoom={17}
      />
      <Recenter view={view} />
      <ClickCatcher onMapClick={onMapClick} />

      {pins.map((pin) => (
        <Fragment key={pin.id}>
          {pin.id === selectedId && (
            <CircleMarker
              center={[pin.lat, pin.lng]}
              radius={18}
              interactive={false}
              pathOptions={{ color: '#f1ede0', weight: 3, fill: false }}
            />
          )}
          <CircleMarker
            center={[pin.lat, pin.lng]}
            radius={11}
            eventHandlers={{ click: () => onPinClick?.(pin) }}
            pathOptions={{
              color: '#1b1f23',
              weight: 2,
              fillColor: pinColor(pin.status),
              fillOpacity: 0.95,
              bubblingMouseEvents: false, // a click on a pin must not also count as a click on the map
            }}
          />
        </Fragment>
      ))}

      {picked && (
        <CircleMarker
          center={[picked.lat, picked.lng]}
          radius={9}
          interactive={false}
          pathOptions={{
            color: '#f1ede0',
            weight: 3,
            dashArray: '4 3',
            fillColor: pinColor(picked.status),
            fillOpacity: 0.6,
          }}
        />
      )}
    </MapContainer>
  )
}
