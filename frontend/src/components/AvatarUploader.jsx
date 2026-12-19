import { Camera } from 'lucide-react'
import { useRef, useState } from 'react'
import { useAuth } from '../context/authContext'
import { avatarErrorMessage, validateAvatarFile } from '../utils/avatarFile'
import Avatar from './Avatar'

export default function AvatarUploader() {
  const { user, uploadAvatar, removeAvatar } = useAuth()
  const inputRef = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const handleFile = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = '' // lets the same file be chosen again after an error
    if (!file) return
    setNotice('')
    const problem = validateAvatarFile(file)
    if (problem) {
      setError(problem)
      return
    }
    setBusy(true)
    setError('')
    try {
      await uploadAvatar(file)
      setNotice('Photo updated')
    } catch (failure) {
      setError(avatarErrorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  const handleRemove = async () => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await removeAvatar()
      setNotice('Photo removed')
    } catch {
      setError("Couldn't remove photo — try again")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative">
        <Avatar url={user.avatar_url} />
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={busy}
          aria-label={user.avatar_url ? 'Change profile photo' : 'Add profile photo'}
          className="absolute -right-1 -bottom-1 grid h-10 w-10 cursor-pointer place-items-center rounded-full border-2 border-ink bg-olive text-cream hover:bg-olive-dark focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cream disabled:cursor-not-allowed disabled:opacity-60"
        >
          <Camera aria-hidden="true" size={20} />
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={handleFile}
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
        />
      </div>

      {user.avatar_url && (
        <button
          type="button"
          onClick={handleRemove}
          disabled={busy}
          className="cursor-pointer text-sm text-khaki underline hover:text-cream disabled:cursor-not-allowed disabled:opacity-60"
        >
          Remove photo
        </button>
      )}

      <div aria-live="polite" className="min-h-5 text-sm">
        {busy && <p className="text-khaki">Working…</p>}
        {!busy && error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        {!busy && !error && notice && <p className="text-khaki">{notice}</p>}
      </div>
    </div>
  )
}
