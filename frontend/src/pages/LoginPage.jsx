import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AuthLayout from '../components/AuthLayout'
import Button from '../components/ui/Button'
import TextField from '../components/ui/TextField'
import { useAuth } from '../context/authContext'

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const passwordRef = useRef(null)
  const [form, setForm] = useState({ identifier: '', password: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const canSubmit = form.identifier.trim() !== '' && form.password !== '' && !submitting

  const handleChange = (event) => {
    setForm((prev) => ({ ...prev, [event.target.name]: event.target.value }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!canSubmit) return
    setError('')
    setSubmitting(true)
    try {
      await login(form.identifier.trim(), form.password)
      navigate('/basecamps', { replace: true })
    } catch (err) {
      if (err.response?.status === 401) {
        setError('Invalid email or password')
        setForm((prev) => ({ ...prev, password: '' })) // email stays, password clears
        passwordRef.current?.focus()
      } else {
        setError("Couldn't sign in — try again")
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout>
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {error && (
          <p role="alert" className="rounded-2xl border border-danger px-4 py-3 text-danger">
            {error}
          </p>
        )}

        <TextField
          label="Email or Username"
          name="identifier"
          autoComplete="username"
          autoCapitalize="none"
          required
          value={form.identifier}
          onChange={handleChange}
        />
        <TextField
          ref={passwordRef}
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          value={form.password}
          onChange={handleChange}
        />

        <Button type="submit" disabled={!canSubmit} className="mt-2">
          {submitting ? 'Signing in…' : 'Sign In'}
        </Button>

        <p className="text-center text-khaki">
          <Link to="/register" className="underline hover:text-cream">
            Create Account
          </Link>
        </p>
      </form>
    </AuthLayout>
  )
}
