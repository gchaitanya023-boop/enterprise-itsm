import { useId } from 'react'

const SIZE = 560
const RADIUS = 272

type Props = { percent: number | null }

/** A circle that fills up like a glass of water. Empty when there is nothing to show. */
export default function WaterLevel({ percent }: Props) {
  const id = useId()
  const level = Math.min(100, Math.max(0, percent ?? 0))
  const top = SIZE / 2 + RADIUS - (2 * RADIUS * level) / 100
  const number = percent === null ? '–' : `${percent}%`
  const label = percent === null ? 'nothing solved yet' : 'solved in time'
  const words = (
    <g textAnchor="middle">
      <text x={SIZE / 2} y={336} fontSize={number.length > 3 ? 150 : 190} fontWeight={300}>
        {number}
      </text>
      <text x={SIZE / 2} y={400} fontSize={27}>
        {label}
      </text>
    </g>
  )

  return (
    <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={percent === null ? label : `${number} ${label}`}>
      <defs>
        <clipPath id={`${id}-circle`}>
          <circle cx={SIZE / 2} cy={SIZE / 2} r={RADIUS} />
        </clipPath>
        <clipPath id={`${id}-water`}>
          <rect x="0" y={top} width={SIZE} height={SIZE} />
        </clipPath>
      </defs>
      <g className="fill-ink">{words}</g>
      {/* The same words in white, but only where there is water behind them. */}
      <g clipPath={`url(#${id}-water)`}>
        <rect
          y={top}
          width={SIZE}
          height={SIZE}
          clipPath={`url(#${id}-circle)`}
          className="fill-action"
        />
        <g className="fill-white">{words}</g>
      </g>
      <circle
        cx={SIZE / 2}
        cy={SIZE / 2}
        r={RADIUS}
        fill="none"
        strokeWidth="3"
        className="stroke-action"
      />
    </svg>
  )
}
