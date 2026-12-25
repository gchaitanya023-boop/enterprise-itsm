import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, explain } from '../api'
import Select from '../components/Select'
import { input, primaryButton, secondaryButton } from '../components/styles'
import { categories, impacts, urgencies } from '../incident'
import type { Category, Impact, IncidentDetail, Urgency } from '../incident'

export default function NewIncidentPage() {
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [category, setCategory] = useState<Category | ''>('')
  const [impact, setImpact] = useState<Impact>('person')
  const [urgency, setUrgency] = useState<Urgency>('medium')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const body = { title, description, category, impact, urgency }
      const { data } = await api.post<IncidentDetail>('/incidents', body)
      void navigate(`/incidents/${data.id}`)
    } catch (problem) {
      setError(explain(problem))
      setBusy(false)
    }
  }

  return (
    <div className="max-w-xl p-6 sm:p-10">
      <h1 className="text-3xl">Raise an incident</h1>
      <p className="mt-1 text-muted">Tell IT what is not working.</p>
      <form onSubmit={(event) => void submit(event)} className="mt-6 space-y-5">
        <label className="block font-semibold">
          What is the problem?
          <input
            required
            minLength={5}
            maxLength={150}
            placeholder="VPN does not connect"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            className={`${input} mt-1`}
          />
        </label>
        <Select
          label="What is it about?"
          blank="Choose one"
          required
          value={category}
          options={categories}
          onChange={setCategory}
        />
        <label className="block font-semibold">
          What happened, and what have you tried?
          <textarea
            required
            rows={6}
            maxLength={5000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className={`${input} mt-1`}
          />
        </label>
        <Select
          label="Who is affected?"
          value={impact}
          options={impacts}
          onChange={setImpact}
        />
        <Select
          label="Can you still work?"
          value={urgency}
          options={urgencies}
          onChange={setUrgency}
        />
        <p className="text-muted">
          The last two answers set the priority. Do not include passwords.
        </p>
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        <div className="flex gap-3">
          <button disabled={busy} className={primaryButton}>
            {busy ? 'Raising…' : 'Raise incident'}
          </button>
          <Link to="/incidents" className={secondaryButton}>
            Cancel
          </Link>
        </div>
      </form>
    </div>
  )
}
