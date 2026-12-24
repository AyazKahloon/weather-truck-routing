import { memo } from 'react'
import { RISK_LEVELS } from '@/shared/lib/riskColors'

/** The legend for checkpoint colours: swatch + icon + label for every level, so identity
 * never depends on colour alone. Static, so it is hoisted and memoised. */
export const RiskLegend = memo(function RiskLegend() {
  return (
    <ul aria-label="Risk levels" className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {RISK_LEVELS.map((level) => {
        const Icon = level.icon
        return (
          <li
            key={level.name}
            className="inline-flex items-center gap-1 text-[11px] text-slate-700"
          >
            <span
              className="grid size-4 place-items-center rounded-full text-white"
              style={{ backgroundColor: level.color }}
              aria-hidden
            >
              <Icon className="size-2.5" strokeWidth={3} />
            </span>
            {level.label}
          </li>
        )
      })}
    </ul>
  )
})
