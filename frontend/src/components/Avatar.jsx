// A user's photo, or the app's compass emblem when they haven't uploaded one. Purely decorative:
// the person's name is always shown next to it, so the image has no alt text of its own.
export default function Avatar({ url, className = 'h-24 w-24' }) {
  if (url) {
    return <img src={url} alt="" className={`rounded-full border-2 border-field-line object-cover ${className}`} />
  }
  return (
    <svg
      viewBox="0 0 64 64"
      className={`text-khaki ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="32" cy="32" r="26" />
      <path d="M40 24 L35 35 L24 40 L29 29 Z" fill="currentColor" />
    </svg>
  )
}
