import { secondaryButton } from './styles'

type Props = {
  page: number
  total: number
  pageSize: number
  noun: [one: string, many: string]
  onChange: (page: number) => void
}

export default function Pager({ page, total, pageSize, noun, onChange }: Props) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <p className="mr-auto text-muted">
        {total} {total === 1 ? noun[0] : noun[1]}, page {page} of {pages}
      </p>
      <button disabled={page <= 1} onClick={() => onChange(page - 1)} className={secondaryButton}>
        Previous
      </button>
      <button
        disabled={page >= pages}
        onClick={() => onChange(page + 1)}
        className={secondaryButton}
      >
        Next
      </button>
    </div>
  )
}
