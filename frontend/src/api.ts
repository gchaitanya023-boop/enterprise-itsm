import axios from 'axios'

export type Role = 'employee' | 'agent' | 'manager' | 'admin'

export type User = {
  id: number
  email: string
  full_name: string
  role: Role
  department_id: number | null
}

export type UserDetail = User & { is_active: boolean; team_id: number | null }
export type UserPage = { items: UserDetail[]; total: number; page_size: number }
export type Named = { id: number; name: string }
export type Department = Named
export type Team = Named

export const roleNames: Record<Role, string> = {
  employee: 'Employee',
  agent: 'IT Support Agent',
  manager: 'IT Manager',
  admin: 'System Administrator',
}

// Every request goes through here. The browser adds the login cookie by itself.
export const api = axios.create({ baseURL: '/api/v1', timeout: 10_000 })

export function statusOf(error: unknown): number | undefined {
  return axios.isAxiosError(error) ? error.response?.status : undefined
}

/** Turns a failed request into a sentence for the person using the app. */
export function explain(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail: unknown = error.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (statusOf(error) === 422) return 'Some details are not valid. Check them and try again.'
  }
  return 'Cannot reach the server. Check that it is running, then try again.'
}
