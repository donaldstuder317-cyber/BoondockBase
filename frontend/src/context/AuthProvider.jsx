import { useCallback, useEffect, useMemo, useState } from 'react'
import api from '../api/client'
import { AuthContext } from './authContext'

export default function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  // On app load: get the CSRF cookie, then ask the server who we are (cookie travels automatically).
  useEffect(() => {
    let active = true
    async function bootstrap() {
      try {
        await api.get('/auth/csrf/')
        const { data } = await api.get('/auth/profile/')
        if (active) setUser(data)
      } catch {
        if (active) setUser(null)
      } finally {
        if (active) setLoading(false)
      }
    }
    bootstrap()
    return () => {
      active = false
    }
  }, [])

  const register = useCallback(async (payload) => {
    const { data } = await api.post('/auth/register/', payload)
    setUser(data)
    return data
  }, [])

  const value = useMemo(() => ({ user, loading, register }), [user, loading, register])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
