import { priorities, statuses } from '../incident'
import type { Priority, Status } from '../incident'

const priorityLook: Record<Priority, string> = {
  low: 'bg-white text-ink',
  medium: 'bg-white text-ink',
  high: 'bg-tag text-ink',
  critical: 'bg-danger text-white',
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  return (
    <span className={`rounded px-2 py-1 text-sm font-semibold ${priorityLook[priority]}`}>
      {priorities[priority]}
    </span>
  )
}

export function StatusText({ status }: { status: Status }) {
  const finished = status === 'resolved' || status === 'closed'
  return (
    <span className={finished ? 'text-muted' : 'font-semibold text-action'}>
      {statuses[status]}
    </span>
  )
}
