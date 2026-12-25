import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { open, person } from './testing'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const news = {
  id: 8,
  incident_id: 5,
  message: 'Your incident is now resolved: VPN does not connect',
  read_at: null,
  created_at: '2026-12-25T10:00:00Z',
}

test('the bell shows news and opens the incident', async () => {
  const { post } = open('/', {
    '/auth/me': person('employee'),
    '/notifications': { unread: 1, items: [news] },
    '/incidents/5': new Error('not needed here'),
  })
  fireEvent.click(await screen.findByRole('button', { name: 'Notifications, 1 unread' }))
  fireEvent.click(screen.getByText(news.message))
  await waitFor(() => expect(window.location.pathname).toBe('/incidents/5'))
  expect(post).toHaveBeenCalledWith('/notifications/8/read')
})

test('an administrator decides which team gets a category', async () => {
  const { put } = open('/teams', {
    '/auth/me': person('admin'),
    '/teams/routes': [{ category: 'network', team_id: null }],
  })
  const select = await screen.findByLabelText('Network or VPN')
  fireEvent.change(select, { target: { value: '3' } })
  await waitFor(() =>
    expect(put).toHaveBeenCalledWith('/teams/routes', { category: 'network', team_id: 3 }),
  )
})

test('only IT staff can be put in a team', async () => {
  open('/users/new', { '/auth/me': person('admin'), '/departments': [] })
  const role = await screen.findByLabelText('Role')
  expect(screen.queryByLabelText('Support team')).toBeNull()
  fireEvent.change(role, { target: { value: 'agent' } })
  expect(screen.getByLabelText('Support team')).toBeTruthy()
})
