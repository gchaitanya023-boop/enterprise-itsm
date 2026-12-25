import { categories, priorities, statuses } from './incident'

// Turns audit entries into sentences, for the audit log and the incident history.

const words: Record<string, string> = {
  ...categories,
  ...priorities,
  ...statuses,
  employee: 'Employee',
  agent: 'IT Support Agent',
  manager: 'IT Manager',
  admin: 'System Administrator',
}

function show(value: unknown): string {
  if (value === null || value === undefined) return 'none'
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  return words[String(value)] ?? String(value)
}

function label(name: string): string {
  if (name === 'ip') return 'IP address'
  if (name === 'is_active') return 'can sign in'
  return name.replaceAll('_', ' ')
}

/** { changes: { role: ["agent", "manager"] } } becomes "role: IT Support Agent → IT Manager". */
export function describe({ changes, ...rest }: Record<string, unknown>): string[] {
  const changed = Object.entries((changes ?? {}) as Record<string, [unknown, unknown]>)
  return [
    ...changed.map(([name, [before, after]]) => `${label(name)}: ${show(before)} → ${show(after)}`),
    ...Object.entries(rest).map(([name, value]) => `${label(name)}: ${show(value)}`),
  ]
}

export const actionNames: Record<string, string> = {
  'login.succeeded': 'Signed in',
  'login.failed': 'Failed sign-in',
  logout: 'Signed out',
  'user.created': 'Added user',
  'user.updated': 'Changed user',
  'user.password_reset': 'Reset password',
  'user.password_changed': 'Changed own password',
  'department.created': 'Added department',
  'department.renamed': 'Renamed department',
  'team.created': 'Added support team',
  'team.renamed': 'Renamed support team',
  'team.routed': 'Changed who gets a category',
  'incident.created': 'Raised incident',
  'incident.updated': 'Changed incident',
  'incident.escalated': 'Escalated incident',
  'incident.closed': 'Closed incident',
  'incident.reopened': 'Reopened incident',
}
