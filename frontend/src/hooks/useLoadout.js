import axios from 'axios'
import { useCallback, useEffect, useRef, useState } from 'react'
import api from '../api/client'

// Loads a basecamp's gear and owns every change to it.
//
// Checking an item off is OPTIMISTIC: the box ticks at once and the request runs in the background.
// To keep the screen and the server in agreement:
//   * only ONE request per item is in flight at a time (rapid taps can't arrive out of order);
//   * if the server refuses, the item rolls back to the last value the server confirmed.
export default function useLoadout(basecampId, { onNotice } = {}) {
  const [state, setState] = useState({ basecampId: null, items: [], failed: false, status: null })
  const confirmed = useRef(new Map()) // item id -> is_packed as the server last confirmed it
  const desired = useRef(new Map()) // item id -> what the user last asked for
  const busy = useRef(new Set()) // item ids with a request in flight
  const noticeRef = useRef(onNotice)

  useEffect(() => {
    noticeRef.current = onNotice
  })

  useEffect(() => {
    const controller = new AbortController()
    api
      .get(`/basecamps/${basecampId}/items/`, { signal: controller.signal })
      .then(({ data }) => {
        confirmed.current = new Map(data.map((item) => [item.id, item.is_packed]))
        desired.current = new Map()
        setState({ basecampId, items: data, failed: false, status: null })
      })
      .catch((error) => {
        if (axios.isCancel(error)) return
        setState({ basecampId, items: [], failed: true, status: error.response?.status ?? null })
      })
    return () => controller.abort()
  }, [basecampId])

  const patchLocal = useCallback((id, changes) => {
    setState((prev) => ({
      ...prev,
      items: prev.items.map((item) => (item.id === id ? { ...item, ...changes } : item)),
    }))
  }, [])

  // Send the user's latest wish for one item, one request at a time, until the server agrees.
  const sync = useCallback(
    async (id) => {
      if (busy.current.has(id)) return // the running loop will notice the newer wish
      busy.current.add(id)
      try {
        while (desired.current.has(id) && desired.current.get(id) !== confirmed.current.get(id)) {
          const want = desired.current.get(id)
          try {
            const { data } = await api.patch(`/items/${id}/`, { is_packed: want })
            confirmed.current.set(id, data.is_packed)
          } catch {
            desired.current.delete(id)
            patchLocal(id, { is_packed: confirmed.current.get(id) }) // roll back to what the server has
            noticeRef.current?.("Couldn't update item — try again")
            return
          }
        }
        desired.current.delete(id)
      } finally {
        busy.current.delete(id)
      }
    },
    [patchLocal],
  )

  const toggle = useCallback(
    (item) => {
      const next = !item.is_packed
      desired.current.set(item.id, next)
      patchLocal(item.id, { is_packed: next }) // the optimistic part
      sync(item.id)
    },
    [patchLocal, sync],
  )

  // Add, edit and remove wait for the server (they throw on failure so a form can show the error).
  const addItem = useCallback(
    async (values) => {
      const { data } = await api.post(`/basecamps/${basecampId}/items/`, values)
      confirmed.current.set(data.id, data.is_packed)
      setState((prev) => ({ ...prev, items: [...prev.items, data] }))
      return data
    },
    [basecampId],
  )

  const saveItem = useCallback(async (id, changes) => {
    const { data } = await api.patch(`/items/${id}/`, changes)
    // An edit never changes the packed state, so keep whatever the screen currently shows.
    setState((prev) => ({
      ...prev,
      items: prev.items.map((item) => (item.id === id ? { ...data, is_packed: item.is_packed } : item)),
    }))
    return data
  }, [])

  const removeItem = useCallback(async (id) => {
    await api.delete(`/items/${id}/`)
    confirmed.current.delete(id)
    desired.current.delete(id)
    setState((prev) => ({ ...prev, items: prev.items.filter((item) => item.id !== id) }))
  }, [])

  // Apply a preset ('add' keeps what you have and skips duplicates; 'replace' swaps the whole list).
  // The server answers with the complete new list, which becomes the confirmed truth.
  const applyPreset = useCallback(
    async (preset, mode) => {
      const { data } = await api.post(`/basecamps/${basecampId}/items/apply-preset/`, { preset, mode })
      confirmed.current = new Map(data.items.map((item) => [item.id, item.is_packed]))
      desired.current = new Map()
      setState((prev) => ({ ...prev, items: data.items }))
      return data
    },
    [basecampId],
  )

  const current = state.basecampId === basecampId
  return {
    items: current ? state.items : [],
    loading: !current,
    failed: current && state.failed,
    status: current ? state.status : null,
    toggle,
    addItem,
    saveItem,
    removeItem,
    applyPreset,
  }
}
