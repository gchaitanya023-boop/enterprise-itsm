import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import type { IncidentDetail } from '../incident'
import { input, secondaryButton } from './styles'

type Props = { incident: IncidentDetail; onSaved: () => void }

/** Lets IT staff flag an open incident that needs a manager's attention. */
export default function Escalate({ incident, onSaved }: Props) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await api.post(`/incidents/${incident.id}/escalate`, { reason })
      onSaved()
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      className="space-y-3 border border-line bg-white p-5"
    >
      <h2 className="text-xl">Escalate</h2>
      <label className="block font-semibold">
        Why does this need attention?
        <input
          required
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          className={`${input} mt-1`}
        />
      </label>
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <button disabled={busy} className={secondaryButton}>
        {busy ? 'Escalating…' : 'Escalate incident'}
      </button>
    </form>
  )
}
