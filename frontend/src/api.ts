import axios from 'axios'

export type Role = 'employee' | 'agent' | 'manager' | 'admin'

export type User = {
  id: number
  email: string
  full_name: string
  role: Role
  department_id: number | null
}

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
