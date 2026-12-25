import { cleanup, fireEvent, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { failure, open, person } from './testing'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

async function fillAndSubmit() {
  fireEvent.change(await screen.findByLabelText('Work email'), {
    target: { value: 'asha@example.com' },
  })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'my password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

test('a visitor signs in and returns to the page they asked for', async () => {
  const { post } = open('/system-status', {
    '/auth/me': failure(401),
    '/auth/login': person('admin'),
    '/health/ready': {},
  })
  await fillAndSubmit()
  expect(await screen.findByText('API and database are connected.')).toBeTruthy()
  expect(post).toHaveBeenCalledWith('/auth/login', {
    email: 'asha@example.com',
    password: 'my password',
  })
})

test.each([
  [failure(401), 'Email or password is incorrect.'],
  [failure(429, 'Too many failed attempts.'), 'Too many failed attempts.'],
  [failure(500), /Cannot reach the server/],
])('a failed sign-in explains the problem', async (error, message) => {
  open('/login', { '/auth/me': failure(401), '/auth/login': error })
  await fillAndSubmit()
  expect((await screen.findByRole('alert')).textContent).toMatch(message)
})

test('an administrator sees the System status link', async () => {
  open('/', { '/auth/me': person('admin') })
  expect(await screen.findByText('Welcome, Asha Rao')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'System status' })).toBeTruthy()
})

test('an employee cannot see or open System status', async () => {
  open('/system-status', { '/auth/me': person('employee') })
  expect(await screen.findByText('You do not have access to this page')).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'System status' })).toBeNull()
})

test('System status reports a database problem', async () => {
  open('/system-status', { '/auth/me': person('admin'), '/health/ready': failure(503) })
  expect(await screen.findByText(/Cannot reach the API or database/)).toBeTruthy()
})

test('signing out returns to the login page', async () => {
  open('/', { '/auth/me': person('employee'), '/auth/logout': null })
  fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
})

test('an unreachable server is explained', async () => {
  open('/', { '/auth/me': failure(500) })
  expect(await screen.findByText('Cannot reach the server')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy()
})

test('a user changes their password', async () => {
  const { post } = open('/', { '/auth/me': person('employee'), '/auth/password': null })
  const type = (label: RegExp, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } })
  const save = () => fireEvent.click(screen.getByRole('button', { name: 'Change password' }))

  await screen.findByLabelText(/Current password/)
  type(/Current password/, 'old password 1')
  type(/^New password/, 'new password 22')
  type(/Repeat new password/, 'something else 3')
  save()
  expect((await screen.findByRole('alert')).textContent).toMatch(/do not match/)
  expect(post).not.toHaveBeenCalled()

  type(/Repeat new password/, 'new password 22')
  save()
  expect(await screen.findByText(/Password was changed/)).toBeTruthy()
  expect(post).toHaveBeenCalledWith('/auth/password', {
    current_password: 'old password 1',
    new_password: 'new password 22',
  })
})
