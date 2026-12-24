import { ClockIcon, GaugeIcon, MilestoneIcon, SparklesIcon } from 'lucide-react'
import { memo } from 'react'
import type { RoutePlan } from '@/shared/api/client'
import { formatAvgRisk, formatDuration, formatMiles } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { useIsRouteSelected, useSelectRoute } from '@/shared/store/ui'
import { RiskMilesBar } from './RiskMilesBar'

interface RouteCardProps {
  route: RoutePlan
  recommended: boolean
}

/** One route: letter, distance, drive time, risk-miles bar, average risk, Recommended badge.
 * Subscribes only to "is this card selected", so selecting another route re-renders two
 * cards, not the panel. */
export const RouteCard = memo(function RouteCard({ route, recommended }: RouteCardProps) {
  const selected = useIsRouteSelected(route.id)
  const select = useSelectRoute()

  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={() => select(route.id)}
      className={cn(
        'group w-full rounded-xl border p-3.5 text-left transition-[border-color,box-shadow,transform] duration-200 motion-reduce:transition-none',
        'focus-visible:ring-3 focus-visible:ring-slate-900/15 focus-visible:outline-none',
        selected
          ? 'border-slate-900 bg-white shadow-md shadow-slate-900/10'
          : 'border-slate-200 bg-white/70 hover:-translate-y-px hover:border-slate-300 hover:bg-white',
      )}
    >
      <div className="flex items-center gap-2.5">
        <span
          className={cn(
            'grid size-7 place-items-center rounded-lg text-sm font-semibold transition-colors duration-200',
            selected ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600',
          )}
          aria-hidden
        >
          {route.id}
        </span>
        <span className="sr-only">Route {route.id}</span>
        <div className="flex min-w-0 flex-1 items-center gap-3 text-sm text-slate-900 tabular-nums">
          <span className="inline-flex items-center gap-1">
            <MilestoneIcon className="size-3.5 text-slate-400" aria-hidden />
            {formatMiles(route.distance_mi)}
          </span>
          <span className="inline-flex items-center gap-1">
            <ClockIcon className="size-3.5 text-slate-400" aria-hidden />
            {formatDuration(route.duration_s)}
          </span>
        </div>
        {recommended ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-200">
            <SparklesIcon className="size-3" aria-hidden />
            Recommended
          </span>
        ) : null}
      </div>
      <div className="mt-3">
        <RiskMilesBar summary={route.summary} />
      </div>
      <div className="mt-2 flex items-center gap-1 text-[11px] text-slate-500 tabular-nums">
        <GaugeIcon className="size-3.5" aria-hidden />
        Average risk {formatAvgRisk(route.summary.avg_risk)}
        <span className="text-slate-400">/ 4</span>
        <span className="ml-auto text-slate-400">{route.checkpoints.length} checkpoints</span>
      </div>
    </button>
  )
})
