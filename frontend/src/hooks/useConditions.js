import axios from 'axios'
import { useEffect, useState } from 'react'
import api from '../api/client'

// Shared across every card and page: one request per ~1 km cell, reused for a few minutes. The
// server also caches for an hour, but this stops a dashboard of 50 cards (or a filter toggle that
// remounts them) from spending the per-user rate limit on answers we already have.
const CLIENT_TTL_MS = 5 * 60 * 1000
const cache = new Map() // cellKey -> { promise, expires }

const cellKey = (lat, lon) => `${Number(lat).toFixed(2)},${Number(lon).toFixed(2)}`

// For tests: forget everything cached so one test can't leak into the next.
export function clearConditionsCache() {
  cache.clear()
}

function fetchConditions(latitude, longitude) {
  const key = cellKey(latitude, longitude)
  const hit = cache.get(key)
  if (hit && hit.expires > Date.now()) return hit.promise
  const promise = api
    .get('/scout/conditions/', { params: { lat: latitude, lon: longitude } })
    .then(({ data }) => data)
  cache.set(key, { promise, expires: Date.now() + CLIENT_TTL_MS })
  // Never keep a failure: the next attempt (or Retry button) must reach the server again.
  promise.catch(() => {
    if (cache.get(key)?.promise === promise) cache.delete(key)
  })
  return promise
}

// Fetches current conditions + the 7-day forecast for one point. "Loading" is derived (the stored
// result belongs to a different key), so the effect never has to set state synchronously.
// Pass null coordinates to skip the request (for example before a basecamp has loaded).
export default function useConditions(latitude, longitude) {
  const enabled = latitude != null && longitude != null
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState({ key: '', data: null, error: null })
  const key = `${latitude},${longitude},${attempt}`

  useEffect(() => {
    if (!enabled) return undefined
    let cancelled = false
    fetchConditions(latitude, longitude)
      .then((data) => {
        if (!cancelled) setResult({ key, data, error: null })
      })
      .catch((error) => {
        if (cancelled || axios.isCancel(error)) return
        setResult({ key, data: null, error: error.response?.status === 429 ? 'rate_limited' : 'failed' })
      })
    return () => {
      cancelled = true
    }
  }, [enabled, latitude, longitude, key])

  const settled = enabled && result.key === key
  return {
    data: settled ? result.data : null,
    error: settled && Boolean(result.error),
    rateLimited: settled && result.error === 'rate_limited',
    loading: enabled && !settled,
    retry: () => setAttempt((n) => n + 1),
  }
}
