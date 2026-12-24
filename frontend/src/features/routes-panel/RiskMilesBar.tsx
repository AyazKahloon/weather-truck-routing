import { memo } from 'react'
import type { RoutePlan } from '@/shared/api/client'
import { formatMiles } from '@/shared/lib/format'
import { RISK_LEVELS } from '@/shared/lib/riskColors'

type Summary = RoutePlan['summary']

const MILES_KEY = {
  LOW: 'low_mi',
  MODERATE: 'moderate_mi',
  HIGH: 'high_mi',
  SEVERE: 'severe_mi',
  NO_TRAVEL: 'no_travel_mi',
} as const satisfies Record<(typeof RISK_LEVELS)[number]['name'], keyof Summary>

function milesByLevel(summary: Summary) {
  return RISK_LEVELS.map((level) => ({ level, miles: summary[MILES_KEY[level.name]] }))
}

/** A thin segmented bar: the route's miles split by risk level, widths proportional, 2px
 * surface gaps between parts, zero parts drawn not at all. Colour is never alone: the
 * accessible name and the line of text under it list every non-zero level in words. */
export const RiskMilesBar = memo(function RiskMilesBar({ summary }: { summary: Summary }) {
  const parts = milesByLevel(summary).filter((part) => part.miles > 0)
  const total = parts.reduce((sum, part) => sum + part.miles, 0) || 1
  const description = parts
    .map((part) => `${part.level.label} ${formatMiles(part.miles)}`)
    .join(', ')
  const notable = parts.filter((part) => part.level.rank > 0).toReversed()

  return (
    <div>
      <div
        role="img"
        aria-label={`Risk by distance: ${description}`}
        className="flex h-2 w-full gap-0.5 overflow-hidden rounded-full"
      >
        {parts.map((part) => (
          <span
            key={part.level.name}
            className="h-full first:rounded-l-full last:rounded-r-full"
            style={{ flexGrow: part.miles / total, backgroundColor: part.level.color }}
            title={`${part.level.label}: ${formatMiles(part.miles)}`}
          />
        ))}
      </div>
      <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
        {notable.length === 0 ? (
          <span className="inline-flex items-center gap-1">
            <Swatch color={RISK_LEVELS[0]?.color ?? ''} />
            All low risk
          </span>
        ) : (
          notable.map((part) => (
            <span key={part.level.name} className="inline-flex items-center gap-1 tabular-nums">
              <Swatch color={part.level.color} />
              {part.level.label} {formatMiles(part.miles)}
            </span>
          ))
        )}
      </p>
    </div>
  )
})

function Swatch({ color }: { color: string }) {
  return <span className="size-2 rounded-full" style={{ backgroundColor: color }} aria-hidden />
}
