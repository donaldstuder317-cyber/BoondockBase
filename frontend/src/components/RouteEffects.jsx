import { useEffect, useRef } from 'react'
import { matchPath, useLocation } from 'react-router-dom'

// Most specific pattern first: "/basecamps/new" must win over "/basecamps/:id".
const TITLES = [
  ['/login', 'Sign in'],
  ['/register', 'Create account'],
  ['/basecamps/new', 'New basecamp'],
  ['/basecamps/:id/edit', 'Edit basecamp'],
  ['/basecamps/:id/loadout', 'Gear loadout'],
  ['/basecamps/:id', 'Basecamp'],
  ['/basecamps', 'My basecamps'],
  ['/profile', 'Profile & settings'],
  ['/gear', 'Gear'],
  ['/scout', 'Scout'],
]

// Renders nothing. On every navigation it (1) sets the browser tab title and (2) moves keyboard and
// screen-reader focus to the new page's <main>, because a single-page app doesn't reload the page.
export default function RouteEffects() {
  const { pathname } = useLocation()
  const lastPath = useRef(pathname)

  useEffect(() => {
    const match = TITLES.find(([pattern]) => matchPath({ path: pattern, end: true }, pathname))
    document.title = `${match ? match[1] : 'Page not found'} · BoondockBase`

    if (lastPath.current === pathname) return // first load (or a StrictMode re-run): leave focus alone
    lastPath.current = pathname
    window.scrollTo(0, 0)
    const main = document.querySelector('main')
    if (main) {
      main.setAttribute('tabindex', '-1') // focusable by code, not by the Tab key
      main.focus({ preventScroll: true })
    }
  }, [pathname])

  return null
}
