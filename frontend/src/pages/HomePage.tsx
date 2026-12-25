import { Link } from 'react-router'
import { roleNames } from '../api'
import { useAuth } from '../auth'
import ChangePassword from '../components/ChangePassword'
import { primaryButton, secondaryButton } from '../components/styles'

export default function HomePage() {
  const { session } = useAuth()
  const user = session.state === 'ready' ? session.user : null
  if (!user) return null

  const details = [
    ['Name', user.full_name],
    ['Email', user.email],
    ['Role', roleNames[user.role]],
  ]

  return (
    <div className="max-w-3xl p-6 sm:p-10">
      <h1 className="text-3xl break-words">Welcome, {user.full_name}</h1>
      <p className="mt-2 text-lg">Is something not working?</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link to="/incidents/new" className={primaryButton}>
          Raise incident
        </Link>
        <Link to="/incidents?state=open" className={secondaryButton}>
          View open incidents
        </Link>
      </div>
      <h2 className="mt-10 text-xl">Your account</h2>
      <dl className="mt-3 border-t border-line">
        {details.map(([label, value]) => (
          <div key={label} className="border-b border-line py-3 sm:grid sm:grid-cols-[8rem_1fr]">
            <dt className="text-muted">{label}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-muted">
        If something is wrong, ask a system administrator to correct it.
      </p>
      <ChangePassword />
    </div>
  )
}
