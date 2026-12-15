const VARIANTS = {
  primary: 'bg-olive text-cream hover:bg-olive-dark',
  danger: 'border border-field-line bg-transparent text-danger hover:bg-field',
  secondary: 'border border-field-line bg-transparent text-cream hover:bg-ink',
  destructive: 'bg-danger text-ink hover:opacity-90',
}


export default function Button({ variant = 'primary', className = '', children, ...props }) {
  return (
    <button
      className={`w-full cursor-pointer rounded-full py-4 font-display text-2xl font-bold uppercase tracking-wide transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}
