import { useEffect, useState } from 'react'

// One notification. It lives only as long as its message (the parent gives it key={message}), so its
// "paused" state resets by itself. Hover or keyboard focus pauses the countdown (WCAG 2.2.1: people
// who need more time must be able to get it), and a toast with an action stays up longer.
function Bubble({ message, action, onDone, duration }) {
  const [paused, setPaused] = useState(false)
  const ms = action ? Math.max(duration, 8000) : duration

  useEffect(() => {
    if (paused) return undefined
    const timer = setTimeout(onDone, ms)
    return () => clearTimeout(timer)
  }, [paused, onDone, ms])

  return (
    <div
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className="pointer-events-auto flex items-center gap-5 rounded-full bg-olive px-6 py-3 font-display text-lg uppercase tracking-wide text-cream shadow-lg"
    >
      <p>{message}</p>
      {action && (
        <button
          type="button"
          onClick={() => {
            action.onClick()
            onDone()
          }}
          className="rounded font-bold underline underline-offset-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-cream"
        >
          {action.label}
        </button>
      )}
    </div>
  )
}

// The live region is always mounted so screen readers announce the message when it appears.
export default function Toast({ message, onDone, duration = 3000, action }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex justify-center px-6"
    >
      {message && <Bubble key={message} message={message} action={action} onDone={onDone} duration={duration} />}
    </div>
  )
}
