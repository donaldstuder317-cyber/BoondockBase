import { describe, expect, it } from 'vitest'
import { AVATAR_MAX_BYTES, avatarErrorMessage, validateAvatarFile } from './avatarFile'

const file = (type, size = 1000) => ({ type, size })

describe('validateAvatarFile', () => {
  it('accepts JPEG, PNG and WebP up to 5 MB', () => {
    for (const type of ['image/jpeg', 'image/png', 'image/webp']) {
      expect(validateAvatarFile(file(type))).toBe('')
    }
    expect(validateAvatarFile(file('image/png', AVATAR_MAX_BYTES))).toBe('')
  })

  it('rejects other types', () => {
    expect(validateAvatarFile(file('image/gif'))).toBe('Use a JPEG, PNG or WebP image')
    expect(validateAvatarFile(file('image/svg+xml'))).toBe('Use a JPEG, PNG or WebP image')
    expect(validateAvatarFile(file(''))).toBe('Use a JPEG, PNG or WebP image')
  })

  it('rejects files over 5 MB', () => {
    expect(validateAvatarFile(file('image/png', AVATAR_MAX_BYTES + 1))).toBe('Image is too large (5 MB maximum)')
  })
})

describe('avatarErrorMessage', () => {
  it('words the common failures', () => {
    expect(avatarErrorMessage({ response: { status: 413 } })).toMatch(/too large/)
    expect(avatarErrorMessage({ response: { status: 429 } })).toMatch(/Too many/)
    expect(avatarErrorMessage({ response: { status: 400, data: { avatar: ['That file isn\'t a valid image'] } } })).toBe(
      "That file isn't a valid image",
    )
  })

  it('falls back to a generic message', () => {
    expect(avatarErrorMessage({})).toBe("Couldn't upload photo — try again")
    expect(avatarErrorMessage({ response: { status: 500 } })).toBe("Couldn't upload photo — try again")
  })
})
