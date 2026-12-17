const LEVELS = [0, 1, 2, 3, 4]

// Real radio inputs: arrow keys move between levels and screen readers announce the group.
export default function SignalSelector({ value, onChange }) {
  return (
    <fieldset>
      <legend className="mb-2 pl-1 font-display text-lg uppercase tracking-widest text-khaki">
        Cell Signal
      </legend>
      <div className="flex gap-2">
        {LEVELS.map((level) => (
          <div key={level} className="flex-1">
            <input
              type="radio"
              id={`signal-${level}`}
              name="cell_signal"
              value={level}
              checked={value === level}
              onChange={() => onChange(level)}
              className="peer sr-only"
            />
            <label
              htmlFor={`signal-${level}`}
              className="block cursor-pointer rounded-full border border-field-line bg-field py-2 text-center text-lg text-cream peer-checked:border-olive peer-checked:bg-olive peer-checked:font-bold peer-focus-visible:ring-2 peer-focus-visible:ring-cream"
            >
              {level}
            </label>
          </div>
        ))}
      </div>
      <p className="mt-1 pl-1 text-sm text-khaki">0 = no signal · 4 = full bars</p>
    </fieldset>
  )
}
