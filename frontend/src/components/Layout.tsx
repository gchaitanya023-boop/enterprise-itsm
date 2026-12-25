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
    <div className="min-h-screen md:grid md:grid-cols-[15rem_1fr]">
      <aside className="bg-pine text-white md:min-h-screen">
        <p className="px-5 pt-5 pb-3 font-display text-lg font-semibold md:pb-8">
          Enterprise ITSM
        </p>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col">
          {menu
            .filter((item) => item.roles.includes(user.role))
            .map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded px-3 py-2 whitespace-nowrap ${
                    isActive ? 'bg-tag font-semibold text-ink' : 'hover:bg-pine-light'
                  }`
                }
              >
                <Icon size={18} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
        </nav>
      </aside>

      <div className="min-w-0">
        <header className="flex flex-wrap items-center justify-end gap-x-5 gap-y-2 border-b border-line bg-white px-6 py-3">
          <div className="min-w-0 text-right leading-tight">
            <p className="truncate font-semibold">{user.full_name}</p>
            <p className="text-sm text-muted">{roleNames[user.role]}</p>
          </div>
          <Bell />
          <button
            onClick={() => void signOut()}
            className="flex items-center gap-2 rounded border border-line px-3 py-2 hover:bg-mist"
          >
            <LogOut size={16} aria-hidden="true" />
            Sign out
          </button>
          {error && (
            <p role="alert" className="w-full text-right text-danger">
              {error}
            </p>
          )}
        </header>
        <main>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
