import { describe, expect, it } from 'vitest'
import { CATEGORIES, categoryLabel } from './categories'

describe('gear categories', () => {
  it('offers the original four plus protection, utilities and other', () => {
    expect(CATEGORIES.map((c) => c.value)).toEqual([
      'water_food',
      'power',
      'recovery',
      'shelter',
      'protection',
      'utilities',
      'other',
    ])
  })

  it('labels every category and falls back to the raw value for an unknown one', () => {
    expect(categoryLabel('protection')).toBe('Protection')
    expect(categoryLabel('utilities')).toBe('Utilities')
    expect(categoryLabel('other')).toBe('Other')
    expect(categoryLabel('mystery')).toBe('mystery')
  })
})
