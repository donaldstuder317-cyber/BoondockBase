import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import AppShell from './components/AppShell'
import GuestRoute from './components/GuestRoute'
import ProtectedRoute from './components/ProtectedRoute'
import AuthProvider from './context/AuthProvider'
import BasecampDetailPage from './pages/BasecampDetailPage'
import BasecampFormPage from './pages/BasecampFormPage'
import BasecampsPage from './pages/BasecampsPage'
import LoginPage from './pages/LoginPage'
import MapTestPage from './pages/MapTestPage'
import ProfilePage from './pages/ProfilePage'
import RegisterPage from './pages/RegisterPage'
import GearLoadoutPage from './pages/GearLoadoutPage'
import GearPage from './pages/GearPage'


export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Navigate to="/basecamps" replace />} />
          <Route element={<GuestRoute />}>
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/login" element={<LoginPage />} />
          </Route>
          <Route element={<ProtectedRoute />}>
            {/* Pages with the bottom navigation bar */}
            <Route element={<AppShell />}>
              <Route path="/basecamps" element={<BasecampsPage />} />
              <Route path="/basecamps/:id" element={<BasecampDetailPage />} />
              <Route path="/profile" element={<ProfilePage />} />
              <Route path="/basecamps/:id/loadout" element={<GearLoadoutPage />} />
              <Route path="/gear" element={<GearPage />} />

            </Route>
            {/* Form pages: full screen with a back arrow, no bottom bar (as in the mockup) */}
            <Route path="/basecamps/new" element={<BasecampFormPage />} />
            <Route path="/basecamps/:id/edit" element={<BasecampFormPage />} />
          </Route>
          <Route path="/map-test" element={<MapTestPage />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
