import { TruckIcon } from 'lucide-react'
import { memo, useMemo } from 'react'
import type { RoutePlan } from '@/shared/api/client'
import { formatEta, formatMiles, formatWind } from '@/shared/lib/format'
import { riskLevel } from '@/shared/lib/riskColors'
import { cn } from '@/shared/lib/utils'
import { useUiStore } from '@/shared/store/ui'
import { buildTimeline, mileAtHour, riskSegments, type RiskSegment } from './routeTimeline'

interface RiskStripProps {
  route: RoutePlan
  departureUtc: string
}

/** The selected route from mile 0 to the end, coloured by segment level (Spec §10.2). Hovering
 * a segment highlights its checkpoint on the map, and hovering a checkpoint on the map lifts
 * its segments here: both go through `hoveredCheckpoint` in the store. */
export const RiskStrip = memo(function RiskStrip({ route, departureUtc }: RiskStripProps) {
  const segments = useMemo(() => riskSegments(route), [route])
  const timeline = useMemo(() => buildTimeline(route, departureUtc), [route, departureUtc])
  const total = route.distance_mi || 1

  return (
    <div>
      <div
        className="relative h-2.5 overflow-x-clip [overflow-clip-margin:12px]"
        onMouseLeave={() => useUiStore.getState().hoverCheckpoint(null)}
      >
        <div
          role="img"
          aria-label={`Route ${route.id} risk from mile 0 to ${formatMiles(total)}`}
          className="absolute inset-0 overflow-hidden rounded-full bg-slate-100"
        >
          {segments.map((segment) => (
            <StripSegment
              key={segment.index}
              routeId={route.id}
              segment={segment}
              worseIndex={worseEndpoint(route, segment)}
              total={total}
            />
          ))}
        </div>
        <TruckTick timeline={timeline} total={total} />
      </div>
      <div className="mt-1.5 flex min-h-4 items-center justify-between gap-3 text-[11px] text-slate-500 tabular-nums">
        <HoverReadout route={route} />
      </div>
    </div>
  )
})

/** Each segment subscribes to a derived boolean, so a hover re-renders two segments, not the
 * strip (rerender-derived-state). */
const StripSegment = memo(function StripSegment({
  routeId,
  segment,
  worseIndex,
  total,
}: {
  routeId: string
  segment: RiskSegment
  worseIndex: number
  total: number
}) {
  const lit = useUiStore((s) => {
    const h = s.hoveredCheckpoint
    return h?.routeId === routeId && (h.index === segment.index || h.index === segment.index + 1)
  })
  return (
    <span
      className={cn(
        'absolute inset-y-0 origin-center transition-[transform,opacity] duration-150 motion-reduce:transition-none',
        lit ? 'z-10 scale-y-[1.6] opacity-100' : 'opacity-90',
      )}
      style={{
        left: `${(segment.startMi / total) * 100}%`,
        width: `${((segment.endMi - segment.startMi) / total) * 100}%`,
        backgroundColor: riskLevel(segment.level).color,
      }}
      onMouseEnter={() => useUiStore.getState().hoverCheckpoint({ routeId, index: worseIndex })}
    />
  )
})

/** The truck's mile at the slider hour; only this re-renders while the slider moves. */
function TruckTick({
  timeline,
  total,
}: {
  timeline: ReturnType<typeof buildTimeline>
  total: number
}) {
  const fraction = useUiStore((s) => Math.min(1, mileAtHour(timeline, s.sliderHour) / total))
  // A full-width wrapper translated by a percentage of its own width = of the strip, so the
  // tick moves with transform only (compositor), never with layout.
  return (
    <span
      className="pointer-events-none absolute inset-x-0 -top-[5px] z-20 will-change-transform"
      style={{ transform: `translateX(${fraction * 100}%)` }}
      aria-hidden
    >
      <span className="grid size-5 -translate-x-1/2 place-items-center rounded-full border-2 border-white bg-slate-900 text-white shadow-md">
        <TruckIcon className="size-2.5" />
      </span>
    </span>
  )
}

function HoverReadout({ route }: { route: RoutePlan }) {
  const hovered = useUiStore((s) =>
    s.hoveredCheckpoint?.routeId === route.id ? s.hoveredCheckpoint.index : null,
  )
  const checkpoint = hovered === null ? undefined : route.checkpoints[hovered]
  if (!checkpoint) {
    return (
      <>
        <span>Mile 0</span>
        <span className="text-slate-400">Route {route.id}: hover the strip or a checkpoint</span>
        <span>{formatMiles(route.distance_mi)}</span>
      </>
    )
  }
  const level = riskLevel(checkpoint.risk.level)
  const Icon = level.icon
  return (
    <span className="flex min-w-0 items-center gap-1.5 text-slate-700">
      <Icon className="size-3.5 shrink-0" style={{ color: level.color }} aria-hidden />
      <span className="font-medium">{level.label}</span>
      <span className="truncate">
        · mile {Math.round(checkpoint.mile)} · {formatEta(checkpoint.eta_utc, checkpoint.tz)} · wind{' '}
        {formatWind(checkpoint.weather.wind_mph)}
      </span>
    </span>
  )
}

function worseEndpoint(route: RoutePlan, segment: RiskSegment): number {
  const a = route.checkpoints[segment.index]
  const b = route.checkpoints[segment.index + 1]
  if (!a || !b) return segment.index
  return riskLevel(b.risk.level).rank > riskLevel(a.risk.level).rank
    ? segment.index + 1
    : segment.index
}
