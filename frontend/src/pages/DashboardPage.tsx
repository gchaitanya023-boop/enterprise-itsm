import { Link } from 'react-router'
import { api } from '../api'
import LoadState from '../components/LoadState'
import { secondaryButton } from '../components/styles'
import TrendChart from '../components/TrendChart'
import type { Day } from '../components/TrendChart'
import WaterLevel from '../components/WaterLevel'
import { categories, priorities, statuses } from '../incident'
import type { Category, Priority, Status } from '../incident'
import { useLoad } from '../useLoad'

type Dashboard = {
  open: number
  unassigned: number
  overdue: number
  escalated: number
  resolved: number
  sla_met_percent: number | null
  average_hours: number | null
  open_by_status: Partial<Record<Status, number>>
  open_by_priority: Record<Priority, number>
  open_by_category: Record<Category, number>
  last_days: Day[]
}

const loadDashboard = async () => (await api.get<Dashboard>('/dashboard')).data

export default function DashboardPage() {
  const { data, error, reload } = useLoad(loadDashboard)
  if (!data) return <LoadState error={error} retry={reload} />

  return (
    <div className="p-6 sm:p-10">
      <div className="grid items-center gap-10 md:grid-cols-2">
        <div>
          <h1 className="text-5xl xl:text-7xl">
            {data.open} {data.open === 1 ? 'ticket' : 'tickets'} still open
          </h1>
          <p className="mt-6 max-w-md text-xl">
            {data.resolved === 0 ? (
              'Nothing was resolved in the last 30 days.'
            ) : (
              <>
                {data.resolved} resolved in the last 30 days,{' '}
                <strong>{data.sla_met_percent}% in time</strong>. On average it took {data.average_hours} hours, not counting time on hold.
              </>
            )}
          </p>
          <button type="button" onClick={reload} className={`${secondaryButton} mt-8`}>
            Refresh
          </button>
        </div>
        <div className="mx-auto w-full max-w-lg">
          <WaterLevel percent={data.resolved === 0 ? null : data.sla_met_percent} />
        </div>
      </div>

      <div className="mt-12 grid grid-cols-2 gap-x-10 gap-y-6 lg:grid-cols-4">
        <Total label="Open" value={data.open} to="/incidents?state=open" />
        <Total label="Overdue" value={data.overdue} to="/incidents?attention=overdue" urgent />
        <Total
          label="Not assigned"
          value={data.unassigned}
          to="/incidents?state=open&assigned=nobody"
        />
        <Total label="Escalated" value={data.escalated} to="/incidents?attention=escalated" />
      </div>

      <div className="mt-16 grid gap-12 lg:grid-cols-3">
        <Bars title="By status" values={data.open_by_status} names={statuses} />
        <Bars title="By priority" values={data.open_by_priority} names={priorities} />
        <Bars title="By category" values={data.open_by_category} names={categories} />
      </div>

      <h2 className="mt-16 text-xl">Raised and resolved each day</h2>
      <div className="mt-4">
        <TrendChart days={data.last_days} />
        <details className="mt-3">
          <summary className="cursor-pointer text-action">Show as a table</summary>
          <table className="mt-3 text-left">
            <thead className="text-muted">
              <tr>
                <th className="pr-8 font-semibold">Day</th>
                <th className="pr-8 font-semibold">Raised</th>
                <th className="font-semibold">Resolved</th>
              </tr>
            </thead>
            <tbody>
              {data.last_days.map((entry) => (
                <tr key={entry.day}>
                  <td className="pr-8">{entry.day}</td>
                  <td className="pr-8">{entry.raised}</td>
                  <td>{entry.resolved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </div>
    </div>
  )
}

type TotalProps = { label: string; value: number; to: string; urgent?: boolean }

/** A number that opens the incidents it counts. */
function Total({ label, value, to, urgent }: TotalProps) {
  return (
    <Link to={to} className="border-t border-line pt-4 hover:border-action">
      <span className="block text-muted">{label}</span>
      <span
        className={`text-5xl font-light ${urgent && value > 0 ? 'text-danger' : ''}`}
      >
        {value}
      </span>
    </Link>
  )
}

type BarsProps<Key extends string> = {
  title: string
  values: Partial<Record<Key, number>>
  names: Record<Key, string>
}

function Bars<Key extends string>({ title, values, names }: BarsProps<Key>) {
  const rows = Object.entries(values) as [Key, number][]
  const largest = Math.max(1, ...rows.map(([, count]) => count))
  return (
    <section>
      <h3 className="font-semibold">{title}</h3>
      <dl className="mt-3 space-y-3">
        {rows.map(([key, count]) => (
          <div key={key}>
            <div className="flex justify-between gap-3">
              <dt>{names[key]}</dt>
              <dd className="font-semibold">{count}</dd>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-line/60" aria-hidden="true">
              <div
                className="h-full rounded-full bg-action"
                style={{ width: `${(100 * count) / largest}%` }}
              />
            </div>
          </div>
        ))}
      </dl>
    </section>
  )
}
