import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, explain } from '../api'
import type { Department, Team, UserDetail } from '../api'
import LoadState from '../components/LoadState'
import { input, primaryButton, secondaryButton } from '../components/styles'
import UserFields from '../components/UserFields'
import type { UserValues } from '../components/UserFields'
import { useLoad } from '../useLoad'

const loadChoices = async () => {
  const [departments, teams] = await Promise.all([
    api.get<Department[]>('/departments'),
    api.get<Team[]>('/teams'),
  ])
  return { departments: departments.data, teams: teams.data }
}

export default function NewUserPage() {
  const { data: choices, error: loadError, reload } = useLoad(loadChoices)
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [values, setValues] = useState<UserValues>({
    full_name: '',
    role: 'employee',
    department_id: null,
    team_id: null,
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (!choices) return <LoadState error={loadError} retry={reload} />

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const { data } = await api.post<UserDetail>('/users', { ...values, email, password })
      void navigate('/users', { state: { notice: `${data.full_name} was added.` } })
    } catch (problem) {
      setError(explain(problem))
      setBusy(false)
    }
  }

  return (
    <div className="max-w-xl p-6 sm:p-10">
      <h1 className="text-3xl">Add user</h1>
      <form onSubmit={(event) => void submit(event)} className="mt-6 space-y-5">
        <label className="block font-semibold">
          Work email
          <input
            type="email"
            required
            maxLength={254}
            autoComplete="off"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={`${input} mt-1`}
          />
        </label>
        <UserFields values={values} onChange={setValues} {...choices} />
        <div>
          <label className="block font-semibold">
            First password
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
          <p className="mt-1 text-sm text-muted">
            At least 12 characters. Give it to the user privately.
          </p>
        </div>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        <div className="flex gap-3">
          <button disabled={busy} className={primaryButton}>
            {busy ? 'Adding…' : 'Add user'}
          </button>
          <Link to="/users" className={secondaryButton}>
            Cancel
          </Link>
        </div>
      </form>
    </div>
  )
}
