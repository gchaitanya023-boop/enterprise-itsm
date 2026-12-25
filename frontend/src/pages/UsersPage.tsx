import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { api, roleNames } from '../api'
import type { Department, UserPage } from '../api'
import LoadState from '../components/LoadState'
import { input, link, primaryButton, secondaryButton } from '../components/styles'
import { useLoad } from '../useLoad'

export default function UsersPage() {
  // The filters live in the address, so Back and Refresh keep them.
  const [params, setParams] = useSearchParams()
  const query = params.toString()
  const page = Number(params.get('page')) || 1
  const [search, setSearch] = useState(params.get('search') ?? '')
  const location = useLocation()
  const notice = (location.state as { notice?: string } | null)?.notice

  const load = useCallback(async () => {
    const [users, departments] = await Promise.all([
      api.get<UserPage>('/users', { params: new URLSearchParams(query) }),
      api.get<Department[]>('/departments'),
    ])
    return {
      ...users.data,
      departments: new Map(departments.data.map(({ id, name }) => [id, name])),
    }
  }, [query])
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

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1

  return (
    <div className="p-6 sm:p-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl">Users</h1>
        <Link to="/users/new" className={primaryButton}>
          Add user
        </Link>
      </div>
      {notice && (
        <p role="status" className="mt-4 border-l-4 border-action bg-white px-4 py-3">
          {notice}
        </p>
      )}

      <div className="mt-6 flex flex-wrap items-end gap-4">
        <form onSubmit={submit} role="search" className="flex items-end gap-2">
          <label className="font-semibold">
            Name or email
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
        <label className="font-semibold">
          Role
          <select
            value={params.get('role') ?? ''}
            onChange={(event) => change('role', event.target.value)}
            className={`${input} mt-1`}
          >
            <option value="">All roles</option>
            {Object.entries(roleNames).map(([role, name]) => (
              <option key={role} value={role}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label className="font-semibold">
          Status
          <select
            value={params.get('active') ?? ''}
            onChange={(event) => change('active', event.target.value)}
            className={`${input} mt-1`}
          >
            <option value="">All</option>
            <option value="true">Active</option>
            <option value="false">Deactivated</option>
          </select>
        </label>
      </div>

      {!data ? (
        <LoadState error={error} retry={reload} />
      ) : data.items.length === 0 ? (
        <p className="mt-8">No users match. Change the search or filters.</p>
      ) : (
        <div className="mt-6 overflow-x-auto border border-line bg-white">
          <table className="w-full min-w-2xl text-left">
            <thead className="border-b border-line text-muted">
              <tr>
                <th className="px-4 py-3 font-semibold">Name</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Department</th>
                <th className="px-4 py-3 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((user) => (
                <tr key={user.id} className="border-b border-line last:border-0">
                  <td className="px-4 py-3">
                    <Link to={`/users/${user.id}`} className={link}>
                      {user.full_name}
                    </Link>
                    <div className="text-sm text-muted">{user.email}</div>
                  </td>
                  <td className="px-4 py-3">{roleNames[user.role]}</td>
                  <td className="px-4 py-3">
                    {user.department_id
                      ? data.departments.get(user.department_id)
                      : 'No department'}
                  </td>
                  <td className="px-4 py-3">
                    {user.is_active ? (
                      'Active'
                    ) : (
                      <span className="rounded bg-mist px-2 py-1 text-muted">Deactivated</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <p className="mr-auto text-muted">
            {data.total === 1 ? '1 user' : `${data.total} users`}, page {page} of {pages}
          </p>
          <button
            disabled={page <= 1}
            onClick={() => change('page', String(page - 1))}
            className={secondaryButton}
          >
            Previous
          </button>
          <button
            disabled={page >= pages}
            onClick={() => change('page', String(page + 1))}
            className={secondaryButton}
          >
            Next
          </button>
        </div>
      )}
    </div>
  )
}
