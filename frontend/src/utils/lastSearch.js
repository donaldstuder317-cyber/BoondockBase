const PREFIX = 'boondock:last-scout-search:'
const VERSION = 'v2' // bump the version if the saved shape ever changes
const TTL_MS = 12 * 60 * 60 * 1000 // the same 12 hours the server caches a search

// One entry per user, so a shared browser never shows one person's searches to another.
const keyFor = (userId) => `${PREFIX}${VERSION}:${userId}`

const isNum = (value) => typeof value === 'number' && Number.isFinite(value)

// Anything read back from storage is untrusted: check every field the page will touch.
function isValidSearch(parsed) {
  const { data } = parsed ?? {}
  return (
    isNum(parsed?.savedAt) &&
    typeof parsed.query === 'string' &&
    isNum(data?.center?.latitude) &&
    isNum(data?.center?.longitude) &&
    Array.isArray(data?.sites) &&
    data.sites.every(
      (site) =>
        site &&
        typeof site.id === 'string' &&
        typeof site.name === 'string' &&
        isNum(site.latitude) &&
        isNum(site.longitude) &&
        isNum(site.distance_mi),
    )
  )
}

export function loadLastSearch(userId) {
  if (userId == null) return null
  try {
    const key = keyFor(userId)
    const parsed = JSON.parse(localStorage.getItem(key) ?? 'null')
    if (!parsed) return null
    if (!isValidSearch(parsed) || Date.now() - parsed.savedAt > TTL_MS) {
      localStorage.removeItem(key) // expired or corrupted: don't leave it to crash the page again
      return null
    }
    return parsed
  } catch {
    return null // storage blocked, or the saved value was corrupted: just start fresh
  }
}

export function saveLastSearch(userId, query, data) {
  if (userId == null) return
  try {
    localStorage.setItem(keyFor(userId), JSON.stringify({ savedAt: Date.now(), query, data }))
  } catch {
    // Storage full or unavailable: remembering the search is a nicety, never a requirement.
  }
}

// Removes every user's saved search (and any older-version key) from this browser.
export function clearLastSearch() {
  try {
    Object.keys(localStorage)
      .filter((key) => key.startsWith(PREFIX) || key === 'boondock:last-scout-search:v1')
      .forEach((key) => localStorage.removeItem(key))
  } catch {
    // ignore
  }
}
