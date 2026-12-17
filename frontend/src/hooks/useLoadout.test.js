import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client'
import useLoadout from './useLoadout'

vi.mock('../api/client', () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() } }))

const ITEMS = [
  { id: 1, item_name: 'Tent', quantity: 1, category: 'shelter', is_packed: false },
  { id: 2, item_name: 'Jack', quantity: 1, category: 'recovery', is_packed: false },
]

// A promise the test resolves by hand, to control exactly when a "server" answers.
const deferred = () => {
  let resolve
  const promise = new Promise((r) => {
    resolve = r
  })
  return { promise, resolve }
}

async function loaded(onNotice = vi.fn()) {
  api.get.mockResolvedValue({ data: ITEMS.map((item) => ({ ...item })) })
  const hook = renderHook(() => useLoadout(7, { onNotice }))
  await waitFor(() => expect(hook.result.current.loading).toBe(false))
  return { ...hook, onNotice }
}

const packed = (result, id) => result.current.items.find((item) => item.id === id).is_packed

beforeEach(() => vi.resetAllMocks())

describe('useLoadout', () => {
  it('ticks an item at once and keeps it ticked when the server agrees', async () => {
    api.patch.mockResolvedValue({ data: { is_packed: true } })
    const { result } = await loaded()
    act(() => result.current.toggle(result.current.items[0]))
    expect(packed(result, 1)).toBe(true) // before the server has answered
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('/items/1/', { is_packed: true }))
    expect(packed(result, 1)).toBe(true)
  })

  it('rolls back and says so when the server refuses', async () => {
    api.patch.mockRejectedValue(new Error('offline'))
    const { result, onNotice } = await loaded()
    act(() => result.current.toggle(result.current.items[0]))
    await waitFor(() => expect(packed(result, 1)).toBe(false))
    expect(onNotice).toHaveBeenCalledWith("Couldn't update item — try again")
  })

  it('sends one request at a time per item, and the latest wish last', async () => {
    const first = deferred()
    api.patch.mockReturnValueOnce(first.promise).mockResolvedValue({ data: { is_packed: false } })
    const { result } = await loaded()

    act(() => result.current.toggle(result.current.items[0])) // wants packed = true
    act(() => result.current.toggle(result.current.items[0])) // changed their mind: false
    expect(api.patch).toHaveBeenCalledTimes(1) // the second tap waits for the first to finish
    expect(packed(result, 1)).toBe(false)

    await act(async () => first.resolve({ data: { is_packed: true } }))
    await waitFor(() => expect(api.patch).toHaveBeenCalledTimes(2))
    expect(api.patch).toHaveBeenLastCalledWith('/items/1/', { is_packed: false })
  })

  it('removes an item once the server has deleted it', async () => {
    api.delete.mockResolvedValue({})
    const { result } = await loaded()
    await act(async () => result.current.removeItem(1))
    expect(result.current.items.map((item) => item.id)).toEqual([2])
  })

  it('keeps an item that the server refused to delete', async () => {
    api.delete.mockRejectedValue(new Error('boom'))
    const { result } = await loaded()
    await act(async () => {
      await expect(result.current.removeItem(1)).rejects.toThrow('boom')
    })
    expect(result.current.items).toHaveLength(2)
  })
})
