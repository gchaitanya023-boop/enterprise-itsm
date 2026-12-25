import { useCallback } from 'react'
import { useParams } from 'react-router'
import { api } from '../api'
import type { Team } from '../api'
import { useAuth } from '../auth'
import { actionNames, describe } from '../changes'
import { PriorityBadge, StatusText } from '../components/Badges'
import Comments from '../components/Comments'
import Confirmation from '../components/Confirmation'
import Escalate from '../components/Escalate'
import LoadState from '../components/LoadState'
import SlaText from '../components/SlaText'
import StaffPanel from '../components/StaffPanel'
import { categories, impacts, isStaff, urgencies, when } from '../incident'
import type { IncidentDetail, Person } from '../incident'
import { useLoad } from '../useLoad'

export default function IncidentPage() {
  const { id } = useParams()
  const { session } = useAuth()
  const staff = session.state === 'ready' && !!session.user && isStaff(session.user.role)

  const load = useCallback(async () => {
    const [incident, people, teams] = await Promise.all([
      api.get<IncidentDetail>(`/incidents/${id}`),
      staff ? api.get<Person[]>('/incidents/assignees') : null,
      staff ? api.get<Team[]>('/teams') : null,
    ])
    return { incident: incident.data, people: people?.data ?? [], teams: teams?.data ?? [] }
  }, [id, staff])
  const { data, error, reload } = useLoad(load)

  if (!data) return <LoadState error={error} retry={reload} />
  const { incident, people, teams } = data
  const open = incident.status !== 'resolved' && incident.status !== 'closed'
  const facts = [
    ['Raised by', incident.requester.full_name],
    ['Raised', when(incident.created_at)],
    [
      'IT to respond by',
      incident.responded_at
        ? `Responded ${incident.response_missed ? 'late' : 'in time'}`
        : when(incident.response_due_at),
    ],
    ['IT to resolve by', when(incident.resolve_due_at)],
    ['Support team', incident.team?.name ?? 'None'],
    ['Assigned to', incident.assignee?.full_name ?? 'Nobody yet'],
    ['Category', categories[incident.category]],
    ['Affected', impacts[incident.impact]],
    ['Urgency', urgencies[incident.urgency]],
  ]

  return (
    <div className="max-w-6xl p-6 sm:p-10">
      <p className="text-muted">{incident.number}</p>
      <h1 className="text-3xl break-words">{incident.title}</h1>
      <p className="mt-3 flex flex-wrap items-center gap-4">
        <PriorityBadge priority={incident.priority} />
        <StatusText status={incident.status} />
        <SlaText incident={incident} />
        {incident.escalated_at && <strong className="text-danger">Escalated</strong>}
      </p>

      <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_20rem]">
        <div className="min-w-0 space-y-10">
          <section>
            <h2 className="text-xl">What happened</h2>
            <p className="mt-2 break-words whitespace-pre-wrap">{incident.description}</p>
          </section>
          {incident.resolution && (
            <section className="border-l-4 border-action bg-white p-4">
              <h2 className="text-xl">How it was resolved</h2>
              <p className="mt-2 break-words whitespace-pre-wrap">{incident.resolution}</p>
            </section>
          )}
          <Comments incident={incident} staff={staff} onSaved={reload} />
          <section>
            <h2 className="text-xl">History</h2>
            <ul className="mt-3 border-t border-line">
              {incident.history.map((entry) => (
                <li key={entry.id} className="border-b border-line py-3">
                  <p>
                    {actionNames[entry.action] ?? entry.action}
                    <span className="text-muted">
                      {' '}
                      by {entry.actor_name ?? 'the system'}, {when(entry.created_at)}
                    </span>
                  </p>
                  {describe(entry.details).map((line) => (
                    <p key={line} className="text-sm break-words text-muted">
                      {line}
                    </p>
                  ))}
                </li>
              ))}
            </ul>
          </section>
        </div>

        <div className="space-y-6">
          {staff && open && (
            <StaffPanel
              key={incident.version}
              incident={incident}
              people={people}
              teams={teams}
              onSaved={reload}
            />
          )}
          {staff && open && !incident.escalated_at && (
            <Escalate incident={incident} onSaved={reload} />
          )}
          {incident.status === 'resolved' && (
            <Confirmation incident={incident} onSaved={reload} />
          )}
          <dl className="space-y-3">
            {facts.map(([name, value]) => (
              <div key={name}>
                <dt className="text-sm text-muted">{name}</dt>
                <dd className="break-words">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  )
}
