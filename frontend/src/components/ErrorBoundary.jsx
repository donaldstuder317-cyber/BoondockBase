import { Component } from 'react'

// Catches errors thrown while rendering, so one broken component shows a recovery screen
// instead of a blank page. (It does not catch errors in event handlers or async code: those
// are already handled where they happen, with a message in the UI.)
export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error, info) {
    console.error('Unhandled UI error', error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="topo-bg flex min-h-screen flex-col items-center justify-center gap-6 px-6 text-center">
        <h1 className="font-display text-4xl uppercase tracking-wide text-cream">Something went wrong</h1>
        <p className="max-w-sm text-lg text-khaki">
          The app hit an unexpected problem. Your saved data is safe. Reloading usually fixes it.
        </p>
        <button
          type="button"
          onClick={() => window.location.assign('/basecamps')} // a full reload clears the broken state
          className="rounded-full bg-olive px-8 py-3 font-display text-2xl uppercase tracking-wide text-cream hover:bg-olive-dark focus:outline-none focus-visible:ring-2 focus-visible:ring-cream"
        >
          Reload the app
        </button>
      </main>
    )
  }
}
