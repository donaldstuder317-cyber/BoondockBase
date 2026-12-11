export default function Button({ children, className = '', ...props }) {
  return (
    <button
      className={`w-full cursor-pointer rounded-full bg-olive py-4 font-display text-2xl font-bold uppercase tracking-wide text-cream transition hover:bg-olive-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream disabled:cursor-not-allowed disabled:opacity-60 ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}
