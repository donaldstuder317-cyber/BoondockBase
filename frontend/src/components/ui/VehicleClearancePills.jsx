const OPTIONS = [
  { value: 'tent', label: 'Tent' },
  { value: 'awd', label: 'AWD' },
  { value: '4x4', label: '4x4' },
  { value: 'camper_van', label: 'Camper Van' },
]

// Real radio inputs give us arrow-key navigation and screen-reader support for free.
export default function VehicleClearancePills({ value, onChange, legend = 'Default Vehicle Clearance' }) {
  return (
    <fieldset>
      <legend className="mb-2 pl-1 font-display text-lg uppercase tracking-widest text-khaki">
        {legend}
      </legend>
      <div className="flex flex-wrap gap-2">
        {OPTIONS.map((option) => (
          <div key={option.value}>
            <input
              type="radio"
              id={`clearance-${option.value}`}
              name="default_vehicle_clearance"
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
              className="peer sr-only"
            />
            <label
              htmlFor={`clearance-${option.value}`}
              className="block cursor-pointer rounded-full border border-field-line bg-field px-5 py-2 text-cream peer-checked:border-olive peer-checked:bg-olive peer-checked:font-bold peer-focus-visible:ring-2 peer-focus-visible:ring-cream"
            >
              {option.label}
            </label>
          </div>
        ))}
      </div>
    </fieldset>
  )
}
