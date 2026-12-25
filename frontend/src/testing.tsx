import { render } from '@testing-library/react'
import { AxiosError } from 'axios'
import type { AxiosResponse } from 'axios'
import { vi } from 'vitest'
import { api } from './api'
import type { Role } from './api'
import App from './App'

// Helpers shared by the test files.

export const person = (role: Role) => ({
  id: 1,
  email: 'asha@example.com',
  full_name: 'Asha Rao',
  role,
  department_id: null,
  team_id: null,
  is_active: true,
})

export const failure = (status: number, detail?: string) =>
  new AxiosError('failed', undefined, undefined, undefined, {
    status,
    data: { detail },
  } as AxiosResponse)

/** Opens the app with pretend API answers. An Error means that the request fails. */
export function open(path: string, given: Record<string, unknown>) {
  const answers: Record<string, unknown> = {
    '/notifications': { unread: 0, items: [] },
    '/teams': [{ id: 3, name: 'Network Team' }],
    ...given,
  }
  const answer = async (url: string) => {
    const result = answers[url]
    if (result instanceof Error) throw result
    return { data: result }
  }
  const get = vi.spyOn(api, 'get').mockImplementation(answer as unknown as typeof api.get)
  const post = vi.spyOn(api, 'post').mockImplementation(answer as unknown as typeof api.post)
  const put = vi.spyOn(api, 'put').mockImplementation(answer as unknown as typeof api.put)
  window.history.pushState(null, '', path)
  render(<App />)
  return { get, post, put }
}
