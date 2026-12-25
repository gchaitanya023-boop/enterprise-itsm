import { useCallback } from 'react'
import { useSearchParams } from 'react-router'
import { api } from '../api'
import { actionNames, describe } from '../changes'
import LoadState from '../components/LoadState'
import Pager from '../components/Pager'
import { input } from '../components/styles'
import { useLoad } from '../useLoad'

type Entry = {
  id: number
  created_at: string
  action: string
  actor_name: string | null
  target_name: string | null
  details: Record<string, unknown>
}
type AuditPageData = { items: Entry[]; total: number; page_size: number }

export default function AuditPage() {
  const [params, setParams] = useSearchParams()
  const query = params.toString()
  const page = Number(params.get('page')) || 1
  const kind = params.get('kind') ?? ''

  const load = useCallback(
    async () =>
      (await api.get<AuditPageData>('/audit-logs', { params: new URLSearchParams(query) })).data,
    [query],
  )
  const { data, error, reload } = useLoad(load)

  function go(nextKind: string, nextPage: number) {
    const next = new URLSearchParams()
    if (nextKind) next.set('kind', nextKind)
    if (nextPage > 1) next.set('page', String(nextPage))
    setParams(next)
  }

  return (
    <div className="p-6 sm:p-10">
      <h1 className="text-3xl">Audit log</h1>
      <p className="mt-1 text-muted">Who did what, and when. Entries cannot be edited or deleted.</p>
      <label className="mt-6 block max-w-xs font-semibold">
        Show
        <select
          value={kind}
          onChange={(event) => go(event.target.value, 1)}
          className={`${input} mt-1`}
        >
          <option value="">Everything</option>
          <option value="logins">Sign-ins</option>
          <option value="users">Users</option>
          <option value="departments">Departments</option>
          <option value="teams">Support teams</option>
          <option value="incidents">Incidents</option>
        </select>
      </label>

      {!data ? (
        <LoadState error={error} retry={reload} />
      ) : (
        <>
          <div className="mt-6 overflow-x-auto border border-line bg-white">
            <table className="w-full min-w-3xl text-left">
              <thead className="border-b border-line text-muted">
                <tr>
                  <th className="px-4 py-3 font-semibold">Time</th>
                  <th className="px-4 py-3 font-semibold">Done by</th>
                  <th className="px-4 py-3 font-semibold">Action</th>
                  <th className="px-4 py-3 font-semibold">User affected</th>
                  <th className="px-4 py-3 font-semibold">Details</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((entry) => (
                  <tr key={entry.id} className="border-b border-line align-top last:border-0">
                    <td className="px-4 py-3 whitespace-nowrap">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">{entry.actor_name ?? 'Not signed in'}</td>
                    <td className="px-4 py-3">{actionNames[entry.action] ?? entry.action}</td>
                    <td className="px-4 py-3">{entry.target_name}</td>
                    <td className="px-4 py-3">
                      {describe(entry.details).map((line) => (
                        <div key={line}>{line}</div>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data.items.length === 0 && <p className="p-4">Nothing recorded here yet.</p>}
          </div>
          <Pager
            page={page}
            total={data.total}
            pageSize={data.page_size}
            noun={['entry', 'entries']}
            onChange={(next) => go(kind, next)}
          />
        </>
      )}
    </div>
  )
}
