import axios from 'axios'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import api from '../api/client'
import LandDisclaimer from '../components/LandDisclaimer'
import LandStatusBadge from '../components/LandStatusBadge'
import Button from '../components/ui/Button'
import SignalSelector from '../components/ui/SignalSelector'
import TextArea from '../components/ui/TextArea'
import TextField from '../components/ui/TextField'
import VehicleClearancePills from '../components/ui/VehicleClearancePills'
import { useAuth } from '../context/authContext'
import flattenErrors from '../utils/flattenErrors'

export default function BasecampFormPage() {
  const { user, refreshUser } = useAuth()
  const navigate = useNavigate()

  const [form, setForm] = useState({
    name: '',
    location_query: '',
    vehicle_clearance: user.default_vehicle_clearance, // pre-selected from the profile
    cell_signal: 0,
    notes: '',
  })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  // The location lookup runs when the field is left or Enter is pressed (not on every keystroke):
  // Nominatim's usage policy forbids search-as-you-type, and the server caches repeat lookups.
  const query = form.location_query.trim()
  const [lookupQuery, setLookupQuery] = useState('')
  const [lookup, setLookup] = useState({ query: '', result: null, error: '' })

  useEffect(() => {
    if (!lookupQuery) return undefined
    const controller = new AbortController()
    api
      .get('/scout/locate/', { params: { q: lookupQuery }, signal: controller.signal })
      .then(({ data }) => setLookup({ query: lookupQuery, result: data, error: '' }))
      .catch((error) => {
        if (axios.isCancel(error)) return
        setLookup({
          query: lookupQuery,
          result: null,
          error:
            error.response?.status === 404
              ? "Couldn't locate that ZIP or place — try another"
              : 'Location lookup is unavailable right now — try again',
        })
      })
    return () => controller.abort()
  }, [lookupQuery])

  const resolved = lookup.query === query // the result on screen matches the text in the box
  const verified = resolved ? lookup.result : null
  const lookupError = resolved ? lookup.error : ''
  const checking = query !== '' && lookupQuery === query && !resolved
  const needsCheck = query !== '' && lookupQuery !== query

  const checkLocation = () => setLookupQuery(query)

  const handleChange = (event) => {
    setForm((prev) => ({ ...prev, [event.target.name]: event.target.value }))
  }

  const handleLocationKeyDown = (event) => {
    if (event.key === 'Enter') {
      event.preventDefault() // Enter checks the location instead of submitting half a form
      checkLocation()
    }
  }

  const handleSubmit = async (event) => {
    event.preventDefault()

    const missing = {}
    if (!form.name.trim()) missing.name = 'Required field'
    if (!query) missing.location_query = 'Required field'
    if (Object.keys(missing).length > 0) {
      setErrors(missing) // everything the user typed stays in place
      return
    }

    setErrors({})
    setSaving(true)
    const payload = {
      name: form.name.trim(),
      location_query: query,
      vehicle_clearance: form.vehicle_clearance,
      cell_signal: form.cell_signal,
      notes: form.notes.trim(),
    }
    if (verified) {
      payload.latitude = verified.latitude // the point the user actually saw verified
      payload.longitude = verified.longitude
    }

    try {
      const { data } = await api.post('/basecamps/', payload)
      await refreshUser() // keeps the profile's basecamp count correct
      navigate(`/basecamps/${data.id}`, { replace: true, state: { toast: 'Basecamp saved' } })
    } catch (error) {
      const status = error.response?.status
      if (status === 400) {
        setErrors(flattenErrors(error.response.data))
      } else if (status === 503) {
        setErrors({ form: error.response.data.detail })
      } else {
        setErrors({ form: "Couldn't save basecamp — try again" }) // form data is preserved
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <div className="mx-auto w-full max-w-md">
        <header className="flex items-center gap-4">
          <Link
            to="/basecamps"
            aria-label="Back to My Basecamps"
            className="text-3xl text-khaki hover:text-cream"
          >
            ←
          </Link>
          <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-khaki">
            Add Basecamp
          </h1>
        </header>

        <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-5">
          {errors.form && (
            <p role="alert" className="rounded-2xl border border-danger px-4 py-3 text-danger">
              {errors.form}
            </p>
          )}

          <TextField
            label="Site Name"
            name="name"
            required
            maxLength={100}
            value={form.name}
            onChange={handleChange}
            error={errors.name}
          />

          <div>
            <TextField
              label="Location / ZIP"
              name="location_query"
              required
              maxLength={200}
              placeholder="Flagstaff, AZ · 86001 · 35.2, -111.6"
              value={form.location_query}
              onChange={handleChange}
              onBlur={checkLocation}
              onKeyDown={handleLocationKeyDown}
              error={errors.location_query}
            />
            <div aria-live="polite" className="min-h-16 space-y-2 px-4 pt-2">
              {needsCheck && (
                <p className="text-sm text-khaki">Press Enter or tab out to check this location</p>
              )}
              {checking && <p className="text-khaki">Checking location…</p>}
              {verified && (
                <>
                  <p className="text-cream">
                    {verified.latitude.toFixed(4)}, {verified.longitude.toFixed(4)} ·{' '}
                    {verified.elevation_ft != null
                      ? `${verified.elevation_ft.toLocaleString()} ft`
                      : 'elevation unavailable'}
                  </p>
                  <LandStatusBadge status={verified.land_status} />
                  {verified.land_unit_name && (
                    <p className="text-sm text-khaki">{verified.land_unit_name}</p>
                  )}
                  <LandDisclaimer />
                </>
              )}
              {lookupError && (
                <p role="alert" className="text-danger">
                  {lookupError}
                </p>
              )}
            </div>
          </div>

          <VehicleClearancePills
            legend="Vehicle Clearance"
            value={form.vehicle_clearance}
            onChange={(value) => setForm((prev) => ({ ...prev, vehicle_clearance: value }))}
          />

          <SignalSelector
            value={form.cell_signal}
            onChange={(value) => setForm((prev) => ({ ...prev, cell_signal: value }))}
          />

          <TextArea
            label="Site Notes"
            name="notes"
            placeholder="Road conditions, pad size, nearest water…"
            value={form.notes}
            onChange={handleChange}
            error={errors.notes}
          />

          <Button type="submit" disabled={saving} className="mt-2">
            {saving ? 'Saving…' : 'Save Basecamp'}
          </Button>

          <p className="text-center">
            <Link to="/basecamps" className="text-khaki underline hover:text-cream">
              Cancel
            </Link>
          </p>
        </form>
      </div>
    </main>
  )
}
