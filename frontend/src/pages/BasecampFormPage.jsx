import axios from 'axios'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import api from '../api/client'
import ConfirmDeleteModal from '../components/ConfirmDeleteModal'
import LandDisclaimer from '../components/LandDisclaimer'
import LandStatusBadge from '../components/LandStatusBadge'
import Button from '../components/ui/Button'
import SignalSelector from '../components/ui/SignalSelector'
import TextArea from '../components/ui/TextArea'
import TextField from '../components/ui/TextField'
import VehicleClearancePills from '../components/ui/VehicleClearancePills'
import { useAuth } from '../context/authContext'
import flattenErrors from '../utils/flattenErrors'

const NAME_REQUIRED_CREATE = 'Required field'
const NAME_REQUIRED_EDIT = 'Site name is required'

function lookupErrorMessage(error) {
  const status = error.response?.status
  if (status === 404) return "Couldn't locate that ZIP or place — try another"
  if (status === 429) return 'Too many lookups — wait a minute and try again'
  return 'Location lookup is unavailable right now — try again'
}

function saveErrors(error, isEdit) {
  const status = error.response?.status
  if (status === 400) return flattenErrors(error.response.data)
  if (status === 404 && isEdit) return { form: 'This basecamp no longer exists' }
  if (status === 429) return { form: "You're saving too fast — wait a minute and try again" }
  if (status === 503 && error.response.data?.detail) return { form: error.response.data.detail }
  return {
    form: isEdit ? "Couldn't save changes — try again" : "Couldn't save basecamp — try again",
  }
}

function BasecampForm({ basecamp }) {
  const isEdit = Boolean(basecamp)
  const { user, refreshUser } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()


  // Captured once: what the form started with, used to work out what the user changed.
  const [initial] = useState(() =>
    isEdit
      ? {
          name: basecamp.name,
          location_query: basecamp.location_query,
          vehicle_clearance: basecamp.vehicle_clearance,
          cell_signal: basecamp.cell_signal,
          notes: basecamp.notes,
        }
      : {
          name: location.state?.prefill?.name ?? '',
          location_query: location.state?.prefill?.location_query ?? '',
          vehicle_clearance: user.default_vehicle_clearance, // pre-selected from the profile
          cell_signal: 0,
          notes: '',
        },
  )
  const [form, setForm] = useState(initial)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  // Delete confirmation
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const [pinCleanup, setPinCleanup] = useState(0) // map pins that will be deleted along with this basecamp

  // The location lookup runs when the field is left or Enter is pressed (never per keystroke):
  // Nominatim's usage policy forbids search-as-you-type, and the server caches repeat lookups.
  // In edit mode the saved point is already "verified", so nothing is fetched until it changes.
  
  const query = form.location_query.trim()
  const [lookupQuery, setLookupQuery] = useState(initial.location_query)
  const [lookup, setLookup] = useState(() => ({
    query: isEdit ? initial.location_query : '',
    result: isEdit
      ? {
          latitude: Number(basecamp.latitude),
          longitude: Number(basecamp.longitude),
          elevation_ft: basecamp.elevation_ft,
          land_status: basecamp.land_status,
          land_unit_name: null,
        }
      : null,
    error: '',
  }))

  useEffect(() => {
    if (!lookupQuery || lookup.query === lookupQuery) return undefined
    const controller = new AbortController()
    api
      .get('/scout/locate/', { params: { q: lookupQuery }, signal: controller.signal })
      .then(({ data }) => setLookup({ query: lookupQuery, result: data, error: '' }))
      .catch((error) => {
        if (axios.isCancel(error)) return
        setLookup({ query: lookupQuery, result: null, error: lookupErrorMessage(error) })
      })
    return () => controller.abort()
  }, [lookupQuery, lookup.query])

  const resolved = lookup.query === query // the result on screen matches the text in the box
  const verified = resolved ? lookup.result : null
  const lookupError = resolved ? lookup.error : ''
  const checking = query !== '' && lookupQuery === query && !resolved
  const needsCheck = query !== '' && lookupQuery !== query

  const checkLocation = () => {
    if (lookup.error && lookup.query === query) {
      setLookup({ query: '', result: null, error: '' }) // lets a failed lookup be retried
    }
    setLookupQuery(query)
  }

  // Only what changed is sent on edit (a true PATCH).
  const changes = {}
  if (form.name.trim() !== initial.name) changes.name = form.name.trim()
  if (query !== initial.location_query) {
    changes.location_query = query
    if (verified) {
      changes.latitude = verified.latitude // the point the user actually saw verified
      changes.longitude = verified.longitude
    }
  }
  if (form.vehicle_clearance !== initial.vehicle_clearance) changes.vehicle_clearance = form.vehicle_clearance
  if (form.cell_signal !== initial.cell_signal) changes.cell_signal = form.cell_signal
  if (form.notes.trim() !== initial.notes.trim()) changes.notes = form.notes.trim()
  const dirty = Object.keys(changes).length > 0

  const nameEmpty = form.name.trim() === ''
  const nameError = isEdit && nameEmpty ? NAME_REQUIRED_EDIT : errors.name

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
    if (isEdit && !dirty) return

    const missing = {}
    if (nameEmpty) missing.name = isEdit ? NAME_REQUIRED_EDIT : NAME_REQUIRED_CREATE
    if (!query) missing.location_query = 'Required field'
    if (Object.keys(missing).length > 0) {
      setErrors(missing) // everything the user typed stays in place
      return
    }

    setErrors({})
    setSaving(true)
    try {
      if (isEdit) {
        await api.patch(`/basecamps/${basecamp.id}/`, changes)
        navigate(`/basecamps/${basecamp.id}`, { replace: true, state: { toast: 'Basecamp updated' } })
      } else {
        const payload = {
          name: form.name.trim(),
          location_query: query,
          vehicle_clearance: form.vehicle_clearance,
          cell_signal: form.cell_signal,
          notes: form.notes.trim(),
        }
        if (verified) {
          payload.latitude = verified.latitude
          payload.longitude = verified.longitude
        }
        const { data } = await api.post('/basecamps/', payload)
        await refreshUser() // keeps the profile's basecamp count correct
        navigate(`/basecamps/${data.id}`, { replace: true, state: { toast: 'Basecamp saved' } })
      }
    } catch (error) {
      setErrors(saveErrors(error, isEdit))
    } finally {
      setSaving(false)
    }
  }

  const openDelete = async () => {
    setPinCleanup(0)
    setConfirmOpen(true)
    try {
      const { data } = await api.get(`/basecamps/${basecamp.id}/pin-cleanup/`)
      setPinCleanup(data.count)
    } catch {
      // No count: the dialog still works.
    }
  }

  const handleDelete = async () => {
    setDeleting(true)
    setDeleteError('')
    try {
      await api.delete(`/basecamps/${basecamp.id}/`)
      await refreshUser()
      navigate('/basecamps', { replace: true, state: { toast: 'Basecamp deleted' } })
    } catch (error) {
      if (error.response?.status === 404) {
        navigate('/basecamps', { replace: true, state: { toast: 'Basecamp not found' } })
        return
      }
      setDeleteError(
        error.response?.status === 429
          ? 'Too many changes — wait a minute and try again'
          : "Couldn't delete basecamp — try again",
      )
      setDeleting(false)
    }
  }

  const backTo = isEdit ? `/basecamps/${basecamp.id}` : '/basecamps'

  return (
    <main className="topo-bg min-h-screen px-6 py-10">
      <div className="mx-auto w-full max-w-md">
        <header className="flex items-center gap-4">
          <Link to={backTo} aria-label="Back" className="text-3xl text-khaki hover:text-cream">
            ←
          </Link>
          <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-khaki">
            {isEdit ? 'Edit Basecamp' : 'Add Basecamp'}
          </h1>
        </header>

        <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-5">
          {(errors.form || errors.non_field_errors) && (
            <p role="alert" className="rounded-2xl border border-danger px-4 py-3 text-danger">
              {errors.form || errors.non_field_errors}
            </p>
          )}

          <TextField
            label="Site Name"
            name="name"
            required
            maxLength={100}
            value={form.name}
            onChange={handleChange}
            error={nameError}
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
              {isEdit && !needsCheck && !checking && (
                <p className="text-sm text-khaki">
                  Changing the location re-checks elevation and land status when you save.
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
            maxLength={2000}
            placeholder="Road conditions, pad size, nearest water…"
            value={form.notes}
            onChange={handleChange}
            error={errors.notes}
          />

          <Button
            type="submit"
            disabled={saving || (isEdit && (!dirty || nameEmpty))}
            className="mt-2"
          >
            {saving ? 'Saving…' : isEdit ? 'Save Changes' : 'Save Basecamp'}
          </Button>

          <p className="text-center">
            <Link to={backTo} className="text-khaki underline hover:text-cream">
              Cancel
            </Link>
          </p>
        </form>

        {isEdit && (
          <div className="mt-8">
            <Button type="button" variant="danger" onClick={openDelete}>
              Delete Basecamp
            </Button>
          </div>
        )}
      </div>

      {isEdit && (
        <ConfirmDeleteModal
          open={confirmOpen}
          title="Delete basecamp?"
          message={
            pinCleanup > 0
              ? `Delete this basecamp and its gear loadout? ${pinCleanup} of your map ${
                  pinCleanup === 1 ? 'pin' : 'pins'
                } within 10 miles will be deleted too (pins that are also within 10 miles of another basecamp are kept).`
              : 'Delete this basecamp and its gear loadout?'
          }
          confirmLabel="Delete"
          busy={deleting}
          error={deleteError}
          onConfirm={handleDelete}
          onCancel={() => {
            setConfirmOpen(false)
            setDeleteError('')
          }}
        />
      )}
    </main>
  )
}

export default function BasecampFormPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [loaded, setLoaded] = useState({ id: null, basecamp: null, failed: false })

  useEffect(() => {
    if (!id) return undefined
    const controller = new AbortController()
    api
      .get(`/basecamps/${id}/`, { signal: controller.signal })
      .then(({ data }) => setLoaded({ id, basecamp: data, failed: false }))
      .catch((error) => {
        if (axios.isCancel(error)) return
        if (error.response?.status === 404) {
          navigate('/basecamps', { replace: true, state: { toast: 'Basecamp not found' } })
        } else {
          setLoaded({ id, basecamp: null, failed: true })
        }
      })
    return () => controller.abort()
  }, [id, navigate])

  if (!id) return <BasecampForm />
  if (loaded.id !== id) {
    return <main className="topo-bg min-h-screen p-10 text-center text-khaki">Loading…</main>
  }
  if (loaded.failed) {
    return (
      <main className="topo-bg min-h-screen space-y-4 px-6 py-10 text-center">
        <p className="text-lg text-danger">Couldn't load this basecamp — try again</p>
        <Button type="button" onClick={() => window.location.reload()}>
          Reload
        </Button>
      </main>
    )
  }
  return <BasecampForm key={id} basecamp={loaded.basecamp} />
}
