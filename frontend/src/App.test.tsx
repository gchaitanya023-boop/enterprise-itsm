import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test.each([
  [true, 'API and database are connected.'],
  [false, /Cannot reach/],
])('shows service status when ok=%s', async (ok, text) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok }))
  render(<App />)
  expect(await screen.findByText(text)).toBeTruthy()
})
