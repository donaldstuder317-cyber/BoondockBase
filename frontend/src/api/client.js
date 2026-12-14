import axios from 'axios'

// Same-origin '/api' (Nginx on :80, or the Vite proxy on :5173) so cookies stay first-party.
const api = axios.create({
  baseURL: '/api',
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

// AuthProvider registers a callback here to clear the user when a session cannot be recovered.
let onAuthFailure = () => {}
export function setAuthFailureHandler(handler) {
  onAuthFailure = handler
}

// These endpoints handle their own 401s, so they must never trigger a refresh.
const NO_REFRESH_PATHS = ['/auth/login/', '/auth/register/', '/auth/refresh/', '/auth/logout/', '/auth/csrf/']

let refreshPromise = null // shared so simultaneous 401s trigger ONE refresh, not several

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const status = error.response?.status
    const skip = NO_REFRESH_PATHS.some((path) => original?.url?.includes(path))

    if (status !== 401 || !original || original._retried || skip) {
      return Promise.reject(error)
    }

    original._retried = true
    try {
      refreshPromise ??= api.post('/auth/refresh/').finally(() => {
        refreshPromise = null
      })
      await refreshPromise
      return api(original) // replay the request that failed, now with fresh cookies
    } catch (refreshError) {
      onAuthFailure()
      return Promise.reject(refreshError)
    }
  },
)

export default api
