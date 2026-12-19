import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client'
import useLoadout from './useLoadout'

vi.mock('../api/client', () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() } }))

const MINE = [{ id: 1, item_name: 'My tent', quantity: 1, category: 'shelter', is_packed: true }]
const FROM_SERVER = [
  { id: 10, item_name: 'Water filter', quantity: 1, category: 'water_food', is_packed: false },
  { id: 11, item_name: 'Headlamp', quantity: 2, category: 'power', is_packed: false },
]

async function loaded() {
  api.get.mockResolvedValue({ data: MINE.map((item) => ({ ...item })) })
  const hook = renderHook(() => useLoadout(7))
  await waitFor(() => expect(hook.result.current.loading).toBe(false))
  return hook
}

beforeEach(() => vi.resetAllMocks())

describe('useLoadout.applyPreset', () => {
  it('posts the preset and mode, then shows the list the server returns', async () => {
    api.post.mockResolvedValue({ data: { added: 2, skipped: 0, removed: 1, items: FROM_SERVER } })
    const { result } = await loaded()
    let summary
    await act(async () => {
      summary = await result.current.applyPreset('survivalist', 'replace')
    })
    expect(api.post).toHaveBeenCalledWith('/basecamps/7/items/apply-preset/', { preset: 'survivalist', mode: 'replace' })
    expect(summary).toMatchObject({ added: 2, removed: 1 })
    expect(result.current.items.map((item) => item.id)).toEqual([10, 11])
  })

  it('keeps the current list when the server refuses', async () => {
    api.post.mockRejectedValue({ response: { status: 400 } })
    const { result } = await loaded()
    await act(async () => {
      await expect(result.current.applyPreset('survivalist', 'add')).rejects.toBeTruthy()
    })
    expect(result.current.items.map((item) => item.id)).toEqual([1])
  })

  it('treats the returned items as confirmed, so a later failed toggle rolls back to them', async () => {
    api.post.mockResolvedValue({ data: { added: 2, skipped: 0, removed: 1, items: FROM_SERVER } })
    api.patch.mockRejectedValue(new Error('offline'))
    const { result } = await loaded()
    await act(async () => {
      await result.current.applyPreset('survivalist', 'replace')
    })
    act(() => result.current.toggle(result.current.items[0]))
    await waitFor(() => expect(result.current.items[0].is_packed).toBe(false))
  })
})
