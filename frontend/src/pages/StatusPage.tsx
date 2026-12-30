import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'

const messages = {
  checking: 'Checking…',
  ok: 'API and database are connected.',
  down: 'Cannot reach the API or database. Start both, then check again.',
}

export default function StatusPage() {
  const [status, setStatus] = useState<keyof typeof messages>('checking')

  const check = useCallback(async () => {
    setStatus('checking')
    try {
      await api.get('/health/ready')
      setStatus('ok')
    } catch {
      setStatus('down')
    }
  }, [])

  useEffect(() => {
    void check()
  }, [check])

  return (
    <div className="max-w-3xl p-6 sm:p-10">
      <h1 className="text-5xl">System status</h1>
      <p role="status" className={`mt-4 text-lg ${status === 'down' ? 'text-danger' : ''}`}>
        {messages[status]}
      </p>
      <button
        onClick={() => void check()}
        disabled={status === 'checking'}
        className="mt-6 rounded-full bg-action px-5 py-2.5 font-semibold text-white hover:bg-action-dark disabled:opacity-60"
      >
        Check again
      </button>
    </div>
  )
}
