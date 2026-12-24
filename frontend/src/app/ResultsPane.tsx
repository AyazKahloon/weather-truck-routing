import { ArrowRightIcon, CloudLightningIcon, RotateCcwIcon, TriangleAlertIcon } from 'lucide-react'
import { RoutesPanel } from '@/features/routes-panel/RoutesPanel'
import type { DepartureAdvice, PlanResponse } from '@/shared/api/client'
import { Button } from '@/shared/ui/button'
import { Skeleton } from '@/shared/ui/skeleton'
import { DEMO_TRIPS, type DemoTrip } from './demoTrips'
import { errorCopy } from './errorCopy'

interface ResultsPaneProps {
  status: 'idle' | 'pending' | 'error' | 'success'
  plan: PlanResponse | undefined
  error: unknown
  loadLb: number
  scenarioName: string | null
  onRetry: () => void
  onDemo: (trip: DemoTrip) => void
  onUseDeparture: (advice: DepartureAdvice) => void
}

export function ResultsPane(props: ResultsPaneProps) {
  if (props.status === 'pending') return <LoadingState />
  if (props.status === 'error') return <ErrorState error={props.error} onRetry={props.onRetry} />
  if (props.status === 'success' && props.plan) {
    return (
      <RoutesPanel
        plan={props.plan}
        loadLb={props.loadLb}
        scenarioName={props.scenarioName}
        onUseDeparture={props.onUseDeparture}
      />
    )
  }
  return <IdleState onDemo={props.onDemo} />
}

function IdleState({ onDemo }: { onDemo: (trip: DemoTrip) => void }) {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-sm font-semibold text-slate-900">Compare up to three truck routes</h2>
        <p className="mt-1 text-[13px] leading-relaxed text-slate-500">
          Every checkpoint gets the forecast for the hour the truck arrives there, rated Low to No
          Travel with your load. The safest route wins; ties go to the fastest.
        </p>
      </div>
      <div>
        <p className="mb-2 text-xs font-medium text-slate-600">Try a demo trip</p>
        <ul className="flex flex-col gap-2">
          {DEMO_TRIPS.map((trip) => (
            <li key={trip.id}>
              <button
                type="button"
                onClick={() => onDemo(trip)}
                className="group flex w-full items-center gap-3 rounded-xl border border-slate-200 bg-white/70 p-3 text-left transition-[border-color,background-color] duration-200 hover:border-slate-300 hover:bg-white focus-visible:ring-3 focus-visible:ring-slate-900/15 focus-visible:outline-none"
              >
                <span className="grid size-8 place-items-center rounded-lg bg-slate-100 text-slate-600">
                  <CloudLightningIcon className="size-4" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium text-slate-900">{trip.title}</span>
                  <span className="block text-xs text-slate-500">{trip.detail}</span>
                </span>
                <ArrowRightIcon
                  className="size-4 text-slate-400 transition-transform duration-200 group-hover:translate-x-0.5 motion-reduce:transition-none"
                  aria-hidden
                />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

function LoadingState() {
  return (
    <div className="flex flex-col gap-3" role="status" aria-live="polite">
      <span className="sr-only">Planning routes and fetching the forecast…</span>
      <Skeleton className="h-24 w-full rounded-xl bg-slate-200/70" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="rounded-xl border border-slate-200 bg-white/70 p-3.5">
          <div className="flex items-center gap-2.5">
            <Skeleton className="size-7 rounded-lg" />
            <Skeleton className="h-4 w-40" />
          </div>
          <Skeleton className="mt-3 h-2 w-full rounded-full" />
          <Skeleton className="mt-2 h-3 w-24" />
        </div>
      ))}
      <p className="text-center text-xs text-slate-500">
        Finding truck routes, then checking the forecast at every checkpoint…
      </p>
    </div>
  )
}

function ErrorState({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const copy = errorCopy(error)
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50/80 p-4">
      <div className="flex items-start gap-3">
        <TriangleAlertIcon className="mt-0.5 size-5 shrink-0 text-red-600" aria-hidden />
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-red-950">{copy.title}</h2>
          <p className="mt-1 text-[13px] text-red-900">{copy.message}</p>
          <p className="mt-1 text-xs text-red-800/80">{copy.hint}</p>
        </div>
      </div>
      <Button variant="outline" size="sm" className="mt-3 bg-white" onClick={onRetry}>
        <RotateCcwIcon aria-hidden />
        Try again
      </Button>
    </div>
  )
}
