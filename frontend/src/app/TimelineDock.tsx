import { CloudOffIcon, LoaderCircleIcon, RotateCcwIcon } from 'lucide-react'
import { HeatmapSlider } from '@/features/heatmap/HeatmapSlider'
import { PlaybackDriver } from '@/features/heatmap/PlaybackDriver'
import { heatmapMaxHour } from '@/features/heatmap/heatmapData'
import { useHeatmap } from '@/features/heatmap/useHeatmap'
import { RiskStrip } from '@/features/timeline/RiskStrip'
import type { PlanResponse } from '@/shared/api/client'
import { useSelectedRouteId } from '@/shared/store/ui'
import { errorCopy } from './errorCopy'
import { RiskLegend } from './RiskLegend'

/** The forecast timeline under the map (Spec §10.1): slider + play, weather-layer status,
 * legend, and the risk strip of the selected route. */
export function TimelineDock({ plan }: { plan: PlanResponse }) {
  const heatmap = useHeatmap(plan.plan_id)
  const selectedId = useSelectedRouteId()
  const route = plan.routes.find((r) => r.id === selectedId) ?? plan.routes[0]
  const originTz = plan.routes[0]?.checkpoints[0]?.tz ?? 'UTC'
  const maxHour = heatmapMaxHour(heatmap.data?.hours)

  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h2 className="text-xs font-semibold text-slate-900">Forecast along the way</h2>
        <HeatmapStatus
          status={heatmap.status}
          isFetching={heatmap.isFetching}
          error={heatmap.error}
          onRetry={() => void heatmap.refetch()}
        />
      </div>
      <HeatmapSlider departureUtc={plan.departure_utc} originTz={originTz} maxHour={maxHour} />
      {route ? <RiskStrip route={route} departureUtc={plan.departure_utc} /> : null}
      <div className="border-t border-slate-200/70 pt-2">
        <RiskLegend />
      </div>
    </div>
  )
}

function HeatmapStatus({
  status,
  isFetching,
  error,
  onRetry,
}: {
  status: 'pending' | 'error' | 'success'
  isFetching: boolean
  error: unknown
  onRetry: () => void
}) {
  if (status === 'pending' || (status === 'error' && isFetching)) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-500" role="status">
        <LoaderCircleIcon className="size-3 animate-spin" aria-hidden />
        Loading weather around the routes…
      </span>
    )
  }
  if (status === 'error') {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] text-amber-800" role="alert">
        <CloudOffIcon className="size-3.5" aria-hidden />
        Weather layer unavailable: {errorCopy(error).message}
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-0.5 font-medium underline underline-offset-2"
        >
          <RotateCcwIcon className="size-3" aria-hidden />
          Retry
        </button>
      </span>
    )
  }
  return (
    <span className="text-[11px] text-slate-500">
      Shading: weather risk around the routes at this hour
    </span>
  )
}

/** The one playback loop for the current plan, kept apart from the slider's render. */
export function PlaybackForPlan({ planId }: { planId: string }) {
  const { data } = useHeatmap(planId)
  return <PlaybackDriver maxHour={heatmapMaxHour(data?.hours)} />
}
