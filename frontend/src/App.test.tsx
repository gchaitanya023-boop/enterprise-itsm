import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { AxiosError } from 'axios'
import type { AxiosResponse } from 'axios'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from './api'
import type { Role } from './api'
import App from './App'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const person = (role: Role) => ({
  id: 1,
  email: 'asha@example.com',
  full_name: 'Asha Rao',
  role,
  department_id: null,
})

const failure = (status: number) =>
  new AxiosError('failed', undefined, undefined, undefined, { status } as AxiosResponse)

/** Opens the app with pretend API answers. An Error means that the request fails. */
function open(path: string, answers: Record<string, unknown>) {
  const answer = async (url: string) => {
    const result = answers[url]
    if (result instanceof Error) throw result
    return { data: result }
  }
  vi.spyOn(api, 'get').mockImplementation(answer as unknown as typeof api.get)
  const post = vi.spyOn(api, 'post').mockImplementation(answer as unknown as typeof api.post)
  window.history.pushState(null, '', path)
  render(<App />)
  return post
}

async function fillAndSubmit() {
  fireEvent.change(await screen.findByLabelText('Work email'), {
    target: { value: 'asha@example.com' },
  })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'my password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

test('a visitor signs in and returns to the page they asked for', async () => {
  const post = open('/system-status', {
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
