import type { Incident } from '../incident'
import { slaText } from '../sla'
import type { Sla } from '../sla'

const looks: Record<Sla, string> = {
  on_track: '',
  at_risk: 'rounded bg-tag px-2 py-1 font-semibold',
  paused: 'text-muted',
  overdue: 'rounded bg-danger px-2 py-1 font-semibold text-white',
  met: 'text-muted',
  missed: 'text-danger',
}

/** How the incident is doing against its time limit. */
export default function SlaText({ incident }: { incident: Incident }) {
  return <span className={`whitespace-nowrap ${looks[incident.sla]}`}>{slaText(incident)}</span>
}
