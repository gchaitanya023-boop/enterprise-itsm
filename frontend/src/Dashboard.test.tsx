import { cleanup, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Incident } from './incident'
import { duration, slaText } from './sla'
import { open, person } from './testing'

beforeEach(() => {
  // The pretend browser used by the tests cannot measure sizes.
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
})
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const dashboard = {
  open: 7,
  unassigned: 2,
  overdue: 3,
  escalated: 1,
  resolved: 8,
  sla_met_percent: 87.5,
  average_hours: 5.2,
  open_by_status: { new: 2, in_progress: 4, on_hold: 1 },
  open_by_priority: { low: 1, medium: 3, high: 2, critical: 1 },
  open_by_category: { hardware: 1, software: 1, network: 3, email: 1, access: 1, other: 0 },
  last_days: [{ day: '2026-12-25', raised: 4, resolved: 2 }],
}

test('staff see totals that link to the matching incidents', async () => {
  open('/dashboard', { '/auth/me': person('manager'), '/dashboard': dashboard })
  const overdue = await screen.findByRole('link', { name: /Overdue/ })
  expect(overdue.textContent).toBe('Overdue3')
  expect(overdue.getAttribute('href')).toBe('/incidents?attention=overdue')
  expect(screen.getByText('87.5% in time')).toBeTruthy()
  expect(screen.getByRole('img', { name: '87.5% solved in time' })).toBeTruthy()
})

test('employees cannot open the dashboard', async () => {
  open('/dashboard', { '/auth/me': person('employee') })
  expect(await screen.findByText('You do not have access to this page')).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Dashboard' })).toBeNull()
})

test('time limits are easy to read', () => {
  const minute = 60_000
  expect(duration(10 * minute)).toBe('10 min')
  expect(duration(95 * minute)).toBe('2 h')
  expect(duration(72 * 60 * minute)).toBe('3 days')

  const due = '2026-12-25T12:00:00Z'
  const text = (sla: string, now: string) =>
    slaText({ sla, resolve_due_at: due } as Incident, new Date(now).getTime())
  expect(text('on_track', '2026-12-25T10:00:00Z')).toBe('2 h left')
  expect(text('overdue', '2026-12-25T13:00:00Z')).toBe('Overdue by 1 h')
  expect(text('met', '2026-12-25T13:00:00Z')).toBe('Resolved in time')
})
