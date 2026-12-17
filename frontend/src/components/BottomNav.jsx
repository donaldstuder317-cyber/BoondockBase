import { Backpack, Binoculars, Tent, User } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'

const LOADOUT_PATH = /^\/basecamps\/[^/]+\/loadout\/?$/

const ITEMS = [
  {
    to: '/basecamps',
    label: 'Basecamps',
    Icon: Tent,
    isActive: (path) => path.startsWith('/basecamps') && !LOADOUT_PATH.test(path),
  },
  { to: '/scout', label: 'Scout', Icon: Binoculars, isActive: (path) => path.startsWith('/scout') },
  {
    to: '/gear',
    label: 'Gear',
    Icon: Backpack,
    isActive: (path) => path === '/gear' || LOADOUT_PATH.test(path),
  },
  { to: '/profile', label: 'Profile', Icon: User, isActive: (path) => path.startsWith('/profile') },
]

const ITEM_CLASSES = 'flex flex-col items-center gap-1 py-3 font-display text-sm uppercase tracking-wide'

export default function BottomNav() {
  const { pathname } = useLocation()

  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-field-line bg-ink/95 backdrop-blur"
    >
      <ul className="mx-auto grid max-w-md grid-cols-4">
        {ITEMS.map(({ to, label, Icon, soon, isActive }) => {
          const active = Boolean(isActive?.(pathname))
          return (
            <li key={label}>
              {to ? (
                <Link
                  to={to}
                  aria-current={active ? 'page' : undefined}
                  className={`${ITEM_CLASSES} ${active ? 'text-public' : 'text-khaki hover:text-cream'}`}
                >
                  <Icon aria-hidden="true" />
                  {label}
                </Link>
              ) : (
                <span
                  aria-disabled="true"
                  title={soon}
                  className={`${ITEM_CLASSES} cursor-not-allowed text-khaki/40`}
                >
                  <Icon aria-hidden="true" />
                  {label}
                </span>
              )}
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
