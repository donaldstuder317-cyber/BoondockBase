import { describe, expect, it } from 'vitest'
import { PIN_COLORS, PIN_MESSAGE_MAX, PIN_SUGGESTIONS, pinColorLabel, pinHex } from './pinColors'

// The land-status dot colors (see TopoMap): a pin flag must never look like one of these.
const LAND_STATUS_COLORS = ['#8aa05a', '#d99a3b', '#d8645a', '#9aa3ad']

describe('pin colors', () => {
  it('has the six colors the API accepts, each with a valid hex value', () => {
    expect(PIN_COLORS.map((color) => color.value)).toEqual(['blue', 'purple', 'teal', 'pink', 'orange', 'white'])
    for (const color of PIN_COLORS) expect(color.hex).toMatch(/^#[0-9a-f]{6}$/)
  })

  it('never reuses a land-status color', () => {
    for (const color of PIN_COLORS) expect(LAND_STATUS_COLORS).not.toContain(color.hex)
  })

  it('looks colors up, falling back to blue for an unknown value', () => {
    expect(pinHex('pink')).toBe('#f27bb4')
    expect(pinHex('chartreuse')).toBe(pinHex('blue'))
    expect(pinColorLabel('teal')).toBe('Teal')
  })

  it('keeps every suggestion inside the message limit', () => {
    for (const text of PIN_SUGGESTIONS) expect(text.length).toBeLessThanOrEqual(PIN_MESSAGE_MAX)
  })
})
