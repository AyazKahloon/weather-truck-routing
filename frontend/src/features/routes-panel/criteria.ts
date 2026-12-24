import type { DecidingCriterion, RoutePlan } from '@/shared/api/client'
import { formatAvgRisk, formatDuration, formatMiles } from '@/shared/lib/format'

/** The ranking criteria in priority order (Spec §6), as the WhyTable rows. */
export interface Criterion {
  key: DecidingCriterion
  label: string
  value: (route: RoutePlan) => number
  format: (value: number) => string
}

export const CRITERIA: readonly Criterion[] = [
  {
    key: 'no_travel_mi',
    label: 'No Travel miles',
    value: (r) => r.summary.no_travel_mi,
    format: formatMiles,
  },
  {
    key: 'severe_mi',
    label: 'Severe miles',
    value: (r) => r.summary.severe_mi,
    format: formatMiles,
  },
  { key: 'high_mi', label: 'High miles', value: (r) => r.summary.high_mi, format: formatMiles },
  {
    key: 'avg_risk',
    label: 'Average risk (0-4)',
    value: (r) => r.summary.avg_risk,
    format: formatAvgRisk,
  },
  { key: 'duration_s', label: 'Drive time', value: (r) => r.duration_s, format: formatDuration },
]
