import axios from 'axios'

// Same-origin '/api' (Nginx on :80, or the Vite proxy on :5173) so cookies stay first-party.
const api = axios.create({
  baseURL: '/api',
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

export default api
