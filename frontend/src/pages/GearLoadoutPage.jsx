import axios from 'axios'
import { ArrowLeft } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import api from '../api/client'
import FilterChips from '../components/FilterChips'
import GearItemCard from '../components/GearItemCard'
import GearItemForm from '../components/GearItemForm'
import PackingProgressCard from '../components/PackingProgressCard'
import PresetPicker from '../components/PresetPicker'
import Button from '../components/ui/Button'
import Modal from '../components/ui/Modal'
import Toast from '../components/ui/Toast'
import { useAuth } from '../context/authContext'
import useLoadout from '../hooks/useLoadout'
import { CATEGORIES, categoryLabel } from '../utils/categories'

const TABS = [{ key: 'all', label: 'All' }, ...CATEGORIES.map((c) => ({ key: c.value, label: c.label }))]

export default function GearLoadoutPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { refreshUser } = useAuth()

  const [toast, setToast] = useState('')
  const [undoItem, setUndoItem] = useState(null) // the item that was just removed, while its Undo is on screen
  const clearToast = useCallback(() => {
    setToast('')
    setUndoItem(null)
  }, [])
  const loadout = useLoadout(id, {
    onNotice: (message) => {
      setUndoItem(null) // a newer message must not inherit an old Undo button
      setToast(message)
    },
  })

  const [basecamp, setBasecamp] = useState({ id: null, name: '' })
  const [category, setCategory] = useState('all')
  const [adding, setAdding] = useState(false)
  const [presetsOpen, setPresetsOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [removingIds, setRemovingIds] = useState([])

  // The basecamp's name goes in the subtitle; someone else's (or a deleted) basecamp goes home.
  useEffect(() => {
    const controller = new AbortController()
    api
      .get(`/basecamps/${id}/`, { signal: controller.signal })
      .then(({ data }) => setBasecamp({ id, name: data.name }))
      .catch((error) => {
        if (axios.isCancel(error)) return
        const status = error.response?.status
        if (status === 404 || status === 403) {
          navigate('/basecamps', { replace: true, state: { toast: 'Basecamp not found' } })
        }
      })
    return () => controller.abort()
  }, [id, navigate])

  const total = loadout.items.length
  const packed = loadout.items.filter((item) => item.is_packed).length
  const visible = category === 'all' ? loadout.items : loadout.items.filter((i) => i.category === category)

  const handleRemove = async (item) => {
    setRemovingIds((ids) => [...ids, item.id])
    try {
      await loadout.removeItem(item.id)
      setUndoItem(item)
      setToast(`Removed ${item.item_name}`)
      refreshUser() // keeps the profile's gear count in step
    } catch {
      setUndoItem(null)
      setToast("Couldn't remove item — try again") // the item stays in the list
    } finally {
      setRemovingIds((ids) => ids.filter((x) => x !== item.id))
    }
  }

  // "Undo" re-creates the item (it is deleted for real, so it comes back as a new row at the end of its list).
  const handleUndo = async () => {
    const item = undoItem
    if (!item) return
    setUndoItem(null)
    try {
      await loadout.addItem({
        item_name: item.item_name,
        quantity: item.quantity,
        category: item.category,
        is_packed: item.is_packed,
      })
      setToast(`Restored ${item.item_name}`)
      refreshUser()
    } catch {
      setToast("Couldn't restore item — add it again")
    }
  }


  return (
    <main className="topo-bg min-h-screen px-5 pt-8 pb-6">
      <div className="mx-auto w-full max-w-md space-y-5">
        <header className="flex items-center gap-3">
          <Link to={`/basecamps/${id}`} aria-label="Back to basecamp" className="text-khaki hover:text-cream">
            <ArrowLeft aria-hidden="true" size={28} />
          </Link>
          <div className="min-w-0 flex-1 text-center">
            <h1 className="font-display text-4xl font-semibold uppercase tracking-wide text-cream">
              Gear Loadout
            </h1>
            <p className="truncate text-lg text-khaki">{basecamp.id === id ? basecamp.name : ' '}</p>
          </div>
          <span className="w-7" aria-hidden="true" />
        </header>

        <PackingProgressCard packed={packed} total={total} />

        <FilterChips filters={TABS} value={category} onChange={setCategory} label="Filter gear by category" />

        {loadout.loading && (
          <div aria-busy="true" aria-label="Loading gear" className="space-y-3">
            {[0, 1, 2].map((n) => (
              <div key={n} aria-hidden="true" className="h-20 animate-pulse rounded-3xl border border-field-line bg-field/60" />
            ))}
          </div>
        )}

        {loadout.failed && loadout.status !== 404 && (
          <section role="alert" className="space-y-4 rounded-3xl border border-danger p-6 text-center">
            <p className="text-lg text-danger">Couldn't load your loadout — retry</p>
            <Button type="button" onClick={() => window.location.reload()}>
              Retry
            </Button>
          </section>
        )}

        {!loadout.loading && !loadout.failed && total === 0 && (
          <div className="space-y-4 rounded-3xl border border-field-line bg-field/70 p-6 text-center">
            <p className="text-lg text-khaki">
              No gear added yet — tap + Add Gear Item to build your loadout, or start from a ready-made one
            </p>
            <Button type="button" onClick={() => setPresetsOpen(true)}>
              Start from a preset
            </Button>
          </div>
        )}

        {!loadout.loading && !loadout.failed && total > 0 && visible.length === 0 && (
          <p className="rounded-3xl border border-field-line bg-field/70 p-6 text-center text-lg text-khaki">
            No items in {categoryLabel(category)}
          </p>
        )}

        {visible.length > 0 && (
          <ul className="space-y-3">
            {visible.map((item) => (
              <GearItemCard
                key={item.id}
                item={item}
                removing={removingIds.includes(item.id)}
                onToggle={loadout.toggle}
                onEdit={setEditing}
                onRemove={handleRemove}
              />
            ))}
          </ul>
        )}

        <Button type="button" disabled={loadout.loading || loadout.failed} onClick={() => setAdding(true)}>
          + Add Gear Item
        </Button>
        <Button
          type="button"
          variant="secondary"
          disabled={loadout.loading || loadout.failed}
          onClick={() => setPresetsOpen(true)}
        >
          Preset Loadouts
        </Button>
      </div>

      <Modal open={adding} title="Add Gear Item" onClose={() => setAdding(false)}>
        {adding && (
          <GearItemForm
            mode="add"
            onCancel={() => setAdding(false)}
            onSubmit={async (values) => {
              await loadout.addItem(values)
              setAdding(false)
              setToast('Item added')
              refreshUser()
            }}
          />
        )}
      </Modal>

      <Modal open={presetsOpen} title="Preset Loadouts" onClose={() => setPresetsOpen(false)}>
        {presetsOpen && (
          <PresetPicker
            currentCount={total}
            onCancel={() => setPresetsOpen(false)}
            onApply={async (preset, mode) => {
              const result = await loadout.applyPreset(preset, mode)
              setPresetsOpen(false)
              setUndoItem(null) // a new message must not inherit an old Undo button
              setToast(
                mode === 'replace'
                  ? `Loadout replaced: ${result.added} items`
                  : result.skipped > 0
                    ? `Added ${result.added} items (${result.skipped} already on your list)`
                    : `Added ${result.added} items`,
              )
              refreshUser()
            }}
          />
        )}
      </Modal>

      <Modal open={Boolean(editing)} title="Edit Gear Item" onClose={() => setEditing(null)}>
        {editing && (
          <GearItemForm
            key={editing.id}
            mode="edit"
            initial={editing}
            onCancel={() => setEditing(null)}
            onSubmit={async (changes) => {
              await loadout.saveItem(editing.id, changes)
              setEditing(null)
              setToast('Item updated')
            }}
          />
        )}
      </Modal>

      <Toast
        message={toast}
        onDone={clearToast}
        action={undoItem ? { label: 'Undo', onClick: handleUndo } : undefined}
      />
    </main>
  )
}
