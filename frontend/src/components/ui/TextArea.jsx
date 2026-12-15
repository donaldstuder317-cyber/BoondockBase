import { useId } from 'react'

export default function TextArea({ label, error, className = '', ...props }) {
  const id = useId()
  const errorId = `${id}-error`

  return (
    <div className={className}>
      <label
        htmlFor={id}
        className="mb-1 block pl-4 font-display text-sm uppercase tracking-widest text-khaki"
      >
        {label}
      </label>
      <textarea
        id={id}
        rows={4}
        aria-invalid={error ? 'true' : 'false'}
        aria-describedby={error ? errorId : undefined}
        className={`w-full rounded-3xl border bg-field px-5 py-3.5 text-lg text-cream placeholder:text-cream/40 focus:outline-none focus:ring-2 focus:ring-olive ${
          error ? 'border-danger' : 'border-field-line'
        }`}
        {...props}
      />
      {error && (
        <p id={errorId} role="alert" className="mt-1 pl-4 text-sm text-danger">
          {error}
        </p>
      )}
    </div>
  )
}
