import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, explain } from '../api'
import type { Team } from '../api'
import { categories, priorities, statuses } from '../incident'
import type { IncidentDetail, Person, Status } from '../incident'
import Select from './Select'
import { input, primaryButton } from './styles'

type Props = { incident: IncidentDetail; people: Person[]; teams: Team[]; onSaved: () => void }

/** Where IT staff assign, prioritise and resolve an open incident. */
export default function StaffPanel({ incident, people, teams, onSaved }: Props) {
  const [assignee, setAssignee] = useState(String(incident.assignee?.id ?? ''))
  const [team, setTeam] = useState(String(incident.team?.id ?? ''))
  const [priority, setPriority] = useState(incident.priority)
  const [category, setCategory] = useState(incident.category)
  const [status, setStatus] = useState<Status>(incident.status)
  const [resolution, setResolution] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  // Keep the current person in the list, even if they can no longer be chosen.
  const names = new Map(people.map((person) => [String(person.id), person.full_name]))
  if (incident.assignee) names.set(String(incident.assignee.id), incident.assignee.full_name)

  const { new: isNew, in_progress, on_hold, resolved } = statuses
  const choices: Partial<Record<Status, string>> = {
    ...(incident.status === 'new' ? { new: isNew } : {}),
    in_progress,
    on_hold,
    resolved,
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await api.put(`/incidents/${incident.id}`, {
        version: incident.version,
        category,
        priority,
        status,
        assignee_id: Number(assignee) || null,
        team_id: Number(team) || null,
        resolution: status === 'resolved' ? resolution : null,
      })
      onSaved()
    } catch (problem) {
      setError(explain(problem))
    }
    setBusy(false)
  }

  return (
    <form
      onSubmit={(event) => void submit(event)}
      className="space-y-4 border border-line bg-white p-5"
    >
      <h2 className="text-xl">Work on this incident</h2>
      <Select
        label="Support team"
        blank="None"
        value={team}
        options={Object.fromEntries(teams.map(({ id, name }) => [String(id), name]))}
        onChange={setTeam}
      />
      <Select
        label="Assigned to"
        blank="Nobody yet"
        value={assignee}
        options={Object.fromEntries(names)}
        onChange={setAssignee}
      />
      <Select
        label="Status"
        value={status}
        options={choices as Record<Status, string>}
        onChange={setStatus}
      />
      {status === 'resolved' && (
        <label className="block font-semibold">
          How was it resolved?
          <textarea
            required
            rows={4}
            maxLength={5000}
            value={resolution}
            onChange={(event) => setResolution(event.target.value)}
            className={`${input} mt-1`}
          />
        </label>
      )}
      <Select label="Priority" value={priority} options={priorities} onChange={setPriority} />
      <Select label="Category" value={category} options={categories} onChange={setCategory} />
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <button disabled={busy} className={primaryButton}>
        {busy ? 'Saving…' : 'Save changes'}
      </button>
    </form>
  )
}
