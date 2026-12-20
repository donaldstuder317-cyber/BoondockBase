import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Fragment, useEffect } from 'react'
import { CircleMarker, MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { pinHex } from '../utils/pinColors'

// The same colors as LandStatusBadge, so a pin and its card always agree.
const PIN_COLORS = {
  public_blm: '#8aa05a',
  public_usfs: '#8aa05a',
  restricted: '#d99a3b',
  unverified: '#d8645a',
  unavailable: '#9aa3ad',
}
const pinColor = (status) => PIN_COLORS[status] ?? PIN_COLORS.unavailable

// A user's pin: a flag on a pole, in the pin's color. Built from inline SVG (no image files to load),
// and cached so every marker of the same color shares one icon.
const flagIcons = new Map()
function flagIcon(color, selected) {
  const key = `${color}:${selected}`
  if (!flagIcons.has(key)) {
    const glow = selected ? 'filter:drop-shadow(0 0 4px #f1ede0);' : ''
    flagIcons.set(
      key,
      L.divIcon({
        className: 'boondock-flag', // replaces Leaflet's default white square
        iconSize: [30, 38],
        iconAnchor: [6, 36], // the foot of the pole is the exact spot
        html:
          `<svg viewBox="0 0 30 38" width="30" height="38" aria-hidden="true" focusable="false" style="overflow:visible;${glow}">` +
          '<line x1="6" y1="3" x2="6" y2="36" stroke="#1b1f23" stroke-width="4" stroke-linecap="round"/>' +
          '<line x1="6" y1="3" x2="6" y2="36" stroke="#f1ede0" stroke-width="1.5" stroke-linecap="round"/>' +
          `<path d="M6 4 L27 11 L6 19 Z" fill="${pinHex(color)}" stroke="#1b1f23" stroke-width="2" stroke-linejoin="round"/>` +
          '</svg>',
      }),
    )
  }
  return flagIcons.get(key)
}

// A saved basecamp: a tent on a round olive badge. Deliberately unlike the flags (pole + pennant) and the
// land-status circles, and always drawn for every saved basecamp, so it stays until the basecamp is deleted.
const basecampIcons = new Map()
function basecampIcon(selected) {
  if (!basecampIcons.has(selected)) {
    const glow = selected ? 'filter:drop-shadow(0 0 4px #f1ede0);' : 'filter:drop-shadow(0 1px 2px rgba(0,0,0,.6));'
    basecampIcons.set(
      selected,
      L.divIcon({
        className: 'boondock-basecamp',
        iconSize: [36, 44],
        iconAnchor: [18, 42], // the point of the pin is the exact spot
        html:
          `<svg viewBox="0 0 36 44" width="36" height="44" aria-hidden="true" focusable="false" style="overflow:visible;${glow}">` +
          '<path d="M18 42 C18 42 3 27 3 16 A15 15 0 0 1 33 16 C33 27 18 42 18 42 Z" fill="#5f6f3a" stroke="#f1ede0" stroke-width="2.5" stroke-linejoin="round"/>' +
          '<path d="M10 22 L18 9 L26 22 Z" fill="#f1ede0" stroke="#1b1f23" stroke-width="1.5" stroke-linejoin="round"/>' +
          '<path d="M15.5 22 L18 16.5 L20.5 22 Z" fill="#1b1f23"/>' +
          '</svg>',
      }),
    )
  }
  return basecampIcons.get(selected)
}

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
 * `basecamps` = [{ id, name, lat, lng }] draws saved basecamps as tent markers. The parent must give it a height (the default is to fill its container).
 */
export default function TopoMap({
  view = DEFAULT_VIEW,
  pins = [],
  selectedId = null,
  flags = [],
  selectedFlagId = null,
  onFlagClick,
  basecamps = [],
  selectedBasecampId = null,
  onBasecampClick,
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

      {flags.map((flag) => (
        <Marker
          key={`flag-${flag.id}`}
          position={[flag.lat, flag.lng]}
          icon={flagIcon(flag.color, flag.id === selectedFlagId)}
          title={flag.message}
          eventHandlers={{ click: () => onFlagClick?.(flag) }}
        />
      ))}

      {basecamps.map((camp) => (
        <Marker
          key={`basecamp-${camp.id}`}
          position={[camp.lat, camp.lng]}
          icon={basecampIcon(camp.id === selectedBasecampId)}
          title={camp.name}
          zIndexOffset={500}
          eventHandlers={{ click: () => onBasecampClick?.(camp) }}
        />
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
