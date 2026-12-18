import { useState } from 'react'
import flattenErrors from '../utils/flattenErrors'
import { PIN_COLORS, PIN_MESSAGE_MAX, PIN_SUGGESTIONS } from '../utils/pinColors'
import Button from './ui/Button'
import TextField from './ui/TextField'

function saveErrorMessage(error) {
  const status = error.response?.status
  if (status === 429) return 'Too many changes — wait a minute and try again'
  if (status === 404) return 'That pin no longer exists'
  if (status === 400) {
    const first = Object.values(flattenErrors(error.response.data))[0]
    if (first) return first
  }
  return "Couldn't save the pin — try again"
}

// Rendered only while its dialog is open, so it always starts fresh. `onSubmit` throws on failure;
// on success the parent closes the dialog.
export default function PinForm({ initial, onSubmit, onCancel }) {
  const [message, setMessage] = useState(initial?.message ?? '')
  const [color, setColor] = useState(initial?.color ?? 'blue')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    const trimmed = message.trim()
    if (!trimmed) {
      setError('Enter a message for this pin')
      return
    }
    setSaving(true)
    setError('')
    try {
      await onSubmit({ message: trimmed, color })
    } catch (failure) {
      setError(saveErrorMessage(failure))
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <div>
        <TextField
          label="Message"
          name="message"
          maxLength={PIN_MESSAGE_MAX}
          autoFocus
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          placeholder="Water source, fishing spot…"
          error={error}
        />
        <p className="mt-1 pr-2 text-right text-sm text-khaki">
          {message.length}/{PIN_MESSAGE_MAX}
        </p>
      </div>

      <div>
        <p className="mb-2 font-display text-sm uppercase tracking-widest text-khaki">Quick messages</p>
        <ul className="flex flex-wrap gap-2">
          {PIN_SUGGESTIONS.map((text) => (
            <li key={text}>
              <button
                type="button"
                onClick={() => setMessage(text)}
                className="cursor-pointer rounded-full border border-field-line px-3 py-1 text-cream hover:border-khaki focus-visible:outline-2 focus-visible:outline-cream"
              >
                {text}
              </button>
            </li>
          ))}
        </ul>
      </div>

      <fieldset>
        <legend className="mb-2 font-display text-sm uppercase tracking-widest text-khaki">Flag color</legend>
        <div className="flex flex-wrap gap-3">
          {PIN_COLORS.map((option) => (
            <label key={option.value} className="cursor-pointer">
              <input
                type="radio"
                name="pin-color"
                value={option.value}
                checked={color === option.value}
                onChange={() => setColor(option.value)}
                className="peer sr-only"
              />
              <span
                aria-hidden="true"
                style={{ backgroundColor: option.hex }}
                className="block h-10 w-10 rounded-full border-2 border-ink ring-offset-2 ring-offset-field peer-checked:ring-2 peer-checked:ring-cream peer-focus-visible:outline-2 peer-focus-visible:outline-offset-4 peer-focus-visible:outline-cream"
              />
              <span className="sr-only">{option.label}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="flex gap-3">
        <Button type="button" variant="secondary" onClick={onCancel} disabled={saving} className="py-3! text-xl!">
          Cancel
        </Button>
        <Button type="submit" disabled={saving} className="py-3! text-xl!">
          {saving ? 'Saving…' : 'Save Pin'}
        </Button>
      </div>
    </form>
  )
}
