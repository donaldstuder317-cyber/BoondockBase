import flattenErrors from './flattenErrors'

export const AVATAR_MAX_BYTES = 5 * 1024 * 1024
export const AVATAR_TYPES = ['image/jpeg', 'image/png', 'image/webp']

// A quick check before uploading. The server repeats it (and does the real validation by content).
export function validateAvatarFile(file) {
  if (!AVATAR_TYPES.includes(file.type)) return 'Use a JPEG, PNG or WebP image'
  if (file.size > AVATAR_MAX_BYTES) return 'Image is too large (5 MB maximum)'
  return ''
}

export function avatarErrorMessage(error) {
  const status = error.response?.status
  if (status === 413) return 'Image is too large (5 MB maximum)'
  if (status === 429) return 'Too many uploads — wait a minute and try again'
  if (status === 400) {
    const first = Object.values(flattenErrors(error.response.data))[0]
    if (first) return first
  }
  return "Couldn't upload photo — try again"
}
