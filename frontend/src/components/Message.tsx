import type { ReactNode } from 'react'

/** A short full-page message, such as "Page not found". */
export default function Message({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="max-w-xl p-6 sm:p-10">
      <h1 className="text-2xl">{title}</h1>
      <div className="mt-2 text-muted">{children}</div>
    </div>
  )
}
