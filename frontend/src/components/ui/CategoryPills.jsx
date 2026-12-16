import { CATEGORIES } from '../../utils/categories'

// Real radio inputs, like the clearance pills: arrow keys and screen readers work for free.
export default function CategoryPills({ value, onChange, legend = 'Category' }) {
  return (
    <fieldset>
      <legend className="mb-2 pl-1 font-display text-lg uppercase tracking-widest text-khaki">
        {legend}
      </legend>
      <div className="flex flex-wrap gap-2">
        {CATEGORIES.map((category) => (
          <div key={category.value}>
            <input
              type="radio"
              id={`category-${category.value}`}
              name="category"
              value={category.value}
              checked={value === category.value}
              onChange={() => onChange(category.value)}
              className="peer sr-only"
            />
            <label
              htmlFor={`category-${category.value}`}
              className="block cursor-pointer rounded-full border border-field-line bg-field px-4 py-2 text-cream peer-checked:border-olive peer-checked:bg-olive peer-checked:font-bold peer-focus-visible:ring-2 peer-focus-visible:ring-cream"
            >
              {category.label}
            </label>
          </div>
        ))}
      </div>
    </fieldset>
  )
}
