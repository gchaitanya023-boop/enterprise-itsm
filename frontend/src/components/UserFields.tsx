import { roleNames } from '../api'
import type { Department, Role, Team } from '../api'
import { input } from './styles'

export type UserValues = {
  full_name: string
  role: Role
  department_id: number | null
  team_id: number | null
}

type Props = {
  values: UserValues
  onChange: (values: UserValues) => void
  departments: Department[]
  teams: Team[]
  roleLocked?: boolean
}

/** The fields shared by "Add user" and "Edit user". */
export default function UserFields(props: Props) {
  const { values, onChange, departments, teams, roleLocked } = props
  // Employees do not belong to a support team.
  const changeRole = (role: Role) =>
    onChange({ ...values, role, team_id: role === 'employee' ? null : values.team_id })

  return (
    <>
      <label className="block font-semibold">
        Full name
        <input
          required
          maxLength={120}
          value={values.full_name}
          onChange={(event) => onChange({ ...values, full_name: event.target.value })}
          className={`${input} mt-1`}
        />
      </label>
      <label className="block font-semibold">
        Role
        <select
          value={values.role}
          disabled={roleLocked}
          onChange={(event) => changeRole(event.target.value as Role)}
          className={`${input} mt-1`}
        >
          {Object.entries(roleNames).map(([role, name]) => (
            <option key={role} value={role}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className="block font-semibold">
        Department
        <select
          value={values.department_id ?? ''}
          onChange={(event) =>
            onChange({ ...values, department_id: Number(event.target.value) || null })
          }
          className={`${input} mt-1`}
        >
          <option value="">No department</option>
          {departments.map((department) => (
            <option key={department.id} value={department.id}>
              {department.name}
            </option>
          ))}
        </select>
      </label>
      {values.role !== 'employee' && (
        <label className="block font-semibold">
          Support team
          <select
            value={values.team_id ?? ''}
            onChange={(event) =>
              onChange({ ...values, team_id: Number(event.target.value) || null })
            }
            className={`${input} mt-1`}
          >
            <option value="">No team</option>
            {teams.map((team) => (
              <option key={team.id} value={team.id}>
                {team.name}
              </option>
            ))}
          </select>
        </label>
      )}
    </>
  )
}
