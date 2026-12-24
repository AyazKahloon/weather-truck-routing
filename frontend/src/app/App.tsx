import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  ChevronUpIcon,
  CloudLightningIcon,
  FlaskConicalIcon,
  MapIcon,
  TruckIcon,
} from 'lucide-react'
import { lazy, Suspense, useCallback, useState } from 'react'
import { webglSupported } from '@/features/map/padding'
import { defaultValues, toPlanRequest, type TripFormValues } from '@/features/trip-form/schema'
import { TripForm } from '@/features/trip-form/TripForm'
import { decodeTrip, encodeTrip } from '@/features/trip-form/urlState'
import type { DepartureAdvice } from '@/shared/api/client'
import { usePlanTrip, useScenarios } from '@/shared/api/queries'
import { wallClock } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { useResetForPlan } from '@/shared/store/ui'
import { TooltipProvider } from '@/shared/ui/tooltip'
import type { DemoTrip } from './demoTrips'
import { ResultsPane } from './ResultsPane'
import { PlaybackForPlan, TimelineDock } from './TimelineDock'
import { useIsDesktop } from './useIsDesktop'

// MapLibre is most of the bundle; the form renders while it loads (bundle-dynamic-imports).
const MapView = lazy(() => import('@/features/map/MapView'))

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={200}>
        <Planner />
      </TooltipProvider>
    </QueryClientProvider>
  )
}

type Tab = 'trip' | 'routes'
const HAS_WEBGL = typeof window !== 'undefined' && webglSupported()

function Planner() {
  const [initial, setInitial] = useState(() => decodeTrip(window.location.search, defaultValues()))
  const [formKey, setFormKey] = useState(0)
  const [submitted, setSubmitted] = useState<TripFormValues | null>(null)
  const [tab, setTab] = useState<Tab>('trip')
  const [sheetOpen, setSheetOpen] = useState(true)
  const plan = usePlanTrip()
  const scenarios = useScenarios()
  const resetForPlan = useResetForPlan()
  const isDesktop = useIsDesktop()

  const run = useCallback(
    (values: TripFormValues) => {
      setSubmitted(values)
      setTab('routes')
      window.history.replaceState(null, '', `?${encodeTrip(values)}`)
      plan.mutate(toPlanRequest(values), {
        onSuccess: (result) => resetForPlan(result.recommended_route_id),
      })
    },
    [plan, resetForPlan],
  )

  const runDemo = useCallback((trip: DemoTrip) => {
    setInitial({ values: { ...defaultValues(), ...trip.values }, complete: true })
    setFormKey((key) => key + 1)
  }, [])

  // The advisor's departure is a UTC instant; the form takes wall-clock time at the origin (D9).
  const applyDeparture = useCallback(
    (advice: DepartureAdvice) => {
      if (!submitted?.origin) return
      const departureLocal = wallClock(submitted.origin.tz, new Date(advice.departure_utc))
      setInitial({ values: { ...submitted, departureLocal }, complete: true })
      setFormKey((key) => key + 1)
    },
    [submitted],
  )

  const scenarioName =
    submitted && submitted.scenario !== 'live'
      ? (scenarios.data?.find((s) => s.id === submitted.scenario)?.name ?? submitted.scenario)
      : null

  return (
    <div className="relative h-dvh w-full overflow-hidden bg-[#e9eef2] text-slate-900">
      <div className="absolute inset-0" aria-label="Map" role="region">
        {HAS_WEBGL ? (
          <Suspense fallback={<MapPlaceholder />}>
            <MapView plan={plan.data} />
          </Suspense>
        ) : (
          <WebGlFallback />
        )}
      </div>

      {plan.isPending ? (
        <div
          className="pointer-events-none absolute inset-x-0 top-0 z-30 h-0.5 overflow-hidden"
          aria-hidden
        >
          <div className="h-full w-1/3 animate-[progress_1.4s_ease-in-out_infinite] bg-slate-900 motion-reduce:animate-none" />
        </div>
      ) : null}

      {scenarioName && plan.isSuccess ? (
        <div className="pointer-events-none absolute top-4 left-1/2 z-20 -translate-x-1/2">
          <span className="glass inline-flex max-w-[calc(100vw-2rem)] items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium whitespace-nowrap text-violet-900">
            <FlaskConicalIcon className="size-3.5" aria-hidden />
            Simulated weather · {scenarioName}
          </span>
        </div>
      ) : null}

      {plan.isSuccess ? <PlaybackForPlan planId={plan.data.plan_id} /> : null}
      {plan.isSuccess && isDesktop ? (
        <section
          aria-label="Forecast timeline"
          className="glass pointer-events-auto absolute right-[432px] bottom-4 left-[412px] z-10 rounded-2xl px-4 py-3 animate-in fade-in-0 slide-in-from-bottom-2 duration-300"
        >
          <TimelineDock plan={plan.data} />
        </section>
      ) : null}

      {/* One set of panels: floating columns on desktop, a bottom sheet with tabs on mobile. */}
      <div
        className={cn(
          'absolute inset-x-0 bottom-0 z-20 flex flex-col transition-transform duration-300 ease-out motion-reduce:transition-none',
          'lg:pointer-events-none lg:inset-0 lg:translate-y-0 lg:flex-row lg:items-start lg:justify-between lg:p-4',
          sheetOpen ? 'translate-y-0' : 'translate-y-[calc(100%-7.5rem)]',
        )}
      >
        <div className="glass mx-2 flex max-h-[56dvh] flex-col rounded-t-2xl lg:hidden">
          <button
            type="button"
            className="flex items-center justify-center pt-2 pb-1"
            onClick={() => setSheetOpen((open) => !open)}
            aria-expanded={sheetOpen}
            aria-label={sheetOpen ? 'Collapse panel' : 'Expand panel'}
          >
            <span className="h-1 w-10 rounded-full bg-slate-300" />
            <ChevronUpIcon
              className={cn(
                'ml-2 size-4 text-slate-400 transition-transform',
                sheetOpen && 'rotate-180',
              )}
              aria-hidden
            />
          </button>
          <div
            role="tablist"
            aria-label="Panels"
            className="mx-3 mb-2 grid grid-cols-2 rounded-lg bg-slate-100 p-1 text-xs font-medium"
          >
            {(['trip', 'routes'] as const).map((key) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={tab === key}
                onClick={() => {
                  setTab(key)
                  setSheetOpen(true)
                }}
                className={cn(
                  'rounded-md py-1.5 transition-colors',
                  tab === key ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500',
                )}
              >
                {key === 'trip' ? 'Trip' : 'Routes'}
              </button>
            ))}
          </div>
        </div>

        <aside
          aria-label="Trip"
          className={cn(
            'glass mx-2 overflow-y-auto px-4 pb-4 lg:pointer-events-auto lg:mx-0 lg:block lg:max-h-full lg:w-[380px] lg:rounded-2xl lg:p-5',
            '-mt-px max-h-[calc(56dvh-5rem)] rounded-b-none border-t-0 lg:mt-0 lg:border-t',
            tab === 'trip' ? 'block' : 'hidden',
          )}
        >
          <Brand />
          <TripForm
            key={formKey}
            initialValues={initial.values}
            autoSubmit={initial.complete}
            isPending={plan.isPending}
            onSubmit={run}
          />
        </aside>

        <aside
          aria-label="Routes"
          aria-busy={plan.isPending}
          className={cn(
            'glass mx-2 overflow-y-auto px-4 pb-4 lg:pointer-events-auto lg:mx-0 lg:block lg:max-h-full lg:w-[400px] lg:rounded-2xl lg:p-5',
            '-mt-px max-h-[calc(56dvh-5rem)] rounded-b-none border-t-0 lg:mt-0 lg:border-t',
            tab === 'routes' ? 'block' : 'hidden',
          )}
        >
          {plan.isSuccess && !isDesktop ? (
            <section
              aria-label="Forecast timeline"
              className="mb-4 border-b border-slate-200/70 pb-4"
            >
              <TimelineDock plan={plan.data} />
            </section>
          ) : null}
          <ResultsPane
            status={plan.status}
            plan={plan.data}
            error={plan.error}
            loadLb={submitted?.loadLb ?? 0}
            scenarioName={scenarioName}
            onRetry={() => submitted && run(submitted)}
            onDemo={runDemo}
            onUseDeparture={applyDeparture}
          />
        </aside>
      </div>
    </div>
  )
}

function Brand() {
  return (
    <header className="mb-5 hidden items-center gap-2.5 lg:flex">
      <span className="relative grid size-9 place-items-center rounded-xl bg-slate-900 text-white shadow-md shadow-slate-900/25">
        <TruckIcon className="size-[18px]" aria-hidden />
        <CloudLightningIcon
          className="absolute -top-1 -right-1 size-4 rounded-full bg-amber-300 p-0.5 text-slate-900"
          aria-hidden
        />
      </span>
      <div>
        <h1 className="text-[15px] leading-tight font-semibold tracking-tight">
          Weather-aware truck routing
        </h1>
        <p className="text-xs text-slate-500">
          The safest of three routes, checkpoint by checkpoint
        </p>
      </div>
    </header>
  )
}

function MapPlaceholder() {
  return <div className="absolute inset-0 animate-pulse bg-[#e9eef2] motion-reduce:animate-none" />
}

function WebGlFallback() {
  return (
    <div className="absolute inset-0 grid place-items-center p-6">
      <div className="glass max-w-sm rounded-2xl p-5 text-center">
        <MapIcon className="mx-auto size-8 text-slate-400" aria-hidden />
        <p className="mt-2 text-sm font-semibold">The map needs WebGL</p>
        <p className="mt-1 text-xs text-slate-500">
          Your browser or device has WebGL turned off. Route comparisons still work below; turn on
          hardware acceleration to see the map.
        </p>
      </div>
    </div>
  )
}
