import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client'
import usePins from './usePins'

vi.mock('../api/client', () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() } }))

const A = { id: 1, latitude: 35, longitude: -111, message: 'Water source', color: 'teal' }
const B = { id: 2, latitude: 35.1, longitude: -111.1, message: 'Trailhead', color: 'blue' }

async function loaded(pins = [A, B]) {
  api.get.mockResolvedValue({ data: pins })
  const hook = renderHook(() => usePins())
  await waitFor(() => expect(hook.result.current.loaded).toBe(true))
  return hook
}

beforeEach(() => vi.resetAllMocks())

describe('usePins', () => {
  it('loads my pins', async () => {
    const { result } = await loaded()
    expect(api.get).toHaveBeenCalledWith('/pins/', expect.anything())
    expect(result.current.pins.map((pin) => pin.id)).toEqual([1, 2])
    expect(result.current.failed).toBe(false)
  })

  it('reports a failed load without crashing, with no pins', async () => {
    api.get.mockRejectedValue(new Error('offline'))
    const { result } = renderHook(() => usePins())
    await waitFor(() => expect(result.current.loaded).toBe(true))
    expect(result.current.failed).toBe(true)
    expect(result.current.pins).toEqual([])
  })

  it('puts a new pin first, using the server’s version of it', async () => {
    const created = { id: 3, latitude: 36, longitude: -112, message: 'Fishing spot', color: 'orange' }
    api.post.mockResolvedValue({ data: created })
    const { result } = await loaded()
    await act(async () => {
      await result.current.createPin({ latitude: 36, longitude: -112, message: 'Fishing spot', color: 'orange' })
    })
    expect(api.post).toHaveBeenCalledWith('/pins/', expect.objectContaining({ message: 'Fishing spot' }))
    expect(result.current.pins.map((pin) => pin.id)).toEqual([3, 1, 2])
  })

  it('replaces a pin with the server’s updated copy', async () => {
    api.patch.mockResolvedValue({ data: { ...A, message: 'Spring', color: 'pink' } })
    const { result } = await loaded()
    await act(async () => {
      await result.current.updatePin(1, { message: 'Spring', color: 'pink' })
    })
    expect(api.patch).toHaveBeenCalledWith('/pins/1/', { message: 'Spring', color: 'pink' })
    expect(result.current.pins.find((pin) => pin.id === 1)).toMatchObject({ message: 'Spring', color: 'pink' })
  })

  it('removes a pin once the server has deleted it', async () => {
    api.delete.mockResolvedValue({})
    const { result } = await loaded()
    await act(async () => {
      await result.current.removePin(1)
    })
    expect(result.current.pins.map((pin) => pin.id)).toEqual([2])
  })

  it('keeps a pin the server refused to delete, and rethrows', async () => {
    api.delete.mockRejectedValue(new Error('boom'))
    const { result } = await loaded()
    await act(async () => {
      await expect(result.current.removePin(1)).rejects.toThrow('boom')
    })
    expect(result.current.pins).toHaveLength(2)
  })

  it('does not add a pin the server refused to create', async () => {
    api.post.mockRejectedValue({ response: { status: 400 } })
    const { result } = await loaded()
    await act(async () => {
      await expect(result.current.createPin({})).rejects.toBeTruthy()
    })
    expect(result.current.pins).toHaveLength(2)
  })
})
