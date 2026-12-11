import { Link } from 'react-router-dom'
import AuthLayout from '../components/AuthLayout'

export default function LoginPage() {
  return (
    <AuthLayout title="Sign In">
      <p className="text-center text-khaki">Sign-in is built in Phase 2 (Sequence 02).</p>
      <p className="mt-4 text-center text-khaki">
        <Link to="/register" className="underline hover:text-cream">
          Create Account
        </Link>
      </p>
    </AuthLayout>
  )
}
