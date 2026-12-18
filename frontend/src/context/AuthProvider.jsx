import { useCallback, useEffect, useMemo, useState } from 'react'
import api, { setAuthFailureHandler } from '../api/client'
import { AuthContext } from './authContext'
import { clearLastSearch } from '../utils/lastSearch'

export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    // If a session can't be recovered (refresh failed), drop the user; route guards redirect.
    setAuthFailureHandler(() => {
      clearLastSearch() // the session ended without a logout: don't leave search history behind
      if (active) setUser(null)
    })

    // On app load: get the CSRF cookie, then ask the server who we are.
    async function bootstrap() {
      try {
        await api.get('/auth/csrf/')
        const { data } = await api.get('/auth/profile/')
        if (active) setUser(data)
      } catch {
        clearLastSearch() // no valid session on load
        if (active) setUser(null)
      } finally {
        if (active) setLoading(false)
      }
    }
    bootstrap()

    return () => {
      active = false
      setAuthFailureHandler(() => {})
    }
  }, [])

  const register = useCallback(async (payload) => {
    const { data } = await api.post('/auth/register/', payload)
    setUser(data)
    return data
  }, [])

  const login = useCallback(async (identifier, password) => {
    const { data } = await api.post('/auth/login/', { identifier, password })
    setUser(data)
    return data
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout/')
    } catch {
      // Even if the request fails, end the session in this browser.
    } finally {
      clearLastSearch() // the next person on this browser shouldn't see where you were searching
      setUser(null)
    }

  }, [])

  const updateProfile = useCallback(async (changes) => {
    const { data } = await api.patch('/auth/profile/', changes)
    setUser(data)
    return data
  }, [])

   const refreshUser = useCallback(async () => {
    try {
      const { data } = await api.get('/auth/profile/')
      setUser(data)
    } catch {
      // Keep the existing user; a failed refresh shouldn't log anyone out.
    }
  }, [])

  // Photo upload: multipart form data. The server answers with the updated profile.
  const uploadAvatar = useCallback(async (file) => {
    const body = new FormData()
    body.append('avatar', file)
    const { data } = await api.post('/auth/profile/avatar/', body)
    setUser(data)
    return data
  }, [])

  const removeAvatar = useCallback(async () => {
    await api.delete('/auth/profile/avatar/')
    await refreshUser()
  }, [refreshUser])

    const value = useMemo(
    () => ({ user, loading, register, login, logout, updateProfile, refreshUser, uploadAvatar, removeAvatar }),
    [user, loading, register, login, logout, updateProfile, refreshUser, uploadAvatar, removeAvatar],
  )


  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
