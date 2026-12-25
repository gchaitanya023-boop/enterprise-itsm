import { useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { statusOf } from '../api'
import { useAuth } from '../auth'

function explain(error: unknown): string {
  const status = statusOf(error)
  if (status === 401) return 'Email or password is incorrect.'
  if (status === 422) return 'Enter a valid email address and password.'
  return 'Cannot reach the server. Check that it is running, then try again.'
}

const field =
  'mt-1 w-full rounded border border-muted bg-white px-3 py-2.5 focus:border-action'

export default function LoginPage() {
  const { session, login } = useAuth()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (session.state === 'ready' && session.user) {
    // Return to the page they first asked for.
    const from = (location.state as { from?: string } | null)?.from
    return <Navigate to={from ?? '/'} replace />
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await login(email, password)
    } catch (problem) {
      setError(explain(problem))
      setPassword('')
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col justify-center bg-white px-6 py-12 sm:px-16">
        <div className="w-full max-w-sm">
          <p className="font-display text-lg font-semibold text-action">Enterprise ITSM</p>
          <h1 className="mt-8 text-3xl">Sign in</h1>
          <form onSubmit={(event) => void submit(event)} className="mt-6 space-y-5">
            <label className="block font-semibold">
              Work email
              <input
                type="email"
                autoComplete="username"
                required
                maxLength={254}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className={`${field} font-normal`}
              />
            </label>
            <label className="block font-semibold">
              Password
              <input
                type="password"
                autoComplete="current-password"
                required
                maxLength={128}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className={`${field} font-normal`}
              />
            </label>
            {error && (
              <p role="alert" className="text-danger">
                {error}
              </p>
            )}
            <button
              disabled={busy}
              className="w-full rounded bg-action px-4 py-3 font-semibold text-white hover:bg-action-dark disabled:opacity-60"
            >
              {busy ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
          <p className="mt-6 text-muted">
            No account? A system administrator can create one for you.
          </p>
        </div>
      </div>

      {/* A support ticket, with the notches of a torn-off stub. */}
      <div className="hidden items-center justify-center bg-pine p-12 lg:flex">
        <div className="relative w-full max-w-md -rotate-3 rounded-lg bg-tag text-ink">
          <p className="px-10 pt-12 pb-10 font-display text-4xl leading-tight font-semibold">
            Something not working? Tell IT, and follow it until it is fixed.
          </p>
          <div className="relative border-t-2 border-dashed border-pine px-10 py-7">
            <span className="absolute -top-4 -left-4 size-8 rounded-full bg-pine" />
            <span className="absolute -top-4 -right-4 size-8 rounded-full bg-pine" />
            <p>For laptops, VPN, email, network, software and access.</p>
          </div>
        </div>
      </div>
    </main>
  )
}
