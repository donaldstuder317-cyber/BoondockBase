import { Pencil, Trash2 } from 'lucide-react'
import { pinColorLabel, pinHex } from '../utils/pinColors'
import { Shell } from './SitePreviewCard'
import Button from './ui/Button'

export default function PinCard({ pin, onEdit, onDelete, onClose }) {
  return (
    <Shell
      title={pin.message}
      subtitle={`${Number(pin.latitude).toFixed(5)}, ${Number(pin.longitude).toFixed(5)}`}
      onClose={onClose}
    >
      <p className="flex items-center gap-2 text-khaki">
        <span
          aria-hidden="true"
          style={{ backgroundColor: pinHex(pin.color) }}
          className="inline-block h-4 w-4 shrink-0 rounded-full border border-ink"
        />
        {pinColorLabel(pin.color)} flag &middot; only you can see your pins
      </p>
      <div className="flex gap-3">
        <Button type="button" variant="secondary" onClick={onEdit} className="py-3! text-xl!">
          <Pencil aria-hidden="true" className="mr-2 inline" size={20} />
          Edit
        </Button>
        <Button type="button" variant="danger" onClick={onDelete} className="py-3! text-xl!">
          <Trash2 aria-hidden="true" className="mr-2 inline" size={20} />
          Delete
        </Button>
      </div>
    </Shell>
  )
}
