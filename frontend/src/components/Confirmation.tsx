import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import type { IncidentDetail } from '../incident'
import { input, primaryButton, secondaryButton } from './styles'

type Props = { incident: IncidentDetail; onSaved: () => void }

/** Shown on a resolved incident: did the fix work? */
export default function Confirmation({ incident, onSaved }: Props) {
  const [reopening, setReopening] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function send(action: 'close' | 'reopen', body?: { reason: string }) {
    setError('')
    setBusy(true)
    try {
      await api.post(`/incidents/${incident.id}/${action}`, body)
      onSaved()
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void send('reopen', { reason })
  }

  return (
    <section className="space-y-4 border border-line bg-white p-5">
      <h2 className="text-xl">Is it fixed?</h2>
      {reopening ? (
        <form onSubmit={submit} className="space-y-4">
          <label className="block font-semibold">
            What is still wrong?
            <textarea
              required
              autoFocus
              rows={3}
              maxLength={5000}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              className={`${input} mt-1`}
            />
          </label>
          <div className="flex gap-3">
            <button disabled={busy} className={primaryButton}>
              Reopen incident
            </button>
            <button type="button" onClick={() => setReopening(false)} className={secondaryButton}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-3">
          <button disabled={busy} onClick={() => void send('close')} className={primaryButton}>
            Yes, close it
          </button>
          <button
            disabled={busy}
            onClick={() => setReopening(true)}
            className={secondaryButton}
          >
            No, reopen it
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </section>
  )
}
