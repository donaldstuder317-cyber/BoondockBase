import Logo from './Logo'

export default function AuthLayout({ title, children }) {
  return (
    <main className="topo-bg flex min-h-screen justify-center px-6 py-10">
      <div className="w-full max-w-md">
        <Logo />
        {title && (
          <h2 className="mt-6 text-center font-display text-4xl font-semibold uppercase tracking-wide text-khaki">
            {title}
          </h2>
        )}
        <div className="mt-6">{children}</div>
      </div>
    </main>
  )
}
