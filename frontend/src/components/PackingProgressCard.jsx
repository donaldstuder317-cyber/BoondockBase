export default function PackingProgressCard({ packed, total }) {
  const percent = total === 0 ? 0 : Math.round((packed / total) * 100)
  const ready = total > 0 && packed === total

  return (
    <section
      aria-label="Packing progress"
      className="rounded-3xl border border-field-line bg-field/80 p-5"
    >
      <p className="font-display text-3xl font-semibold uppercase tracking-wide text-khaki">
        {packed} / {total} Packed{ready && ' — Ready to roll'}
      </p>
      <div
        role="progressbar"
        aria-label="Items packed"
        aria-valuemin={0}
        aria-valuemax={Math.max(total, 1)}
        aria-valuenow={packed}
        className="mt-3 h-3 overflow-hidden rounded-full bg-ink"
      >
        <div
          style={{ width: `${percent}%` }}
          className="h-full rounded-full bg-olive transition-[width] duration-300"
        />
      </div>
    </section>
  )
}
