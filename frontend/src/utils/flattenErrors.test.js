import { describe, expect, it } from 'vitest'
import flattenErrors from './flattenErrors'

describe('flattenErrors', () => {
  it('joins a list of messages into one sentence per field', () => {
    expect(flattenErrors({ email: ['Enter a valid email.', 'Too long.'] })).toEqual({
      email: 'Enter a valid email. Too long.',
    })
  })

  it('keeps a plain string and turns other values into strings', () => {
    expect(flattenErrors({ detail: 'Nope', count: 3 })).toEqual({ detail: 'Nope', count: '3' })
  })

  it('returns an empty object for nothing', () => {
    expect(flattenErrors(null)).toEqual({})
    expect(flattenErrors(undefined)).toEqual({})
  })
})
