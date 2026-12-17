import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

// Shows a toast that arrived through router state (navigate(path, { state: { toast: '...' } })),
// then clears that state so refreshing the page doesn't show it again.
export default function useRouterToast() {
  const location = useLocation()
  const navigate = useNavigate()
  const [toast, setToast] = useState(() => location.state?.toast ?? '')

  useEffect(() => {
    if (location.state?.toast) {
      navigate(location.pathname + location.search, { replace: true, state: null })
    }
  }, [location.pathname, location.search, location.state, navigate])

  const clearToast = useCallback(() => setToast(''), [])
  return { toast, setToast, clearToast }
}
