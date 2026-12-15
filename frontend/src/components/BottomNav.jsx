import { Backpack, Binoculars, Tent, User } from 'lucide-react'
import { NavLink } from 'react-router-dom'

const ITEMS = [
  { to: '/basecamps', label: 'Basecamps', Icon: Tent },
  { label: 'Scout', Icon: Binoculars, soon: 'Coming in Phase 6' },
  { label: 'Gear', Icon: Backpack, soon: 'Coming in Phase 5' },
  { to: '/profile', label: 'Profile', Icon: User },
]

const ITEM_CLASSES = 'flex flex-col items-center gap-1 py-3 font-display text-sm uppercase tracking-wide'

export default function BottomNav() {
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-field-line bg-ink/95 backdrop-blur"
    >
      <ul className="mx-auto grid max-w-md grid-cols-4">
        {ITEMS.map(({ to, label, Icon, soon }) => (
          <li key={label}>
            {to ? (
              <NavLink
                to={to}
                className={({ isActive }) =>
                  `${ITEM_CLASSES} ${isActive ? 'text-public' : 'text-khaki hover:text-cream'}`
                }
              >
                <Icon aria-hidden="true" />
                {label}
              </NavLink>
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
        ))}
      </ul>
    </nav>
  )
}
