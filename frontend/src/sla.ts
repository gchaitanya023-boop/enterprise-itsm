import type { Incident } from './incident'

export type Sla = 'on_track' | 'at_risk' | 'paused' | 'overdue' | 'met' | 'missed'

/** 95 minutes becomes "2 h". Rounds up, so that time left never reads "0 min". */
export function duration(milliseconds: number): string {
  const minutes = Math.max(1, Math.ceil(Math.abs(milliseconds) / 60_000))
  if (minutes < 60) return `${minutes} min`
  const hours = Math.ceil(minutes / 60)
  return hours < 48 ? `${hours} h` : `${Math.ceil(hours / 24)} days`
}

export function slaText({ sla, resolve_due_at }: Incident, now = Date.now()): string {
  const left = new Date(resolve_due_at).getTime() - now
  switch (sla) {
    case 'met':
      return 'Resolved in time'
    case 'missed':
      return 'Resolved late'
    case 'paused':
      return 'Paused'
    case 'overdue':
      return `Overdue by ${duration(left)}`
    default:
      return `${duration(left)} left`
  }
}
