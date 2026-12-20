import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AuthLayout from '../components/AuthLayout'
import Button from '../components/ui/Button'
import TextField from '../components/ui/TextField'
import VehicleClearancePills from '../components/ui/VehicleClearancePills'
import { useAuth } from '../context/authContext'
import flattenErrors from '../utils/flattenErrors'

const INITIAL_FORM = {
  username: '',
  display_name: '',
  email: '',
  password: '',
  password_confirm: '',
  default_vehicle_clearance: 'tent',
}

export default function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState(INITIAL_FORM)
  const [errors, setErrors] = useState({})
  const [submitting, setSubmitting] = useState(false)

  const handleChange = (event) => {
    setForm((prev) => ({ ...prev, [event.target.name]: event.target.value }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setErrors({})

    if (form.password !== form.password_confirm) {
      setErrors({ password_confirm: 'Passwords do not match' })
      return
    }

    setSubmitting(true)
    try {
      await register(form)
      navigate('/basecamps', { replace: true })
    } catch (error) {
      if (error.response?.status === 400) {
        setErrors(flattenErrors(error.response.data))
      } else {
        setErrors({ form: "Couldn't create account — try again" })
      }
    } finally {
      setSubmitting(false) // form values are kept so the user never retypes
    }
  }

  return (
    <AuthLayout title="Create Account">
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {(errors.form || errors.non_field_errors || errors.detail) && (
          <p role="alert" className="rounded-2xl border border-danger px-4 py-3 text-danger">
            {errors.form || errors.non_field_errors || errors.detail}
          </p>
        )}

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
          label="Name (optional)"
          name="display_name"
          autoComplete="name"
          maxLength={60}
          value={form.display_name}
          onChange={handleChange}
          error={errors.display_name}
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
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          value={form.password}
          onChange={handleChange}
          error={errors.password}
        />
        <TextField
          label="Confirm Password"
          name="password_confirm"
          type="password"
          autoComplete="new-password"
          required
          value={form.password_confirm}
          onChange={handleChange}
          error={errors.password_confirm}
        />

        <VehicleClearancePills
          value={form.default_vehicle_clearance}
          onChange={(value) => setForm((prev) => ({ ...prev, default_vehicle_clearance: value }))}
        />
        {errors.default_vehicle_clearance && (
          <p role="alert" className="pl-1 text-sm text-danger">
            {errors.default_vehicle_clearance}
          </p>
        )}

        <Button type="submit" disabled={submitting} className="mt-2">
          {submitting ? 'Creating…' : 'Create Account'}
        </Button>

        <p className="text-center text-khaki">
          Already have an account?{' '}
          <Link to="/login" className="underline hover:text-cream">
            Sign In
          </Link>
        </p>
      </form>
    </AuthLayout>
  )
}
