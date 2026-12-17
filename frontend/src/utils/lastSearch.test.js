import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearLastSearch, loadLastSearch, saveLastSearch } from './lastSearch'

const KEY = (id) => `boondock:last-scout-search:v2:${id}`
const DATA = {
  center: { latitude: 35.2, longitude: -111.6 },
  sites: [{ id: 'node/1', name: 'Quiet Spot', latitude: 35.21, longitude: -111.61, distance_mi: 3.2 }],
}

beforeEach(() => localStorage.clear())
afterEach(() => vi.useRealTimers())

describe('lastSearch', () => {
  it('saves and loads a search', () => {
    saveLastSearch(1, 'Flagstaff', DATA)
    expect(loadLastSearch(1)).toMatchObject({ query: 'Flagstaff', data: DATA })
  })

  it("never shows one user's search to another", () => {
    saveLastSearch(1, 'Flagstaff', DATA)
    expect(loadLastSearch(2)).toBeNull()
  })

  it('does nothing without a user id', () => {
    saveLastSearch(null, 'Flagstaff', DATA)
    expect(localStorage.length).toBe(0)
    expect(loadLastSearch(null)).toBeNull()
  })

  it('treats a search older than 12 hours as gone and deletes it', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-01-01T00:00:00Z'))
    saveLastSearch(1, 'Flagstaff', DATA)
    vi.setSystemTime(new Date('2026-01-01T13:00:00Z'))
    expect(loadLastSearch(1)).toBeNull()
    expect(localStorage.getItem(KEY(1))).toBeNull()
  })

  it('survives corrupted JSON', () => {
    localStorage.setItem(KEY(1), 'not json{')
    expect(loadLastSearch(1)).toBeNull()
  })

  it('rejects and removes a saved value with the wrong shape', () => {
    const bad = { savedAt: Date.now(), query: 'x', data: { center: { latitude: 'north' }, sites: [] } }
    localStorage.setItem(KEY(1), JSON.stringify(bad))
    expect(loadLastSearch(1)).toBeNull()
    expect(localStorage.getItem(KEY(1))).toBeNull()
  })

  it('clearLastSearch removes every user and the old v1 key, but nothing else', () => {
    saveLastSearch(1, 'a', DATA)
    saveLastSearch(2, 'b', DATA)
    localStorage.setItem('boondock:last-scout-search:v1', '{}')
    localStorage.setItem('theme', 'dark')
    clearLastSearch()
    expect(Object.keys(localStorage)).toEqual(['theme'])
  })
})
