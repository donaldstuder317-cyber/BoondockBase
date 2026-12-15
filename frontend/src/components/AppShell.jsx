import { Outlet } from 'react-router-dom'
import BottomNav from './BottomNav'

// A layout route: every page inside it gets the bottom navigation, and room so it never covers content.
export default function AppShell() {
  return (
    <>
      <div className="pb-20">
        <Outlet />
      </div>
      <BottomNav />
    </>
  )
}
