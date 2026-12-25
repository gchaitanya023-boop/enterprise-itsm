import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { failure, open, person } from './testing'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const incident = {
  id: 5,
  number: 'INC-00005',
  title: 'VPN does not connect',
  description: 'It stops at 80%.',
  category: 'network',
  impact: 'person',
  urgency: 'high',
  priority: 'high',
  status: 'new',
  requester: { id: 9, full_name: 'Ravi Kumar' },
  assignee: null,
  team: { id: 3, name: 'Network Team' },
  resolution: null,
  version: 1,
  created_at: '2026-12-25T10:00:00Z',
  sla: 'overdue',
  resolve_due_at: '2026-12-25T18:00:00Z',
  response_due_at: '2026-12-25T11:00:00Z',
  responded_at: null,
  response_missed: true,
  escalated_at: null,
  comments: [],
  history: [],
}
const employee = { '/auth/me': person('employee') }
const agent = {
  '/auth/me': person('agent'),
  '/incidents/5': incident,
  '/incidents/assignees': [{ id: 1, full_name: 'Asha Rao' }],
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

test('an employee raises an incident and then sees it', async () => {
  const { post } = open('/incidents/new', { ...employee, '/incidents/5': incident })
  await screen.findByLabelText('What is the problem?')
  post.mockResolvedValue({ data: incident })
  type('What is the problem?', incident.title)
  type('What is it about?', 'network')
  type('What happened, and what have you tried?', incident.description)
  type('Can you still work?', 'high')
  press('Raise incident')
  expect(await screen.findByText('INC-00005')).toBeTruthy()
  expect(post).toHaveBeenCalledWith('/incidents', {
    title: incident.title,
    description: incident.description,
    category: 'network',
    impact: 'person',
    urgency: 'high',
  })
  expect(screen.queryByText('Work on this incident')).toBeNull()
})

test('the list shows incidents', async () => {
  const page = { items: [incident], total: 1, page_size: 20 }
  open('/incidents', { ...employee, '/incidents': page })
  expect(await screen.findByRole('link', { name: incident.title })).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'My incidents' })).toBeTruthy()
  expect(screen.getByText(/^Overdue by/)).toBeTruthy()
  expect(screen.queryByLabelText('Assigned to')).toBeNull()
})

test('an agent assigns and resolves an incident', async () => {
  const { put } = open('/incidents/5', agent)
  await screen.findByText('Work on this incident')
  type('Assigned to', '1')
  type('Status', 'resolved')
  type('How was it resolved?', 'Renewed the certificate')
  press('Save changes')
  await waitFor(() =>
    expect(put).toHaveBeenCalledWith('/incidents/5', {
      version: 1,
      category: 'network',
      priority: 'high',
      status: 'resolved',
      assignee_id: 1,
      team_id: 3,
      resolution: 'Renewed the certificate',
    }),
  )
})

test('an agent learns why a change was refused', async () => {
  const { put } = open('/incidents/5', agent)
  await screen.findByText('Work on this incident')
  put.mockRejectedValue(failure(409, 'Someone else changed this incident.'))
  press('Save changes')
  expect((await screen.findByRole('alert')).textContent).toMatch(/Someone else/)
})

test('an agent writes an internal note', async () => {
  const { post } = open('/incidents/5', { ...agent, '/incidents/5/comments': {} })
  await screen.findByText('Work on this incident')
  type('Add a comment', 'Old router')
  fireEvent.click(screen.getByLabelText('Internal note, for IT staff only'))
  press('Add comment')
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith('/incidents/5/comments', {
      body: 'Old router',
      is_internal: true,
    }),
  )
})

test('an employee reopens a resolved incident', async () => {
  const { post } = open('/incidents/5', {
    ...employee,
    '/incidents/5': { ...incident, status: 'resolved', resolution: 'Restarted it' },
    '/incidents/5/reopen': {},
  })
  expect(await screen.findByText('Restarted it')).toBeTruthy()
  press('No, reopen it')
  type('What is still wrong?', 'It broke again')
  press('Reopen incident')
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith('/incidents/5/reopen', { reason: 'It broke again' }),
  )
})

test('an agent escalates an incident', async () => {
  const { post } = open('/incidents/5', { ...agent, '/incidents/5/escalate': {} })
  await screen.findByText('Work on this incident')
  type('Why does this need attention?', 'The director is waiting')
  press('Escalate incident')
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith('/incidents/5/escalate', {
      reason: 'The director is waiting',
    }),
  )
})
