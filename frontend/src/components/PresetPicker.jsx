import axios from 'axios'
import { useEffect, useState } from 'react'
import api from '../api/client'
import { CATEGORIES, categoryLabel } from '../utils/categories'
import flattenErrors from '../utils/flattenErrors'
import Button from './ui/Button'

function applyErrorMessage(error) {
  const status = error.response?.status
  if (status === 429) return 'Too many changes — wait a minute and try again'
  if (status === 400) {
    const first = Object.values(flattenErrors(error.response.data))[0]
    if (first) return first
  }
  return "Couldn't apply that preset — try again"
}

// Rendered only while the dialog is open, so it always starts fresh at the list.
export default function PresetPicker({ currentCount, onApply, onCancel }) {
  const [load, setLoad] = useState({ status: 'loading', presets: [] })
  const [chosen, setChosen] = useState(null)
  const [mode, setMode] = useState('add')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    api
      .get('/loadout-presets/', { signal: controller.signal })
      .then(({ data }) => setLoad({ status: 'ready', presets: data }))
      .catch((failure) => {
        if (!axios.isCancel(failure)) setLoad({ status: 'failed', presets: [] })
      })
    return () => controller.abort()
  }, [])

  const apply = async () => {
    setBusy(true)
    setError('')
    try {
      await onApply(chosen.key, mode) // on success the parent closes this dialog
    } catch (failure) {
      setError(applyErrorMessage(failure))
      setBusy(false)
    }
  }

  if (load.status === 'loading') return <p className="text-khaki">Loading presets…</p>
  if (load.status === 'failed') {
    return (
      <div className="space-y-4">
        <p role="alert" className="text-danger">
          Couldn&rsquo;t load the presets — try again
        </p>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Close
        </Button>
      </div>
    )
  }

  if (!chosen) {
    return (
      <div className="space-y-3">
        <p className="text-khaki">Start from a ready-made list. You can change anything afterwards.</p>
        <ul className="space-y-3">
          {load.presets.map((preset) => (
            <li key={preset.key}>
              <button
                type="button"
                onClick={() => setChosen(preset)}
                className="w-full cursor-pointer rounded-2xl border border-field-line bg-ink/50 p-4 text-left hover:border-khaki focus-visible:outline-2 focus-visible:outline-cream"
              >
                <span className="flex items-baseline justify-between gap-3">
                  <span className="font-display text-2xl font-semibold uppercase tracking-wide text-cream">
                    {preset.name}
                  </span>
                  <span className="shrink-0 text-sm text-khaki">{preset.item_count} items</span>
                </span>
                <span className="block text-khaki">{preset.tagline}</span>
              </button>
            </li>
          ))}
        </ul>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div>
        <h3 className="font-display text-2xl font-semibold uppercase tracking-wide text-cream">{chosen.name}</h3>
        <p className="text-khaki">{chosen.description}</p>
      </div>

      <div className="max-h-56 space-y-3 overflow-y-auto rounded-2xl border border-field-line bg-ink/50 p-4">
        {CATEGORIES.map((category) => {
          const items = chosen.items.filter((item) => item.category === category.value)
          if (items.length === 0) return null
          return (
            <section key={category.value}>
              <h4 className="font-display text-sm uppercase tracking-widest text-khaki">
                {categoryLabel(category.value)}
              </h4>
              <ul className="text-cream">
                {items.map((item) => (
                  <li key={item.item_name}>
                    {item.item_name}
                    {item.quantity > 1 && <span className="text-khaki"> × {item.quantity}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )
        })}
      </div>

      <fieldset className="space-y-2">
        <legend className="mb-1 font-display text-sm uppercase tracking-widest text-khaki">How to apply it</legend>
        <label className="flex cursor-pointer items-start gap-3 text-cream">
          <input type="radio" name="preset-mode" checked={mode === 'add'} onChange={() => setMode('add')} className="mt-0.5" />
          <span>
            Add to my list
            <span className="block text-sm text-khaki">Keeps what you have and skips items you already added.</span>
          </span>
        </label>
        <label className="flex cursor-pointer items-start gap-3 text-cream">
          <input
            type="radio"
            name="preset-mode"
            checked={mode === 'replace'}
            onChange={() => setMode('replace')}
            className="mt-0.5"
          />
          <span>
            Replace my list
            <span className="block text-sm text-khaki">Removes everything on this basecamp&rsquo;s list first.</span>
          </span>
        </label>
      </fieldset>

      {mode === 'replace' && currentCount > 0 && (
        <p role="status" className="rounded-2xl border border-danger px-4 py-3 text-danger">
          This will remove your current {currentCount} {currentCount === 1 ? 'item' : 'items'}.
        </p>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}

      <div className="flex gap-3">
        <Button type="button" variant="secondary" onClick={() => setChosen(null)} disabled={busy} className="py-3! text-xl!">
          Back
        </Button>
        <Button
          type="button"
          variant={mode === 'replace' && currentCount > 0 ? 'destructive' : 'primary'}
          onClick={apply}
          disabled={busy}
          className="py-3! text-xl!"
        >
          {busy ? 'Applying…' : mode === 'replace' ? 'Replace' : 'Add'}
        </Button>
      </div>
    </div>
  )
}
