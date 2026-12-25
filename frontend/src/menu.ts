import { Activity, Building2, LayoutDashboard, ScrollText, TriangleAlert, Users } from 'lucide-react'
import type { Role } from './api'

const everyone: Role[] = ['employee', 'agent', 'manager', 'admin']
export const adminOnly: Role[] = ['admin']

// Hiding a link is only for convenience. The backend enforces the real permission.
export const menu = [
  { to: '/', label: 'Home', icon: LayoutDashboard, roles: everyone },
  { to: '/incidents', label: 'Incidents', icon: TriangleAlert, roles: everyone },
  { to: '/users', label: 'Users', icon: Users, roles: adminOnly },
  { to: '/departments', label: 'Departments', icon: Building2, roles: adminOnly },
  { to: '/audit-log', label: 'Audit log', icon: ScrollText, roles: adminOnly },
  { to: '/system-status', label: 'System status', icon: Activity, roles: adminOnly },
]
