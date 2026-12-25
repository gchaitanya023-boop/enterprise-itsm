import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import { input, primaryButton } from './styles'

const empty = { current: '', chosen: '', repeated: '' }
const fields = [
  ['current', 'Current password', 'current-password', 1],
  ['chosen', 'New password (at least 12 characters)', 'new-password', 12],
  ['repeated', 'Repeat new password', 'new-password', 12],
] as const

export default function ChangePassword() {
  const [values, setValues] = useState(empty)
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setDone(false)
    setError('')
    if (values.chosen !== values.repeated) {
      setError('The new passwords do not match.')
      return
    }
    setBusy(true)
    try {
      await api.post('/auth/password', {
        current_password: values.current,
        new_password: values.chosen,
      })
      setValues(empty)
      setDone(true)
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="mt-12 max-w-sm space-y-4">
      <h2 className="text-xl">Change password</h2>
      {fields.map(([name, label, autoComplete, minLength]) => (
        <label key={name} className="block font-semibold">
          {label}
          <input
            type="password"
            required
            minLength={minLength}
            maxLength={128}
            autoComplete={autoComplete}
            value={values[name]}
            onChange={(event) => setValues({ ...values, [name]: event.target.value })}
            className={`${input} mt-1`}
          />
        </label>
      ))}
      {done && <p role="status">Password was changed. Your other devices are signed out.</p>}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <button disabled={busy} className={primaryButton}>
        {busy ? 'Changing…' : 'Change password'}
      </button>
    </form>
  )
}
