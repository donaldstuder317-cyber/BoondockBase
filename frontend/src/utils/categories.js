// One source of truth for gear categories (the values match the API).
export const CATEGORIES = [
  { value: 'water_food', label: 'Water & Food' },
  { value: 'power', label: 'Power' },
  { value: 'recovery', label: 'Recovery' },
  { value: 'shelter', label: 'Shelter' },
  { value: 'protection', label: 'Protection' },
  { value: 'utilities', label: 'Utilities' },
  { value: 'other', label: 'Other' },
]

export const categoryLabel = (value) => CATEGORIES.find((c) => c.value === value)?.label ?? value
