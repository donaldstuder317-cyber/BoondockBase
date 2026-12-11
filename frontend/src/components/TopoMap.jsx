import 'leaflet/dist/leaflet.css'
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet'

const PIN_COLORS = {
  public: '#7fb069', // BLM / USFS
  restricted: '#e5736a',
  unverified: '#e0b04a',
}

const DEFAULT_CENTER = [35.1983, -111.6513] // Flagstaff, AZ

/**
 * Reusable dark map. `pins` = [{ id, name, lat, lng, status: 'public' | 'restricted' | 'unverified' }].
 * The parent must give it a height (e.g. className="h-[70vh]").
 */
export default function TopoMap({
  center = DEFAULT_CENTER,
  zoom = 9,
  pins = [],
  className = 'h-full w-full',
}) {
  return (
    <MapContainer center={center} zoom={zoom} scrollWheelZoom className={className}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
        url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
        subdomains="abcd"
        maxZoom={19}
      />
      {pins.map((pin) => (
        <CircleMarker
          key={pin.id}
          center={[pin.lat, pin.lng]}
          radius={10}
          pathOptions={{
            color: '#1b1f23',
            weight: 2,
            fillColor: PIN_COLORS[pin.status] ?? PIN_COLORS.unverified,
            fillOpacity: 0.95,
          }}
        >
          <Popup>{pin.name}</Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
