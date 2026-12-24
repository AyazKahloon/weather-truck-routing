import { ArrowLeftIcon } from 'lucide-react'
import { memo } from 'react'
import type { DecidingCriterion, RoutePlan } from '@/shared/api/client'
import { cn } from '@/shared/lib/utils'
import { CRITERIA } from './criteria'

interface WhyTableProps {
  routes: readonly RoutePlan[]
  recommendedRouteId: string
  decidingCriterion: DecidingCriterion | null
}

/** Side-by-side comparison in ranking priority order (Spec §6). The row that separated the
 * winner from the runner-up is highlighted and labelled, so "why" is readable at a glance;
 * rows above it are ties, rows below it did not matter. */
export const WhyTable = memo(function WhyTable({
  routes,
  recommendedRouteId,
  decidingCriterion,
}: WhyTableProps) {
  const decidingIndex = CRITERIA.findIndex((c) => c.key === decidingCriterion)

  return (
    <table className="w-full border-separate border-spacing-0 text-xs tabular-nums">
      <caption className="sr-only">
        Route comparison in ranking order. The deciding criterion is highlighted.
      </caption>
      <thead>
        <tr>
          <th scope="col" className="pb-1.5 text-left font-medium text-slate-500">
            Compared in this order
          </th>
          {routes.map((route) => (
            <th
              key={route.id}
              scope="col"
              className={cn(
                'pb-1.5 pl-3 text-right font-semibold',
                route.id === recommendedRouteId ? 'text-slate-900' : 'text-slate-500',
              )}
            >
              {route.id}
              {route.id === recommendedRouteId ? (
                <span className="sr-only"> (recommended)</span>
              ) : null}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {CRITERIA.map((criterion, index) => {
          const deciding = index === decidingIndex
          return (
            <tr
              key={criterion.key}
              data-deciding={deciding || undefined}
              aria-current={deciding ? 'true' : undefined}
              className={cn(
                deciding && '[&>*]:bg-amber-50',
                decidingIndex >= 0 && index > decidingIndex && 'opacity-55',
              )}
            >
              <th
                scope="row"
                className={cn(
                  'border-t border-slate-100 py-1.5 pr-2 text-left font-normal whitespace-nowrap text-slate-600',
                  deciding && 'rounded-l-md border-transparent pl-1.5 font-semibold text-slate-900',
                )}
              >
                <span className="inline-flex items-center gap-1">
                  {criterion.label}
                  {deciding ? (
                    <span className="inline-flex items-center gap-0.5 text-[10px] font-semibold tracking-wide text-amber-800 uppercase">
                      <ArrowLeftIcon className="size-3" aria-hidden />
                      decided
                    </span>
                  ) : null}
                </span>
              </th>
              {routes.map((route, column) => (
                <td
                  key={route.id}
                  className={cn(
                    'border-t border-slate-100 py-1.5 pl-3 text-right whitespace-nowrap',
                    route.id === recommendedRouteId
                      ? 'font-semibold text-slate-900'
                      : 'text-slate-600',
                    deciding && 'border-transparent',
                    deciding && column === routes.length - 1 && 'rounded-r-md pr-1.5',
                  )}
                >
                  {criterion.format(criterion.value(route))}
                </td>
              ))}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
})
