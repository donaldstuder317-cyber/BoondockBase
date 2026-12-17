// Single-select chips. aria-pressed tells screen readers which one is active.
export default function FilterChips({ filters, value, onChange, label = 'Filter basecamps' }) {
  return (
    <div
      role="group"
      aria-label={label}
      className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1"
    >
      {filters.map((filter) => {
        const active = filter.key === value
        return (
          <button
            key={filter.key}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(filter.key)}
            className={`shrink-0 cursor-pointer rounded-full border px-5 py-2 font-display text-lg uppercase tracking-wide focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream ${
              active
                ? 'border-olive bg-olive text-cream'
                : 'border-field-line bg-transparent text-khaki hover:text-cream'
            }`}
          >
            {filter.label}
          </button>
        )
      })}
    </div>
  )
}
