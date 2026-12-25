import { useCallback, useEffect, useState } from 'react'
import { explain } from './api'

type Result<T> = { data?: T; error?: string }

/** Loads data for a page. Wrap `load` in useCallback, or define it outside the page. */
export function useLoad<T>(load: () => Promise<T>) {
  const [result, setResult] = useState<Result<T>>({})
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    // If a newer request starts first, the answer to this one is ignored.
    let current = true
    load().then(
      (data) => current && setResult({ data }),
      (error: unknown) => current && setResult({ error: explain(error) }),
    )
    return () => {
      current = false
    }
  }, [load, attempt])

  const reload = useCallback(() => setAttempt((count) => count + 1), [])
  return { ...result, reload }
}
