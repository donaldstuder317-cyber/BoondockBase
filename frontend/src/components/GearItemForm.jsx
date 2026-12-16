import { useState } from 'react'
import flattenErrors from '../utils/flattenErrors'
import Button from './ui/Button'
import CategoryPills from './ui/CategoryPills'
import TextField from './ui/TextField'

function submitErrors(error, isEdit) {
  const status = error.response?.status
  if (status === 400) return flattenErrors(error.response.data)
  if (status === 404) return { form: 'This item no longer exists' }
  if (status === 429) return { form: "You're saving too fast — wait a minute and try again" }
  return { form: isEdit ? "Couldn't save item — try again" : "Couldn't add item — try again" }
}

export default function GearItemForm({ mode, initial, onSubmit, onCancel }) {
  const isEdit = mode === 'edit'

  // What the form started with, used to work out what the user changed.
  const [start] = useState(() => ({
    item_name: initial?.item_name ?? '',
    quantity: String(initial?.quantity ?? 1),
    category: initial?.category ?? 'water_food',
  }))
  const [form, setForm] = useState(start)
  const [nameTouched, setNameTouched] = useState(false)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const name = form.item_name.trim()
  const quantity = Number(form.quantity)
  const quantityOk = form.quantity.trim() !== '' && Number.isInteger(quantity) && quantity >= 1 && quantity <= 99
  const quantityMessage = quantity > 99 ? 'Quantity can be at most 99' : 'Quantity must be at least 1'

  const nameError = nameTouched && !name ? 'Enter a gear item name' : errors.item_name
  const quantityError = !quantityOk ? quantityMessage : errors.quantity

  const values = { item_name: name, quantity, category: form.category }
  const changes = Object.fromEntries(
    Object.entries(values).filter(([key, value]) =>
      key === 'quantity' ? value !== Number(start.quantity) : value !== start[key],
    ),
  )
  const dirty = Object.keys(changes).length > 0
  const canSubmit = Boolean(name) && quantityOk && (!isEdit || dirty) && !saving

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!canSubmit) return
    setErrors({})
    setSaving(true)
    try {
      await onSubmit(isEdit ? changes : values) // the parent closes the modal on success
    } catch (error) {
      setErrors(submitErrors(error, isEdit))
      setSaving(false) // the form stays open with everything the user typed
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      {(errors.form || errors.non_field_errors) && (
        <p role="alert" className="rounded-2xl border border-danger px-4 py-3 text-danger">
          {errors.form || errors.non_field_errors}
        </p>
      )}

      <TextField
        label="Item Name"
        name="item_name"
        required
        maxLength={100}
        placeholder="5-Gal Water Jerry Can"
        value={form.item_name}
        onChange={(event) => {
          setNameTouched(true)
          setForm((prev) => ({ ...prev, item_name: event.target.value }))
        }}
        onBlur={() => setNameTouched(true)}
        error={nameError}
      />
      <TextField
        label="Quantity"
        name="quantity"
        type="number"
        inputMode="numeric"
        min={1}
        max={99}
        step={1}
        required
        value={form.quantity}
        onChange={(event) => setForm((prev) => ({ ...prev, quantity: event.target.value }))}
        error={quantityError}
      />
      <CategoryPills
        value={form.category}
        onChange={(value) => setForm((prev) => ({ ...prev, category: value }))}
      />
      {errors.category && (
        <p role="alert" className="pl-1 text-sm text-danger">
          {errors.category}
        </p>
      )}

      <div className="flex gap-3 pt-2">
        <Button type="button" variant="secondary" onClick={onCancel} className="py-3! text-xl!">
          Cancel
        </Button>
        <Button type="submit" disabled={!canSubmit} className="py-3! text-xl!">
          {saving ? 'Saving…' : isEdit ? 'Save Changes' : 'Add Item'}
        </Button>
      </div>
    </form>
  )
}
