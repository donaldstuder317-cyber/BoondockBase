// The first thing a keyboard user reaches: a link that jumps past the navigation to the page content.
export default function SkipLink() {
  const skip = (event) => {
    event.preventDefault()
    const main = document.querySelector('main')
    if (main) {
      main.setAttribute('tabindex', '-1')
      main.focus()
    }
  }
  return (
    <>
      <a
        href="#main"
        onClick={skip}
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-full focus:bg-cream focus:px-5 focus:py-2 focus:font-display focus:text-xl focus:uppercase focus:text-ink"
      >
        Skip to content
      </a>
      {/* The link needs a real anchor target to be valid; the click handler moves focus to <main> instead. */}
      <span id="main" />
    </>
  )
}
