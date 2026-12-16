import { Check, Pencil, Trash2 } from 'lucide-react'
import { categoryLabel } from '../utils/categories'

// The whole left side is one <label>, so tapping the name toggles too (a big, easy target).
export default function GearItemCard({ item, onToggle, onEdit, onRemove, removing = false }) {
  return (
    <li
      className={`flex items-center rounded-3xl border border-field-line bg-field/80 pr-2 ${
        removing ? 'opacity-50' : ''
      }`}
    >
      <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-4 p-4">
        <input
          type="checkbox"
          checked={item.is_packed}
          onChange={() => onToggle(item)}
          disabled={removing}
          className="peer sr-only"
        />
        <span
          aria-hidden="true"
          className={`grid h-9 w-9 shrink-0 place-items-center rounded-md border-2 text-ink peer-focus-visible:ring-2 peer-focus-visible:ring-cream ${
            item.is_packed ? 'border-olive bg-olive' : 'border-field-line'
          }`}
        >
          {item.is_packed && <Check size={22} strokeWidth={3} />}
        </span>
        <span className="min-w-0">
          <span className="block break-words text-xl text-cream">{item.item_name}</span>
          <span className="block text-sm text-khaki">
            Qty {item.quantity} · {categoryLabel(item.category)}
          </span>
        </span>
      </label>
      <button
        type="button"
        aria-label={`Edit ${item.item_name}`}
        onClick={() => onEdit(item)}
        disabled={removing}
        className="cursor-pointer rounded-full p-2.5 text-khaki hover:text-cream focus-visible:outline-2 focus-visible:outline-cream disabled:cursor-not-allowed"
      >
        <Pencil aria-hidden="true" size={20} />
      </button>
      <button
        type="button"
        aria-label={`Remove ${item.item_name}`}
        onClick={() => onRemove(item)}
        disabled={removing}
        className="cursor-pointer rounded-full p-2.5 text-khaki hover:text-danger focus-visible:outline-2 focus-visible:outline-cream disabled:cursor-not-allowed"
      >
        <Trash2 aria-hidden="true" size={20} />
      </button>
    </li>
  )
}
