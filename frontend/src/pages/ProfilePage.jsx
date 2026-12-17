import { useCallback, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Button from '../components/ui/Button'
import TextField from '../components/ui/TextField'
import Toast from '../components/ui/Toast'
import VehicleClearancePills from '../components/ui/VehicleClearancePills'
import { useAuth } from '../context/authContext'
import flattenErrors from '../utils/flattenErrors'

const FIELDS = ['display_name', 'username', 'email', 'default_vehicle_clearance']

const formFromUser = (user) => Object.fromEntries(FIELDS.map((field) => [field, user[field] ?? '']))

export default function ProfilePage() {
  const { user, updateProfile, logout } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState(() => formFromUser(user))
  const [currentPassword, setCurrentPassword] = useState('')
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [toast, setToast] = useState('')
  const clearToast = useCallback(() => setToast(''), [])

  if (!user) return null

  // Only send fields the user actually changed (a true PATCH).
  const changes = Object.fromEntries(
    FIELDS.filter((field) => form[field] !== user[field]).map((field) => [field, form[field]]),
  )
  const dirty = Object.keys(changes).length > 0
  // Username and email are login identifiers, so changing either asks for the current password.
  const needsPassword = 'username' in changes || 'email' in changes

  const handleChange = (event) => {
    setForm((prev) => ({ ...prev, [event.target.name]: event.target.value }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!dirty) return
    if (needsPassword && !currentPassword) {
      setErrors({ current_password: 'Enter your current password to change your username or email' })
      return
    }
    setErrors({})
    setSaving(true)
    try {
      const updated = await updateProfile(
        needsPassword ? { ...changes, current_password: currentPassword } : changes,
      )
      setCurrentPassword('')
      setForm(formFromUser(updated)) // show what the server actually saved (e.g. lowercased email)
      setToast('Profile updated')
    } catch (error) {
      if (error.response?.status === 400) {
        setErrors(flattenErrors(error.response.data))
      } else {
        setErrors({ form: "Couldn't update profile — try again" }) // edits stay in the inputs
      }
    } finally {
      setSaving(false)
    }
  }

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <div className="mx-auto w-full max-w-md space-y-6">
        <Link to="/basecamps" className="text-khaki underline hover:text-cream">
          ← My Basecamps
        </Link>

        <section
          aria-label="Profile summary"
          className="flex flex-col items-center rounded-3xl border border-field-line bg-field/60 p-6 text-center"
        >
          <svg
            viewBox="0 0 64 64"
            className="h-16 w-16 text-khaki"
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
          <h1 className="mt-3 font-display text-3xl font-semibold uppercase tracking-wide text-cream">
            {user.display_name || user.username}
          </h1>
          <p className="text-khaki">@{user.username}</p>
          <ul className="mt-4 flex gap-3">
            <li className="rounded-full border border-field-line px-4 py-1 font-display uppercase tracking-wide text-cream">
              {user.basecamp_count} Basecamps
            </li>
            <li className="rounded-full border border-field-line px-4 py-1 font-display uppercase tracking-wide text-cream">
              {user.gear_item_count} Gear Items
            </li>
          </ul>
        </section>

        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          {errors.form && (
            <p role="alert" className="rounded-2xl border border-danger px-4 py-3 text-danger">
              {errors.form}
            </p>
          )}

          <TextField
            label="Name"
            name="display_name"
            autoComplete="name"
            value={form.display_name}
            onChange={handleChange}
            error={errors.display_name}
          />
          <TextField
            label="Username"
            name="username"
            autoComplete="username"
            required
            value={form.username}
            onChange={handleChange}
            error={errors.username}
          />
          <TextField
            label="Email"
            name="email"
            type="email"
            autoComplete="email"
            required
            value={form.email}
            onChange={handleChange}
            error={errors.email}
          />

          {needsPassword && (
            <TextField
              label="Current password"
              name="current_password"
              type="password"
              autoComplete="current-password"
              required
              value={currentPassword}
              onChange={(event) => setCurrentPassword(event.target.value)}
              error={errors.current_password}
            />
          )}

          <VehicleClearancePills
            value={form.default_vehicle_clearance}
            onChange={(value) => setForm((prev) => ({ ...prev, default_vehicle_clearance: value }))}
          />
          {errors.default_vehicle_clearance && (
            <p role="alert" className="pl-1 text-sm text-danger">
              {errors.default_vehicle_clearance}
            </p>
          )}

          <Button type="submit" disabled={!dirty || saving} className="mt-2">
            {saving ? 'Saving…' : 'Update Profile'}
          </Button>
        </form>

        <Button type="button" variant="danger" onClick={handleLogout}>
          Log Out
        </Button>
      </div>

      <Toast message={toast} onDone={clearToast} />
    </main>
  )
}
