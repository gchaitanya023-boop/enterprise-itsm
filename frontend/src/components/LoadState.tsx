import { secondaryButton } from './styles'

/** What a page shows while its data is loading, or when loading failed. */
export default function LoadState({ error, retry }: { error?: string; retry: () => void }) {
  if (!error) return <p className="p-6 text-muted sm:p-10">Loading…</p>
  return (
    <div className="p-6 sm:p-10">
      <p role="alert" className="text-danger">
        {error}
      </p>
      <button onClick={retry} className={`${secondaryButton} mt-4`}>
        Try again
      </button>
    </div>
  )
}
