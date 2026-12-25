import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { failure, open, person } from './testing'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const dev = {
  id: 2,
  email: 'dev@example.com',
  full_name: 'Dev Shah',
  role: 'agent',
  department_id: 7,
  team_id: 3,
  is_active: false,
}
const answers = {
  '/auth/me': person('admin'),
  '/users': { items: [dev], total: 21, page_size: 20 },
  '/departments': [{ id: 7, name: 'Finance' }],
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

test('the list shows users and sends the filters to the API', async () => {
  const { get } = open('/users', answers)
  expect(await screen.findByRole('link', { name: 'Dev Shah' })).toBeTruthy()
  expect(screen.getByRole('cell', { name: 'Finance' })).toBeTruthy()
  expect(screen.getByRole('cell', { name: 'Deactivated' })).toBeTruthy()

  press('Next')
  expect(await screen.findByText('21 users, page 2 of 2')).toBeTruthy()
  type('Role', 'agent')
  await waitFor(() => {
    const last = get.mock.calls.filter(([url]) => url === '/users').at(-1)
    expect(String(last?.[1]?.params)).toBe('role=agent')
  })
})

test('an administrator adds a user', async () => {
  const { post } = open('/users/new', answers)
  await screen.findByLabelText('Work email')
  type('Work email', 'meera@example.com')
  type('Full name', 'Meera Iyer')
  type('Department', '7')
  type('First password', 'temporary password')
  post.mockResolvedValue({ data: { ...dev, full_name: 'Meera Iyer' } })
  press('Add user')
  expect(await screen.findByText('Meera Iyer was added.')).toBeTruthy()
  expect(post).toHaveBeenCalledWith('/users', {
    email: 'meera@example.com',
    full_name: 'Meera Iyer',
    role: 'employee',
    department_id: 7,
    team_id: null,
    password: 'temporary password',
  })
})

test('the reason for a refused change is shown', async () => {
  open('/users/new', { ...answers, '/users': failure(409, 'That email already exists') })
  await screen.findByLabelText('Work email')
  type('Work email', 'dev@example.com')
  type('Full name', 'Dev')
  type('First password', 'temporary password')
  press('Add user')
  expect((await screen.findByRole('alert')).textContent).toBe('That email already exists')
})

test('an administrator reactivates a user', async () => {
  const { put } = open('/users/2', { ...answers, '/users/2': dev })
  fireEvent.click(await screen.findByLabelText('Can sign in'))
  press('Save changes')
  expect(await screen.findByText('Dev Shah was updated.')).toBeTruthy()
  expect(put).toHaveBeenCalledWith('/users/2', {
    full_name: 'Dev Shah',
    role: 'agent',
    department_id: 7,
    team_id: 3,
    is_active: true,
  })
})

test('administrators cannot change their own role', async () => {
  open('/users/1', { ...answers, '/users/1': person('admin') })
  const role = await screen.findByLabelText('Role')
  expect((role as HTMLSelectElement).disabled).toBe(true)
})

test('a department is renamed', async () => {
  const { put } = open('/departments', { ...answers, '/departments/7': {} })
  fireEvent.click(await screen.findByRole('button', { name: 'Rename Finance' }))
  type('New name for Finance', 'Accounts')
  press('Save')
  await waitFor(() => expect(put).toHaveBeenCalledWith('/departments/7', { name: 'Accounts' }))
})

test('the audit log explains each change', async () => {
  const entry = {
    id: 1,
    created_at: '2026-12-25T10:00:00Z',
    action: 'user.updated',
    actor_name: 'Asha Rao',
    target_name: 'Dev Shah',
    details: { changes: { role: ['agent', 'manager'], is_active: [true, false] } },
  }
  open('/audit-log', { ...answers, '/audit-logs': { items: [entry], total: 1, page_size: 25 } })
  expect(await screen.findByText('Changed user')).toBeTruthy()
  expect(screen.getByText('role: IT Support Agent → IT Manager')).toBeTruthy()
  expect(screen.getByText('can sign in: yes → no')).toBeTruthy()
  expect(screen.getByText('1 entry, page 1 of 1')).toBeTruthy()
})
