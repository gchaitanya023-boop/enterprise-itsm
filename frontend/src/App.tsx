import { useEffect, useState } from 'react'

const messages = {
  checking: 'Checking the service…',
  ok: 'API and database are connected.',
  down: 'Cannot reach the API or database. Start both, then reload.',
}

export default function App() {
  const [status, setStatus] = useState<keyof typeof messages>('checking')

  useEffect(() => {
    fetch('/api/v1/health/ready')
      .then((r) => setStatus(r.ok ? 'ok' : 'down'))
      .catch(() => setStatus('down'))
  }, [])

  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-semibold">Enterprise ITSM</h1>
      <p role="status" className="mt-4">{messages[status]}</p>
    </main>
  )
}
