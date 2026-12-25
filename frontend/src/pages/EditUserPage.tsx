import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api, explain } from '../api'
import type { Department, Team, UserDetail } from '../api'
import { useAuth } from '../auth'
import LoadState from '../components/LoadState'
import { input, primaryButton, secondaryButton } from '../components/styles'
import UserFields from '../components/UserFields'
import { useLoad } from '../useLoad'

export default function EditUserPage() {
  const { id } = useParams()
  const load = useCallback(async () => {
    const [user, departments, teams] = await Promise.all([
      api.get<UserDetail>(`/users/${id}`),
      api.get<Department[]>('/departments'),
      api.get<Team[]>('/teams'),
    ])
    return { user: user.data, departments: departments.data, teams: teams.data }
  }, [id])
  const { data, error, reload } = useLoad(load)

  if (!data) return <LoadState error={error} retry={reload} />
  return (
    <div className="max-w-xl p-6 sm:p-10">
      <h1 className="text-3xl break-words">Edit {data.user.full_name}</h1>
      <p className="mt-1 break-words text-muted">{data.user.email}</p>
      <DetailsForm key={data.user.id} {...data} />
      <PasswordForm key={`password-${data.user.id}`} user={data.user} />
    </div>
  )
}

type DetailsProps = { user: UserDetail; departments: Department[]; teams: Team[] }

function DetailsForm({ user, departments, teams }: DetailsProps) {
  const { session, updateUser } = useAuth()
  const isYou = session.state === 'ready' && session.user?.id === user.id
  const navigate = useNavigate()
  const [values, setValues] = useState({
    full_name: user.full_name,
    role: user.role,
    department_id: user.department_id,
    team_id: user.team_id,
  })
  const [active, setActive] = useState(user.is_active)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const { data } = await api.put<UserDetail>(`/users/${user.id}`, {
        ...values,
        is_active: active,
      })
      if (isYou) updateUser(data)
      void navigate('/users', { state: { notice: `${data.full_name} was updated.` } })
    } catch (problem) {
      setError(explain(problem))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="mt-6 space-y-5">
      <UserFields
        values={values}
        onChange={setValues}
        departments={departments}
        teams={teams}
        roleLocked={isYou}
      />
      <label className="flex items-center gap-3 font-semibold">
        <input
          type="checkbox"
          checked={active}
          disabled={isYou}
          onChange={(event) => setActive(event.target.checked)}
          className="size-5 accent-action"
        />
        Can sign in
      </label>
      {isYou && (
        <p className="text-muted">
          This is your account. Another administrator must change your role or deactivate you.
        </p>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <div className="flex gap-3">
        <button disabled={busy} className={primaryButton}>
          {busy ? 'Saving…' : 'Save changes'}
        </button>
        <Link to="/users" className={secondaryButton}>
          Cancel
        </Link>
      </div>
    </form>
  )
}

function PasswordForm({ user }: { user: UserDetail }) {
  const [password, setPassword] = useState('')
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setDone(false)
    setError('')
    setBusy(true)
    try {
      await api.post(`/users/${user.id}/password`, { password })
      setPassword('')
      setDone(true)
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      className="mt-12 space-y-4 border-t border-line pt-8"
    >
      <h2 className="text-xl">Reset password</h2>
      <p className="text-muted">
        This signs {user.full_name} out on every device. Give them the new password privately.
      </p>
      <label className="block font-semibold">
        New password (at least 12 characters)
        <input
          type="password"
          required
          minLength={12}
          maxLength={128}
          autoComplete="new-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={`${input} mt-1`}
        />
      </label>
      {done && <p role="status">Password was reset.</p>}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <button disabled={busy} className={secondaryButton}>
        {busy ? 'Resetting…' : 'Reset password'}
      </button>
    </form>
  )
}
