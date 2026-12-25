import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import { when } from '../incident'
import type { IncidentDetail } from '../incident'
import { input, primaryButton } from './styles'

type Props = { incident: IncidentDetail; staff: boolean; onSaved: () => void }

export default function Comments({ incident, staff, onSaved }: Props) {
  const [body, setBody] = useState('')
  const [internal, setInternal] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await api.post(`/incidents/${incident.id}/comments`, { body, is_internal: internal })
      setBody('')
      onSaved()
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  return (
    <section>
      <h2 className="text-xl">Comments</h2>
      {incident.comments.length === 0 && <p className="mt-2 text-muted">No comments yet.</p>}
      <ul className="mt-3 space-y-3">
        {incident.comments.map((comment) => (
          <li
            key={comment.id}
            className={`border border-line p-4 ${comment.is_internal ? 'bg-tag/20' : 'bg-white'}`}
          >
            <p className="text-sm text-muted">
              <span className="font-semibold text-ink">{comment.author.full_name}</span>{' '}
              {when(comment.created_at)}
              {comment.is_internal && (
                <strong className="ml-2 text-ink">Internal note, hidden from the employee</strong>
              )}
            </p>
            <p className="mt-1 break-words whitespace-pre-wrap">{comment.body}</p>
          </li>
        ))}
      </ul>

      {incident.status !== 'closed' && (
        <form onSubmit={(event) => void submit(event)} className="mt-4 space-y-3">
          <label className="block font-semibold">
            Add a comment
            <textarea
              required
              rows={3}
              maxLength={5000}
              value={body}
              onChange={(event) => setBody(event.target.value)}
              className={`${input} mt-1`}
            />
          </label>
          {staff && (
            <label className="flex items-center gap-3">
              <input
                type="checkbox"
                checked={internal}
                onChange={(event) => setInternal(event.target.checked)}
                className="size-5 accent-action"
              />
              Internal note, for IT staff only
            </label>
          )}
          {error && (
            <p role="alert" className="text-danger">
              {error}
            </p>
          )}
          <button disabled={busy} className={primaryButton}>
            {busy ? 'Adding…' : 'Add comment'}
          </button>
        </form>
      )}
    </section>
  )
}
