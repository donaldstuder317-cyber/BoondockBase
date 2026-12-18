import axios from 'axios'
import { useCallback, useEffect, useState } from 'react'
import api from '../api/client'

// All of my pins (the server caps them at 200, so one request is always enough). Pins are a
// nice-to-have on the map: if loading fails the map still works, and `failed` says so.
export default function usePins() {
  const [state, setState] = useState({ pins: [], loaded: false, failed: false })

  useEffect(() => {
    const controller = new AbortController()
    api
      .get('/pins/', { signal: controller.signal })
      .then(({ data }) => setState({ pins: data, loaded: true, failed: false }))
      .catch((error) => {
        if (!axios.isCancel(error)) setState({ pins: [], loaded: true, failed: true })
      })
    return () => controller.abort()
  }, [])

  // Create, update and remove wait for the server and throw on failure, so a form can show the error.
  const createPin = useCallback(async (values) => {
    const { data } = await api.post('/pins/', values)
    setState((prev) => ({ ...prev, pins: [data, ...prev.pins] }))
    return data
  }, [])

  const updatePin = useCallback(async (id, changes) => {
    const { data } = await api.patch(`/pins/${id}/`, changes)
    setState((prev) => ({ ...prev, pins: prev.pins.map((pin) => (pin.id === id ? data : pin)) }))
    return data
  }, [])

  const removePin = useCallback(async (id) => {
    await api.delete(`/pins/${id}/`)
    setState((prev) => ({ ...prev, pins: prev.pins.filter((pin) => pin.id !== id) }))
  }, [])

  return { pins: state.pins, loaded: state.loaded, failed: state.failed, createPin, updatePin, removePin }
}
