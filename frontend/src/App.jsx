import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import AuthProvider from './context/AuthProvider'
import BasecampsPage from './pages/BasecampsPage'
import LoginPage from './pages/LoginPage'
import MapTestPage from './pages/MapTestPage'
import RegisterPage from './pages/RegisterPage'

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Navigate to="/basecamps" replace />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route element={<ProtectedRoute />}>
            <Route path="/basecamps" element={<BasecampsPage />} />
          </Route>
          <Route path="/map-test" element={<MapTestPage />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
