// Four bars, the first `level` of them filled. role="img" + aria-label gives screen readers one
// clear sentence instead of four meaningless boxes.
export default function SignalBars({ level, className = '' }) {
  return (
    <span
      role="img"
      aria-label={`Cell signal ${level} of 4`}
      className={`inline-flex items-end gap-0.5 ${className}`}
    >
      {[1, 2, 3, 4].map((bar) => (
        <span
          key={bar}
          aria-hidden="true"
          style={{ height: `${6 + bar * 4}px` }}
          className={`w-1.5 rounded-sm ${bar <= level ? 'bg-khaki' : 'bg-field-line'}`}
        />
      ))}
    </span>
  )
}
