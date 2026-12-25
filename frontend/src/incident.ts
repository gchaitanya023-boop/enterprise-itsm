import type { Named, Role } from './api'
import type { Sla } from './sla'

// The words and types that every incident screen shares.

export const categories = {
  hardware: 'Laptop or hardware',
  software: 'Software',
  network: 'Network or VPN',
  email: 'Email',
  access: 'Account or access',
  other: 'Something else',
}
export const impacts = {
  person: 'Only me',
  team: 'My team or department',
  company: 'The whole company',
}
export const urgencies = {
  low: 'I can still work normally',
  medium: 'I can work, but with difficulty',
  high: 'I cannot work',
}
export const priorities = { low: 'Low', medium: 'Medium', high: 'High', critical: 'Critical' }
export const statuses = {
  new: 'New',
  in_progress: 'In progress',
  on_hold: 'On hold',
  resolved: 'Resolved',
  closed: 'Closed',
}

export type Category = keyof typeof categories
export type Impact = keyof typeof impacts
export type Urgency = keyof typeof urgencies
export type Priority = keyof typeof priorities
export type Status = keyof typeof statuses

export type Person = { id: number; full_name: string }

export type Incident = {
  id: number
  number: string
  title: string
  category: Category
  priority: Priority
  status: Status
  requester: Person
  assignee: Person | null
  team: Named | null
  created_at: string
  sla: Sla
  resolve_due_at: string
  escalated_at: string | null
}

export type IncidentDetail = Incident & {
  description: string
  impact: Impact
  urgency: Urgency
  resolution: string | null
  version: number
  response_due_at: string
  responded_at: string | null
  response_missed: boolean
  comments: {
    id: number
    author: Person
    body: string
    is_internal: boolean
    created_at: string
  }[]
  history: {
    id: number
    created_at: string
    action: string
    actor_name: string | null
    details: Record<string, unknown>
  }[]
}

export type IncidentPage = { items: Incident[]; total: number; page_size: number }

export const isStaff = (role: Role) => role !== 'employee'
export const when = (time: string) =>
  new Date(time).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
