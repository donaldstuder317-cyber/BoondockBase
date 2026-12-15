const STATUS = {
  public_blm: { label: 'Public Land · BLM', classes: 'bg-public text-ink' },
  public_usfs: { label: 'Public Land · USFS', classes: 'bg-public text-ink' },
  restricted: { label: 'Restricted · Permit', classes: 'bg-restricted text-ink' },
  unverified: { label: 'Unverified / Likely Private', classes: 'bg-private text-ink' },
  unavailable: {
    label: 'Land status unavailable — verify locally',
    classes: 'border border-field-line text-khaki',
  },
}

// The label text, not just the color, carries the meaning, so it works for color-blind users.
export default function LandStatusBadge({ status }) {
  const config = STATUS[status]
  if (!config) return null
  return (
    <span
      className={`inline-block rounded-md px-3 py-1 font-display text-sm font-bold uppercase tracking-wide ${config.classes}`}
    >
      {config.label}
    </span>
  )
}
