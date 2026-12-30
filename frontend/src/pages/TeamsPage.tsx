import { useCallback, useState } from 'react'
import { api, explain } from '../api'
import type { Team } from '../api'
import LoadState from '../components/LoadState'
import NameList from '../components/NameList'
import Select from '../components/Select'
import { categories } from '../incident'
import type { Category } from '../incident'
import { useLoad } from '../useLoad'

type RouteItem = { category: Category; team_id: number | null }

export default function TeamsPage() {
  // Changing the list of teams also refreshes the choices below it.
  const [version, setVersion] = useState(0)
  const changed = useCallback(() => setVersion((count) => count + 1), [])

  return (
    <div className="max-w-2xl p-6 sm:p-10">
      <h1 className="text-5xl">Support teams</h1>
      <NameList
        path="/teams"
        newLabel="New team"
        empty="No teams yet. Add the first one above."
        onChanged={changed}
      />
      <Routes key={version} />
    </div>
  )
}

const loadRoutes = async () => {
  const [routes, teams] = await Promise.all([
    api.get<RouteItem[]>('/teams/routes'),
    api.get<Team[]>('/teams'),
  ])
  return { routes: routes.data, teams: teams.data }
}

function Routes() {
  const { data, error: loadError, reload } = useLoad(loadRoutes)
  const [error, setError] = useState('')

  if (!data) return <LoadState error={loadError} retry={reload} />
  const options = Object.fromEntries(data.teams.map(({ id, name }) => [String(id), name]))

  async function change(category: Category, team: string) {
    setError('')
    try {
      await api.put('/teams/routes', { category, team_id: Number(team) || null })
    } catch (problem) {
      setError(explain(problem))
    }
    reload()
  }

  return (
    <section className="mt-12">
      <h2 className="text-xl">Who gets new incidents?</h2>
      <p className="mt-1 text-muted">Changes are saved straight away.</p>
      {error && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {data.routes.map(({ category, team_id }) => (
          <Select
            key={category}
            label={categories[category]}
            blank="No team"
            value={String(team_id ?? '')}
            options={options}
            onChange={(team) => void change(category, team)}
          />
        ))}
      </div>
    </section>
  )
}
