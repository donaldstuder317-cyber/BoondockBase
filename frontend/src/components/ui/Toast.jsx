import { useEffect } from 'react'

// The live region is always mounted so screen readers announce the message when it appears.
export default function Toast({ message, onDone, duration = 3000 }) {
  useEffect(() => {
    if (!message) return undefined
    const timer = setTimeout(onDone, duration)
    return () => clearTimeout(timer)
  }, [message, onDone, duration])

  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex justify-center px-6"

    >
      {message && (
        <p className="rounded-full bg-olive px-6 py-3 font-display text-lg uppercase tracking-wide text-cream shadow-lg">
          {message}
        </p>
      )}
    </div>
  )
}
