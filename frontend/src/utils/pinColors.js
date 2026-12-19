// One source of truth for map-pin colors (the `value`s match the API). None of these are the
// green / amber / red / grey that mean land status on the map, so the two can never be confused.
export const PIN_COLORS = [
  { value: 'blue', label: 'Blue', hex: '#4f9cf0' },
  { value: 'purple', label: 'Purple', hex: '#a77bf3' },
  { value: 'teal', label: 'Teal', hex: '#2fc4b2' },
  { value: 'pink', label: 'Pink', hex: '#f27bb4' },
  { value: 'orange', label: 'Orange', hex: '#f08a3c' },
  { value: 'white', label: 'White', hex: '#f4f1e8' },
]

export const pinHex = (value) => (PIN_COLORS.find((color) => color.value === value) ?? PIN_COLORS[0]).hex
export const pinColorLabel = (value) => PIN_COLORS.find((color) => color.value === value)?.label ?? value

export const PIN_MESSAGE_MAX = 80
export const MAX_PINS = 200

// One-tap messages; the user can still type anything.
export const PIN_SUGGESTIONS = ['Water source', 'Fishing spot', 'Closest restroom', 'Trailhead', 'Great view', 'Hazard']
