import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import type { Named } from '../api'
import LoadState from './LoadState'
import { input, primaryButton, secondaryButton } from './styles'
import { useLoad } from '../useLoad'

type Props = { path: string; newLabel: string; empty: string; onChanged?: () => void }

/** A list of names that administrators can add to and rename. */
export default function NameList({ path, newLabel, empty, onChanged }: Props) {
  const load = useCallback(async () => (await api.get<Named[]>(path)).data, [path])
  const { data, error: loadError, reload } = useLoad(load)
  const [name, setName] = useState('')
  const [editing, setEditing] = useState<Named | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(event: FormEvent, request: () => Promise<unknown>, done: () => void) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await request()
      done()
      reload()
      onChanged?.()
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  if (!data) return <LoadState error={loadError} retry={reload} />

  return (
    <div>
      <form
        onSubmit={(event) =>
          void save(event, () => api.post(path, { name }), () => setName(''))
        }
        className="mt-6 flex items-end gap-3"
      >
        <label className="grow font-semibold">
          {newLabel}
          <input
            required
            maxLength={100}
            value={name}
            onChange={(event) => setName(event.target.value)}
            className={`${input} mt-1`}
          />
        </label>
        <button disabled={busy} className={primaryButton}>
          Add
        </button>
      </form>
      {error && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}

      {data.length === 0 ? (
        <p className="mt-8">{empty}</p>
      ) : (
        <ul className="mt-8 border-t border-line">
          {data.map((item) => (
            <li key={item.id} className="border-b border-line py-3">
              {editing?.id === item.id ? (
                <form
                  onSubmit={(event) =>
                    void save(
                      event,
                      () => api.put(`${path}/${editing.id}`, { name: editing.name }),
                      () => setEditing(null),
                    )
                  }
                  className="flex flex-wrap gap-3"
                >
                  <input
                    aria-label={`New name for ${item.name}`}
                    autoFocus
                    required
                    maxLength={100}
                    value={editing.name}
                    onChange={(event) => setEditing({ ...editing, name: event.target.value })}
                    className={`${input} max-w-xs`}
                  />
                  <button disabled={busy} className={primaryButton}>
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditing(null)}
                    className={secondaryButton}
                  >
                    Cancel
                  </button>
                </form>
              ) : (
                <div className="flex items-center justify-between gap-3">
                  <span className="min-w-0 break-words">{item.name}</span>
                  <button
                    aria-label={`Rename ${item.name}`}
                    onClick={() => setEditing(item)}
                    className={secondaryButton}
                  >
                    Rename
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
