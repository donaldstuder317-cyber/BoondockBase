export default function Logo() {
  return (
    <div className="flex flex-col items-center text-center">
      <svg
        viewBox="0 0 120 110"
        className="h-24 w-auto text-khaki"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M18 54 L44 20 L54 32 L68 10 L102 54" />
        <path d="M14 54 H106" />
        <path d="M26 54 A34 34 0 1 0 94 54" />
        <path d="M68 62 L58 92 L52 70 L46 64 Z" fill="currentColor" />
      </svg>
      <h1 className="mt-3 font-display text-5xl font-bold uppercase tracking-wide text-cream">
        Boondock<span className="font-medium">Base</span>
      </h1>
      <p className="font-display text-sm uppercase tracking-[0.3em] text-khaki">
        Off-Grid Camp Planner
      </p>
    </div>
  )
}
