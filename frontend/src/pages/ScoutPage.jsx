import axios from 'axios'
import { List, MapPin, Search, Tent } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import api from '../api/client'
import ConfirmDeleteModal from '../components/ConfirmDeleteModal'
import LandStatusBadge from '../components/LandStatusBadge'
import PinCard from '../components/PinCard'
import PinForm from '../components/PinForm'
import { Shell } from '../components/SitePreviewCard'
import SitePreviewCard from '../components/SitePreviewCard'
import TopoMap from '../components/TopoMap'
import Modal from '../components/ui/Modal'
import Toast from '../components/ui/Toast'
import { useAuth } from '../context/authContext'
import usePins from '../hooks/usePins'
import flattenErrors from '../utils/flattenErrors'
import { distanceMeters } from '../utils/geo'
import { loadLastSearch, saveLastSearch } from '../utils/lastSearch'

const SAVED_RADIUS_M = 50 // a basecamp this close to a site counts as "already saved"
const US_VIEW = { center: [39.5, -98.35], zoom: 4 }

const viewFor = (data, key) =>
  data
    ? { center: [data.center.latitude, data.center.longitude], zoom: 10, key }
    : { ...US_VIEW, key }

function searchErrorMessage(error) {
  const status = error.response?.status
  if (status === 404 || status === 503) return error.response.data?.detail ?? 'Map service busy — try again in a moment'
  if (status === 429) return 'Too many searches — wait a minute and try again'
  if (status === 400) return 'Enter a town, ZIP code or place to search'
  return "Couldn't reach the map service — try again"
}

export default function ScoutPage() {
  const navigate = useNavigate()
  const { user, refreshUser } = useAuth()

  const [restored] = useState(() => loadLastSearch(user?.id)) // the last search from the past 12 hours, if any
  const [query, setQuery] = useState(restored?.query ?? '')
  const [result, setResult] = useState(restored?.data ?? null)
  const [loading, setLoading] = useState(false)
  const [banner, setBanner] = useState(null) // { kind: 'info' | 'error', text }
  const [view, setView] = useState(() => viewFor(restored?.data, 0))
  const [selected, setSelected] = useState(null) // { type: 'site', id } | { type: 'point', lat, lng, ... }
  const [listOpen, setListOpen] = useState(false)
  const [saves, setSaves] = useState({}) // site id -> { state: 'saving' | 'saved' | 'error', basecampId, message }
  const [basecamps, setBasecamps] = useState([]) // my saved basecamps, to recognise saved sites
  const [toast, setToast] = useState('')
  const clearToast = useCallback(() => setToast(''), [])
  const pinStore = usePins()
  const [pinDraft, setPinDraft] = useState(null) // { mode: 'create', lat, lng } | { mode: 'edit', pin }
  const [pinDelete, setPinDelete] = useState(null) // the pin waiting for delete confirmation
  const [pinBusy, setPinBusy] = useState(false)
  const [pinError, setPinError] = useState('')

  const [suggestions, setSuggestions] = useState([]) // place matches for the text being typed
  const [activeSuggestion, setActiveSuggestion] = useState(-1)
  const skipSuggest = useRef(restored?.query?.trim() ?? '') // text that was set by the page itself, not typed: no suggestions for it
  const controllers = useRef({ search: null, point: null, suggest: null })
  const viewKey = useRef(0)

  // Load my basecamps once. If this fails nothing breaks: the server still refuses duplicates (409).
  useEffect(() => {
    const controller = new AbortController()
    api
      .get('/basecamps/', { signal: controller.signal })
      .then(({ data }) => setBasecamps(data))
      .catch(() => {})
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const current = controllers.current
    return () => {
      current.search?.abort()
      current.point?.abort()
      current.suggest?.abort()
    }
  }, [])

  // Type-ahead: after a short pause in typing, ask for place matches.
  useEffect(() => {
    const text = query.trim()
    if (skipSuggest.current === text) return undefined
    controllers.current.suggest?.abort()
    if (text.length < 3) return undefined
    const controller = new AbortController()
    controllers.current.suggest = controller
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get('/scout/suggest/', { params: { q: text }, signal: controller.signal })
        setSuggestions(data.results ?? [])
        setActiveSuggestion(-1)
      } catch {
        // Suggestions are a convenience: if they fail, pressing Enter still searches.
        if (!controller.signal.aborted) setSuggestions([])
      }
    }, 400)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  const flyTo = (center, zoom) => {
    viewKey.current += 1
    setView({ center, zoom, key: viewKey.current })
  }

  const runSearch = async (event) => {
    event.preventDefault()
    if (activeSuggestion >= 0 && suggestions[activeSuggestion]) {
      pickSuggestion(suggestions[activeSuggestion])
      return
    }
    searchFor(query.trim())
  }

  // Choosing a suggestion searches its exact coordinates, so no second geocoding lookup is needed.
  const pickSuggestion = (suggestion) => {
    skipSuggest.current = suggestion.label.trim()
    setQuery(suggestion.label)
    closeSuggestions()
    searchFor(`${suggestion.latitude}, ${suggestion.longitude}`, suggestion.label)
  }

  const closeSuggestions = () => {
    controllers.current.suggest?.abort()
    setSuggestions([])
    setActiveSuggestion(-1)
  }

  const onSearchKeyDown = (event) => {
    if (event.key === 'Escape') {
      closeSuggestions()
    } else if (event.key === 'ArrowDown' && suggestions.length > 0) {
      event.preventDefault()
      setActiveSuggestion((i) => (i + 1) % suggestions.length)
    } else if (event.key === 'ArrowUp' && suggestions.length > 0) {
      event.preventDefault()
      setActiveSuggestion((i) => (i <= 0 ? suggestions.length - 1 : i - 1))
    }
  }

  const searchFor = async (q, savedAs = q) => {
    if (!q) return
    skipSuggest.current = q
    closeSuggestions()
    controllers.current.search?.abort()
    const controller = new AbortController()
    controllers.current.search = controller

    setLoading(true)
    setBanner(null)
    setSelected(null)
    setListOpen(false)
    try {
      const { data } = await api.get('/scout/discover/', { params: { q }, signal: controller.signal })
      setResult(data)
      saveLastSearch(user?.id, savedAs, data)
      flyTo([data.center.latitude, data.center.longitude], 10)
      if (data.sites.length === 0) {
        setBanner({
          kind: 'info',
          text: 'No mapped dispersed sites within 25 miles — tap the map to check any coordinate',
        })
      } else if (data.stale) {
        setBanner({ kind: 'info', text: 'Map service is busy — showing results from earlier' })
      }
    } catch (error) {
      if (axios.isCancel(error)) return
      setBanner({ kind: 'error', text: searchErrorMessage(error) }) // earlier results stay on the map
    } finally {
      if (controllers.current.search === controller) setLoading(false)
    }
  }

  const sites = result?.sites ?? []
  const selectedSite = selected?.type === 'site' ? sites.find((s) => s.id === selected.id) : null

  const selectSite = (site) => {
    controllers.current.point?.abort()
    setSelected({ type: 'site', id: site.id })
    setListOpen(false)
    flyTo([site.latitude, site.longitude], 12)
  }

  // Tapping empty map checks that exact spot.
  const inspectPoint = async ({ lat, lng }) => {
    if (loading) return
    controllers.current.point?.abort()
    const controller = new AbortController()
    controllers.current.point = controller
    const point = { type: 'point', lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) }

    setListOpen(false)
    setSelected({ ...point, loading: true, info: null, message: '' })
    try {
      const { data } = await api.get('/scout/inspect/', {
        params: { lat: point.lat, lon: point.lng },
        signal: controller.signal,
      })
      setSelected({ ...point, loading: false, info: data, message: '' })
    } catch (error) {
      if (axios.isCancel(error)) return
      const message =
        error.response?.status === 429
          ? 'Too many checks — wait a minute and try again'
          : "Couldn't check that spot — try again"
      setSelected({ ...point, loading: false, info: null, message })
    }
  }

  // Which of my basecamps is this site? (same OpenStreetMap id, or saved by hand within 50 m)
  const savedIdFor = (site) => {
    const local = saves[site.id]
    if (local?.state === 'saved') return local.basecampId ?? true
    const match = basecamps.find(
      (b) =>
        b.osm_id === site.id ||
        distanceMeters(b.latitude, b.longitude, site.latitude, site.longitude) <= SAVED_RADIUS_M,
    )
    return match ? match.id : null
  }

  // Sites I already saved are drawn as basecamp markers instead of search circles.
  const pins = sites
    .filter((site) => !savedIdFor(site))
    .map((s) => ({ id: s.id, name: s.name, lat: s.latitude, lng: s.longitude, status: s.land_status }))

  // Every saved basecamp keeps its own marker until it is deleted.
  const basecampMarkers = basecamps
    .map((b) => ({ id: b.id, name: b.name, lat: Number(b.latitude), lng: Number(b.longitude) }))
    .filter((b) => Number.isFinite(b.lat) && Number.isFinite(b.lng))
  const selectedBasecamp = selected?.type === 'basecamp' ? basecamps.find((b) => b.id === selected.id) : null

  const selectBasecamp = (camp) => {
    controllers.current.point?.abort()
    setListOpen(false)
    setSelected({ type: 'basecamp', id: camp.id })
  }

  const saveSite = async (site) => {
    setSaves((prev) => ({ ...prev, [site.id]: { state: 'saving' } }))
    try {
      const { data } = await api.post('/basecamps/', {
        name: site.name,
        location_query: site.name,
        latitude: site.latitude,
        longitude: site.longitude,
        osm_id: site.id,
      })
      setBasecamps((prev) => [data, ...prev])
      setSaves((prev) => ({ ...prev, [site.id]: { state: 'saved', basecampId: data.id } }))
      setToast('Basecamp saved')
      refreshUser() // keeps the profile's basecamp count in step
    } catch (error) {
      const status = error.response?.status
      if (status === 409) {
        // Already saved (another tab, or earlier): that is the state we want to show.
        const existing = Number(error.response.data?.existing_id)
        setSaves((prev) => ({
          ...prev,
          [site.id]: { state: 'saved', basecampId: Number.isFinite(existing) ? existing : null },
        }))
        return
      }
      let message = "Couldn't save basecamp — try again"
      if (status === 400) message = Object.values(flattenErrors(error.response.data))[0] ?? message
      if (status === 429) message = "You're saving too fast — wait a minute and try again"
      setSaves((prev) => ({ ...prev, [site.id]: { state: 'error', message } }))
    }
  }

  const addPointAsBasecamp = () => {
    navigate('/basecamps/new', {
      state: { prefill: { name: '', location_query: `${selected.lat.toFixed(5)}, ${selected.lng.toFixed(5)}` } },
    })
  }

  const flags = pinStore.pins.map((pin) => ({
    id: pin.id,
    lat: pin.latitude,
    lng: pin.longitude,
    color: pin.color,
    message: pin.message,
  }))
  const selectedPin = selected?.type === 'pin' ? pinStore.pins.find((pin) => pin.id === selected.id) : null

  const selectFlag = (flag) => {
    controllers.current.point?.abort()
    setListOpen(false)
    setSelected({ type: 'pin', id: flag.id })
  }

  // Throws on failure: PinForm shows the message and keeps what the user typed.
  const savePin = async (values) => {
    if (pinDraft.mode === 'edit') {
      await pinStore.updatePin(pinDraft.pin.id, values)
      setToast('Pin updated')
    } else {
      const created = await pinStore.createPin({ ...values, latitude: pinDraft.lat, longitude: pinDraft.lng })
      setSelected({ type: 'pin', id: created.id })
      setToast('Pin dropped')
      refreshUser() // keeps the profile's pin count in step
    }
    setPinDraft(null)
  }

  const confirmDeletePin = async () => {
    setPinBusy(true)
    setPinError('')
    try {
      await pinStore.removePin(pinDelete.id)
      setPinDelete(null)
      setSelected(null)
      setToast('Pin deleted')
      refreshUser()
    } catch (error) {
      if (error.response?.status === 404) {
        setPinDelete(null) // already gone (another tab): nothing left to do
        setSelected(null)
      } else {
        setPinError("Couldn't delete the pin — try again")
      }
    } finally {
      setPinBusy(false)
    }
  }

  const picked =
    selected?.type === 'point' ? { lat: selected.lat, lng: selected.lng, status: selected.info?.land_status } : null

  return (
    <main className="flex h-[calc(100dvh-5rem)] flex-col bg-ink">
      <header className="relative z-30 border-b border-field-line px-4 py-3">
        <form
          role="search"
          onSubmit={runSearch}
          className="relative mx-auto flex max-w-md items-center gap-2 rounded-full border border-field-line bg-field px-4 focus-within:ring-2 focus-within:ring-olive"
        >
          <Search aria-hidden="true" size={20} className="shrink-0 text-khaki" />
          <label htmlFor="scout-search" className="sr-only">
            Search a town, ZIP code or place
          </label>
          <input
            id="scout-search"
            type="search"
            enterKeyHint="search"
            maxLength={200}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              if (event.target.value.trim().length < 3) closeSuggestions()
            }}
            onKeyDown={onSearchKeyDown}
            role="combobox"
            aria-expanded={suggestions.length > 0}
            aria-controls="scout-suggestions"
            aria-autocomplete="list"
            aria-activedescendant={activeSuggestion >= 0 ? `scout-suggestion-${activeSuggestion}` : undefined}
            autoComplete="off"
            placeholder="Flagstaff, AZ or ZIP 86001"
            className="min-w-0 flex-1 bg-transparent py-3 text-lg text-cream placeholder:text-cream/60 focus:outline-none"
          />
          {suggestions.length > 0 && (
            <ul
              id="scout-suggestions"
              role="listbox"
              aria-label="Place suggestions"
              className="absolute inset-x-0 top-full z-30 mt-2 max-h-72 overflow-y-auto rounded-3xl border border-field-line bg-field p-2 shadow-2xl"
            >
              {suggestions.map((suggestion, index) => (
                <li
                  key={`${suggestion.latitude},${suggestion.longitude},${suggestion.label}`}
                  id={`scout-suggestion-${index}`}
                  role="option"
                  aria-selected={index === activeSuggestion}
                  onMouseDown={(event) => event.preventDefault()} // keep focus in the input
                  onClick={() => pickSuggestion(suggestion)}
                  className={`flex cursor-pointer items-start gap-3 rounded-2xl px-3 py-2 text-cream ${
                    index === activeSuggestion ? 'bg-olive' : 'hover:bg-ink'
                  }`}
                >
                  <MapPin aria-hidden="true" size={18} className="mt-1 shrink-0 text-khaki" />
                  <span className="min-w-0 break-words">{suggestion.label}</span>
                </li>
              ))}
            </ul>
          )}
        </form>
      </header>

      <div className="relative flex-1">
        <TopoMap
          view={view}
          pins={pins}
          selectedId={selected?.type === 'site' ? selected.id : null}
          picked={picked}
          flags={flags}
          selectedFlagId={selected?.type === 'pin' ? selected.id : null}
          onFlagClick={selectFlag}
          basecamps={basecampMarkers}
          selectedBasecampId={selected?.type === 'basecamp' ? selected.id : null}
          onBasecampClick={selectBasecamp}
          onPinClick={(pin) => {
            const site = sites.find((s) => s.id === pin.id)
            if (site) selectSite(site)
          }}
          onMapClick={inspectPoint}
          className="isolate h-full w-full"
        />

        {loading && (
          <div role="status" className="absolute inset-0 z-20 grid place-items-center bg-ink/60">
            <p className="rounded-full bg-field px-6 py-3 font-display text-xl uppercase tracking-wide text-cream">
              Searching…
            </p>
          </div>
        )}

        {banner && (
          <p
            role={banner.kind === 'error' ? 'alert' : 'status'}
            className={`absolute inset-x-3 top-3 z-20 mx-auto max-w-md rounded-2xl border px-4 py-3 text-center ${
              banner.kind === 'error' ? 'border-danger bg-ink text-danger' : 'border-field-line bg-field text-cream'
            }`}
          >
            {banner.text}
          </p>
        )}

        {sites.length > 0 && !selected && (
          <button
            type="button"
            aria-expanded={listOpen}
            onClick={() => setListOpen((open) => !open)}
            className="absolute bottom-3 left-3 z-20 flex cursor-pointer items-center gap-2 rounded-full border border-field-line bg-field px-4 py-2 font-display text-lg uppercase tracking-wide text-cream shadow-lg focus-visible:outline-2 focus-visible:outline-cream"
          >
            <List aria-hidden="true" size={20} />
            Sites ({sites.length})
          </button>
        )}

        {listOpen && !selected && (
          <ul
            aria-label="Nearby sites"
            className="absolute inset-x-3 bottom-16 z-20 mx-auto max-h-[45%] max-w-md space-y-2 overflow-y-auto rounded-3xl border border-field-line bg-field p-3 shadow-2xl"
          >
            {sites.map((site) => (
              <li key={site.id}>
                <button
                  type="button"
                  onClick={() => selectSite(site)}
                  className="flex w-full cursor-pointer items-center justify-between gap-3 rounded-2xl px-3 py-2 text-left hover:bg-ink focus-visible:outline-2 focus-visible:outline-cream"
                >
                  <span className="min-w-0">
                    <span className="block break-words text-lg text-cream">{site.name}</span>
                    <span className="block text-sm text-khaki">{site.distance_mi} mi away</span>
                  </span>
                  <LandStatusBadge status={site.land_status} />
                </button>
              </li>
            ))}
          </ul>
        )}

        {selectedSite && (
          <SitePreviewCard
            site={selectedSite}
            saveState={saves[selectedSite.id]?.state ?? 'idle'}
            savedId={savedIdFor(selectedSite)}
            message={saves[selectedSite.id]?.state === 'error' ? saves[selectedSite.id].message : ''}
            onSave={saveSite}
            onClose={() => setSelected(null)}
          />
        )}
        {selected?.type === 'point' && (
          <SitePreviewCard
            point={selected}
            onAdd={addPointAsBasecamp}
            onPin={() => setPinDraft({ mode: 'create', lat: selected.lat, lng: selected.lng })}
            onClose={() => setSelected(null)}
          />
        )}
        {selectedBasecamp && (
          <Shell
            title={selectedBasecamp.name}
            subtitle={`${Number(selectedBasecamp.latitude).toFixed(5)}, ${Number(selectedBasecamp.longitude).toFixed(5)}`}
            onClose={() => setSelected(null)}
          >
            <p className="flex items-center gap-2 text-khaki">
              <Tent aria-hidden="true" size={18} className="shrink-0" />
              Your saved basecamp
            </p>
            <Link
              to={`/basecamps/${selectedBasecamp.id}`}
              className="block rounded-full bg-olive px-6 py-3 text-center font-display text-xl font-bold uppercase tracking-wide text-cream hover:bg-olive-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream"
            >
              View basecamp
            </Link>
          </Shell>
        )}
        {selectedPin && (
          <PinCard
            pin={selectedPin}
            onEdit={() => setPinDraft({ mode: 'edit', pin: selectedPin })}
            onDelete={() => {
              setPinError('')
              setPinDelete(selectedPin)
            }}
            onClose={() => setSelected(null)}
          />
        )}
      </div>

      <Modal
        open={Boolean(pinDraft)}
        title={pinDraft?.mode === 'edit' ? 'Edit Pin' : 'Drop a Pin'}
        onClose={() => setPinDraft(null)}
      >
        {pinDraft && (
          <PinForm initial={pinDraft.pin} onSubmit={savePin} onCancel={() => setPinDraft(null)} />
        )}
      </Modal>

      <ConfirmDeleteModal
        open={Boolean(pinDelete)}
        title="Delete pin?"
        message={pinDelete ? `Delete the pin \u201c${pinDelete.message}\u201d?` : ''}
        busy={pinBusy}
        error={pinError}
        onConfirm={confirmDeletePin}
        onCancel={() => {
          setPinDelete(null)
          setPinError('')
        }}
      />

      <Toast message={toast} onDone={clearToast} />
    </main>
  )
}
