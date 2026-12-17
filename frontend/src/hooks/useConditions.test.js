import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client'
import useConditions, { clearConditionsCache } from './useConditions'

vi.mock('../api/client', () => ({ default: { get: vi.fn() } }))

const WEATHER = { current: { temperature_f: 71 } }

beforeEach(() => {
  vi.resetAllMocks()
  clearConditionsCache()
})

describe('useConditions', () => {
  it('makes one request when two components ask about the same place', async () => {
    api.get.mockResolvedValue({ data: WEATHER })
    const first = renderHook(() => useConditions(35.2, -111.65))
    const second = renderHook(() => useConditions(35.2, -111.65))
    await waitFor(() => expect(first.result.current.data).toEqual(WEATHER))
    await waitFor(() => expect(second.result.current.data).toEqual(WEATHER))
    expect(api.get).toHaveBeenCalledTimes(1)
  })

  it('shares an answer between points in the same 2-decimal cell', async () => {
    api.get.mockResolvedValue({ data: WEATHER })
    renderHook(() => useConditions(35.1983, -111.6513))
    const near = renderHook(() => useConditions(35.2011, -111.6489))
    await waitFor(() => expect(near.result.current.data).toEqual(WEATHER))
    expect(api.get).toHaveBeenCalledTimes(1)
  })

  it('does not request anything without coordinates', () => {
    const { result } = renderHook(() => useConditions(null, null))
    expect(api.get).not.toHaveBeenCalled()
    expect(result.current.loading).toBe(false)
  })

  it('does not cache a failure: Retry reaches the server again', async () => {
    api.get.mockRejectedValueOnce(new Error('network')).mockResolvedValueOnce({ data: WEATHER })
    const { result } = renderHook(() => useConditions(35.2, -111.65))
    await waitFor(() => expect(result.current.error).toBe(true))
    act(() => result.current.retry())
    await waitFor(() => expect(result.current.data).toEqual(WEATHER))
    expect(api.get).toHaveBeenCalledTimes(2)
  })

  it('reports a 429 as rateLimited', async () => {
    api.get.mockRejectedValue({ response: { status: 429 } })
    const { result } = renderHook(() => useConditions(35.2, -111.65))
    await waitFor(() => expect(result.current.rateLimited).toBe(true))
    expect(result.current.error).toBe(true)
  })
})
