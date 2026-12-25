import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

export type Day = { day: string; raised: number; resolved: number }

// "2026-12-25" is read as a local date, so it never slips to the day before.
const shortDay = (day: string) =>
  new Date(`${day}T00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })

export default function TrendChart({ days }: { days: Day[] }) {
  const data = days.map((entry) => ({ ...entry, day: shortDay(entry.day) }))
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--color-line)" />
        <XAxis
          dataKey="day"
          tickLine={false}
          axisLine={false}
          minTickGap={24}
          tick={{ fill: 'var(--color-muted)', fontSize: 13 }}
        />
        <YAxis
          allowDecimals={false}
          width={32}
          tickLine={false}
          axisLine={false}
          tick={{ fill: 'var(--color-muted)', fontSize: 13 }}
        />
        <Tooltip />
        <Legend />
        <Line
          dataKey="raised"
          name="Raised"
          stroke="var(--color-chart-raised)"
          strokeWidth={2}
          dot={false}
          isAnimationActive={false}
        />
        <Line
          dataKey="resolved"
          name="Resolved"
          stroke="var(--color-chart-resolved)"
          strokeWidth={2}
          dot={false}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}
