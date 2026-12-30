import { Navigate, Outlet, useLocation } from 'react-router'
import type { Role } from '../api'
import { useAuth } from '../auth'
import Message from './Message'

/** Shows the pages inside it only to signed-in users with an allowed role. */
export default function Guard({ roles }: { roles?: Role[] }) {
  const { session, reload } = useAuth()
  const location = useLocation()

  if (session.state === 'loading') return <Message title="Loading…" />
  if (session.state === 'offline') {
    return (
      <Message title="Cannot reach the server">
        <p>Check that the backend and database are running.</p>
        <button
          onClick={() => void reload()}
          className="mt-4 rounded-full bg-action px-5 py-2.5 font-semibold text-white hover:bg-action-dark"
        >
          Try again
        </button>
      </Message>
    )
  }
  if (!session.user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (roles && !roles.includes(session.user.role)) {
    return (
      <Message title="You do not have access to this page">
        <p>Ask a system administrator if you need it for your work.</p>
      </Message>
    )
  }
  return <Outlet />
}
