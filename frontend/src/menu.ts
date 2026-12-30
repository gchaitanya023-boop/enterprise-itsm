import type { Role } from './api'

const everyone: Role[] = ['employee', 'agent', 'manager', 'admin']
export const adminOnly: Role[] = ['admin']
export const staffOnly: Role[] = ['agent', 'manager', 'admin']

// Hiding a link is only for convenience. The backend enforces the real permission.
export const menu = [
  { to: '/', label: 'Home', roles: everyone },
  { to: '/dashboard', label: 'Dashboard', roles: staffOnly },
  { to: '/incidents', label: 'Incidents', roles: everyone },
  { to: '/users', label: 'Users', roles: adminOnly },
  { to: '/departments', label: 'Departments', roles: adminOnly },
  { to: '/teams', label: 'Support teams', roles: adminOnly },
  { to: '/audit-log', label: 'Audit log', roles: adminOnly },
  { to: '/system-status', label: 'System status', roles: adminOnly },
]
