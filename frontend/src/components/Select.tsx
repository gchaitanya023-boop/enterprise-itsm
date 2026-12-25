import { input } from './styles'

type Props<Value extends string> = {
  label: string
  value: Value | ''
  options: Record<Value, string>
  onChange: (value: Value) => void
  blank?: string
  required?: boolean
}

/** A labelled dropdown. `blank` is the text of the empty choice, if there is one. */
export default function Select<Value extends string>(props: Props<Value>) {
  const { label, value, options, onChange, blank, required } = props
  return (
    <label className="block font-semibold">
      {label}
      <select
        value={value}
        required={required}
        onChange={(event) => onChange(event.target.value as Value)}
        className={`${input} mt-1`}
      >
        {blank !== undefined && <option value="">{blank}</option>}
        {(Object.entries(options) as [Value, string][]).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  )
}
