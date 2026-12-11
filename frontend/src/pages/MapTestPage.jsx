import TopoMap from '../components/TopoMap'

const SAMPLE_PINS = [
  { id: 1, name: 'Sample: Public (BLM/USFS)', lat: 35.25, lng: -111.7, status: 'public' },
  { id: 2, name: 'Sample: Restricted', lat: 35.15, lng: -111.5, status: 'restricted' },
  { id: 3, name: 'Sample: Unverified / Private', lat: 35.05, lng: -111.8, status: 'unverified' },
]

export default function MapTestPage() {
  return (
    <div className="h-screen">
      <TopoMap pins={SAMPLE_PINS} />
    </div>
  )
}
