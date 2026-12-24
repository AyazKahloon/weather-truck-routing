import { FlaskConicalIcon, InfoIcon, OctagonAlertIcon, ShieldCheckIcon } from 'lucide-react'
import type { DepartureAdvice, PlanResponse } from '@/shared/api/client'
import { formatPounds } from '@/shared/lib/format'
import { DepartureAdviceCard } from './DepartureAdviceCard'
import { RouteCard } from './RouteCard'
import { WhyTable } from './WhyTable'

interface RoutesPanelProps {
  plan: PlanResponse
  loadLb: number
  scenarioName: string | null
  onUseDeparture: (advice: DepartureAdvice) => void
}

export function RoutesPanel({ plan, loadLb, scenarioName, onUseDeparture }: RoutesPanelProps) {
  const notices = splitNotice(plan.notice)

  return (
    <div className="flex flex-col gap-4">
      <section aria-labelledby="recommendation-heading">
        <div className="flex items-start gap-3 rounded-xl bg-slate-900 p-4 text-white">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/10">
            <ShieldCheckIcon className="size-5 text-emerald-300" aria-hidden />
          </span>
          <div className="min-w-0">
            <h2 id="recommendation-heading" className="text-sm font-semibold">
              Take Route {plan.recommended_route_id}
            </h2>
            <p className="mt-0.5 text-[13px] leading-snug text-slate-300">{plan.reason}</p>
            <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-400">
              <span>Load {formatPounds(loadLb)}</span>
              {scenarioName ? (
                <span className="inline-flex items-center gap-1 text-violet-300">
                  <FlaskConicalIcon className="size-3" aria-hidden />
                  Simulated weather: {scenarioName}
                </span>
              ) : (
                <span>Live forecast</span>
              )}
            </p>
          </div>
        </div>
        {notices.warning ? (
          <p
            role="alert"
            className="mt-2 flex items-start gap-2 rounded-lg bg-purple-50 p-2.5 text-xs text-purple-950 ring-1 ring-purple-200"
          >
            <OctagonAlertIcon className="mt-px size-4 shrink-0 text-purple-800" aria-hidden />
            {notices.warning}
          </p>
        ) : null}
        {notices.info ? (
          <p className="mt-2 flex items-start gap-2 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700 ring-1 ring-slate-200">
            <InfoIcon className="mt-px size-4 shrink-0 text-slate-500" aria-hidden />
            {notices.info}
          </p>
        ) : null}
      </section>

      {plan.departure_advice ? (
        <DepartureAdviceCard advice={plan.departure_advice} onUse={onUseDeparture} />
      ) : null}

      <section aria-label="Routes" className="flex flex-col gap-2">
        {plan.routes.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            recommended={route.id === plan.recommended_route_id}
          />
        ))}
      </section>

      {plan.routes.length > 1 ? (
        <section aria-labelledby="why-heading">
          <h3 id="why-heading" className="mb-2 text-xs font-semibold text-slate-900">
            Why this route
          </h3>
          <WhyTable
            routes={plan.routes}
            recommendedRouteId={plan.recommended_route_id}
            decidingCriterion={plan.deciding_criterion}
          />
        </section>
      ) : null}
    </div>
  )
}

/** The backend joins the "fewer routes" notice and the No Travel warning (§9); the warning
 * deserves an alert, the notice is information. */
function splitNotice(notice: string | null): { info: string | null; warning: string | null } {
  if (!notice) return { info: null, warning: null }
  const sentences = notice.split(/(?<=\.)\s+/)
  const warning = sentences.filter((s) => s.includes('No Travel')).join(' ')
  const info = sentences.filter((s) => !s.includes('No Travel')).join(' ')
  return { info: info || null, warning: warning || null }
}
