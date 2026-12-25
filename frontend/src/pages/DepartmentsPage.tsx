import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import type { Department } from '../api'
import LoadState from '../components/LoadState'
import { input, primaryButton, secondaryButton } from '../components/styles'
import { useLoad } from '../useLoad'

const loadDepartments = async () => (await api.get<Department[]>('/departments')).data

export default function DepartmentsPage() {
  const { data, error: loadError, reload } = useLoad(loadDepartments)
  const [name, setName] = useState('')
  const [editing, setEditing] = useState<Department | null>(null)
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
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  if (!data) return <LoadState error={loadError} retry={reload} />

  return (
    <div className="max-w-2xl p-6 sm:p-10">
      <h1 className="text-3xl">Departments</h1>
      <form
        onSubmit={(event) =>
          void save(event, () => api.post('/departments', { name }), () => setName(''))
        }
        className="mt-6 flex items-end gap-3"
      >
        <label className="grow font-semibold">
          New department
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
        <p className="mt-8">No departments yet. Add the first one above.</p>
      ) : (
        <ul className="mt-8 border-t border-line">
          {data.map((department) => (
            <li key={department.id} className="border-b border-line py-3">
              {editing?.id === department.id ? (
                <form
                  onSubmit={(event) =>
                    void save(
                      event,
                      () => api.put(`/departments/${editing.id}`, { name: editing.name }),
                      () => setEditing(null),
                    )
                  }
                  className="flex flex-wrap gap-3"
                >
                  <input
                    aria-label={`New name for ${department.name}`}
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
                  <span className="min-w-0 break-words">{department.name}</span>
                  <button
                    aria-label={`Rename ${department.name}`}
                    onClick={() => setEditing(department)}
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
