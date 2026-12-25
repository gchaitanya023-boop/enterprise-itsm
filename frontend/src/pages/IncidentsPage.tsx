import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api } from '../api'
import { useAuth } from '../auth'
import { PriorityBadge, StatusText } from '../components/Badges'
import LoadState from '../components/LoadState'
import Pager from '../components/Pager'
import Select from '../components/Select'
import SlaText from '../components/SlaText'
import { input, link, primaryButton, secondaryButton } from '../components/styles'
import { isStaff, priorities, statuses, when } from '../incident'
import type { IncidentPage } from '../incident'
import { useLoad } from '../useLoad'

const states = { open: 'All open', ...statuses }
const assignments = { me: 'Me', team: 'My team', nobody: 'Nobody' }
const attentions = { overdue: 'Overdue', escalated: 'Escalated' }
const sorts = { newest: 'Newest first', due: 'Due first' }

export default function IncidentsPage() {
  const { session } = useAuth()
  const staff = session.state === 'ready' && !!session.user && isStaff(session.user.role)
  const [params, setParams] = useSearchParams()
  const query = params.toString()
  const page = Number(params.get('page')) || 1
  const [search, setSearch] = useState(params.get('search') ?? '')

  const load = useCallback(
    async () =>
      (await api.get<IncidentPage>('/incidents', { params: new URLSearchParams(query) })).data,
    [query],
  )
  const { data, error, reload } = useLoad(load)

  function change(name: string, value: string) {
    const next = new URLSearchParams(params)
    if (name !== 'page') next.delete('page')
    if (value) next.set(name, value)
    else next.delete(name)
    setParams(next)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    change('search', search.trim())
  }

  return (
    <div className="p-6 sm:p-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl">{staff ? 'Incidents' : 'My incidents'}</h1>
        <Link to="/incidents/new" className={primaryButton}>
          Raise incident
        </Link>
      </div>

      <div className="mt-6 flex flex-wrap items-end gap-4">
        <form onSubmit={submit} role="search" className="flex items-end gap-2">
          <label className="font-semibold">
            Number or title
            <input
              type="search"
              maxLength={100}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className={`${input} mt-1`}
            />
          </label>
          <button className={secondaryButton}>Search</button>
        </form>
        <Select
          label="Status"
          blank="All"
          value={(params.get('state') ?? '') as keyof typeof states}
          options={states}
          onChange={(value) => change('state', value)}
        />
        <Select
          label="Priority"
          blank="All"
          value={(params.get('priority') ?? '') as keyof typeof priorities}
          options={priorities}
          onChange={(value) => change('priority', value)}
        />
        {staff && (
          <>
            <Select
              label="Assigned to"
              blank="Anyone"
              value={(params.get('assigned') ?? '') as keyof typeof assignments}
              options={assignments}
              onChange={(value) => change('assigned', value)}
            />
            <Select
              label="Needs attention"
              blank="All"
              value={(params.get('attention') ?? '') as keyof typeof attentions}
              options={attentions}
              onChange={(value) => change('attention', value)}
            />
            <Select
              label="Sort by"
              value={(params.get('sort') ?? 'newest') as keyof typeof sorts}
              options={sorts}
              onChange={(value) => change('sort', value)}
            />
          </>
        )}
      </div>

      {!data ? (
        <LoadState error={error} retry={reload} />
      ) : data.items.length === 0 ? (
        <p className="mt-8">
          {query
            ? 'No incidents match. Change the search or filters.'
            : 'No incidents yet. If something is not working, raise one.'}
        </p>
      ) : (
        <>
          <div className="mt-6 overflow-x-auto border border-line bg-white">
            <table className="w-full min-w-5xl text-left">
              <thead className="border-b border-line text-muted">
                <tr>
                  <th className="px-4 py-3 font-semibold">Incident</th>
                  <th className="px-4 py-3 font-semibold">Priority</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Time limit</th>
                  {staff && <th className="px-4 py-3 font-semibold">Raised by</th>}
                  <th className="px-4 py-3 font-semibold">Assigned to</th>
                  <th className="px-4 py-3 font-semibold">Raised</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((incident) => (
                  <tr key={incident.id} className="border-b border-line last:border-0">
                    <td className="max-w-sm px-4 py-3 break-words">
                      <Link to={`/incidents/${incident.id}`} className={link}>
                        {incident.title}
                      </Link>
                      <div className="text-sm text-muted">
                        {incident.number}
                        {incident.escalated_at && (
                          <strong className="ml-2 text-danger">Escalated</strong>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <PriorityBadge priority={incident.priority} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StatusText status={incident.status} />
                    </td>
                    <td className="px-4 py-3">
                      <SlaText incident={incident} />
                    </td>
                    {staff && <td className="px-4 py-3">{incident.requester.full_name}</td>}
                    <td className="px-4 py-3">
                      {incident.assignee?.full_name ?? 'Nobody yet'}
                      {incident.team && (
                        <div className="text-sm text-muted">{incident.team.name}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">{when(incident.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager
            page={page}
            total={data.total}
            pageSize={data.page_size}
            noun={['incident', 'incidents']}
            onChange={(next) => change('page', String(next))}
          />
        </>
      )}
    </div>
  )
}
