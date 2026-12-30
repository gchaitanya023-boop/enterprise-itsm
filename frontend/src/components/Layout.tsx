import { LogOut } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { roleNames } from '../api'
import { useAuth } from '../auth'
import { menu } from '../menu'
import Bell from './Bell'

export default function Layout() {
  const { session, logout } = useAuth()
  const [error, setError] = useState('')
  const user = session.state === 'ready' ? session.user : null
  if (!user) return null

  async function signOut() {
    setError('')
    try {
      await logout()
    } catch {
      setError('You are still signed in. Check your connection and try again.')
    }
  }

  return (
    <div className="mx-auto max-w-[90rem]">
      <header className="px-6 pt-5 sm:px-10">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <p className="mr-auto text-lg font-semibold">Enterprise ITSM</p>
          <div className="min-w-0 text-right leading-tight">
            <p className="truncate font-semibold">{user.full_name}</p>
            <p className="text-sm text-muted">{roleNames[user.role]}</p>
          </div>
          <Bell />
          <button
            type="button"
            onClick={() => void signOut()}
            className="flex items-center gap-2 rounded-full border border-line px-4 py-2 hover:bg-white"
          >
            <LogOut size={16} aria-hidden="true" />
            Sign out
          </button>
          {error && (
            <p role="alert" className="w-full text-right text-danger">
              {error}
            </p>
          )}
        </div>
        <nav aria-label="Main" className="mt-3 flex gap-x-7 overflow-x-auto border-b border-line">
          {menu
            .filter((item) => item.roles.includes(user.role))
            .map(({ to, label }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `border-b-3 py-3 whitespace-nowrap ${
                    isActive
                      ? 'border-action font-semibold text-action'
                      : 'border-transparent text-muted hover:text-ink'
                  }`
                }
              >
                {label}
              </NavLink>
            ))}
        </nav>
      </header>
      <main>
        <Outlet />
      </main>
    </div>
  )
}
