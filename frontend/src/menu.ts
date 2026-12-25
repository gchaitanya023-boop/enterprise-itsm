import { Activity, Building2, Gauge, Headset, House, ScrollText, TriangleAlert, Users } from 'lucide-react'
import type { Role } from './api'

const everyone: Role[] = ['employee', 'agent', 'manager', 'admin']
export const adminOnly: Role[] = ['admin']
export const staffOnly: Role[] = ['agent', 'manager', 'admin']

// Hiding a link is only for convenience. The backend enforces the real permission.
export const menu = [
  { to: '/', label: 'Home', icon: House, roles: everyone },
  { to: '/dashboard', label: 'Dashboard', icon: Gauge, roles: staffOnly },
  { to: '/incidents', label: 'Incidents', icon: TriangleAlert, roles: everyone },
  { to: '/users', label: 'Users', icon: Users, roles: adminOnly },
  { to: '/departments', label: 'Departments', icon: Building2, roles: adminOnly },
  { to: '/teams', label: 'Support teams', icon: Headset, roles: adminOnly },
  { to: '/audit-log', label: 'Audit log', icon: ScrollText, roles: adminOnly },
  { to: '/system-status', label: 'System status', icon: Activity, roles: adminOnly },
]
