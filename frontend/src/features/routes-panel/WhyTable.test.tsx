import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { RoutePlan } from '@/shared/api/client'
import { WhyTable } from './WhyTable'

function route(id: string, high: number, severe: number, hours: number): RoutePlan {
  return {
    id,
    geometry: [],
    distance_mi: 500,
    duration_s: hours * 3600,
    checkpoints: [],
    summary: {
      low_mi: 500 - high - severe,
      moderate_mi: 0,
      high_mi: high,
      severe_mi: severe,
      no_travel_mi: 0,
      avg_risk: (high * 2 + severe * 3) / 500,
    },
  }
}

// The brief's worked example: A 50 severe/10 h, B 75 high/11 h, C 25 high/12 h. C wins on severe.
const ROUTES = [route('A', 0, 50, 10), route('B', 75, 0, 11), route('C', 25, 0, 12)]

describe('WhyTable', () => {
  it('lists criteria in ranking order', () => {
    render(<WhyTable routes={ROUTES} recommendedRouteId="C" decidingCriterion="severe_mi" />)
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows.map((r) => within(r).getByRole('rowheader').textContent)).toEqual([
      'No Travel miles',
      'Severe milesdecided',
      'High miles',
      'Average risk (0-4)',
      'Drive time',
    ])
  })

  it('highlights only the deciding criterion', () => {
    render(<WhyTable routes={ROUTES} recommendedRouteId="C" decidingCriterion="severe_mi" />)
    const deciding = screen.getAllByRole('row').filter((r) => r.dataset.deciding)
    expect(deciding).toHaveLength(1)
    expect(deciding[0]).toHaveAttribute('aria-current', 'true')
    expect(within(deciding[0] as HTMLElement).getByRole('rowheader')).toHaveTextContent(
      'Severe miles',
    )
    expect(screen.getAllByText('decided')).toHaveLength(1)
  })

  it('marks the recommended column and shows the values', () => {
    render(<WhyTable routes={ROUTES} recommendedRouteId="C" decidingCriterion="severe_mi" />)
    expect(screen.getByRole('columnheader', { name: /^C\s*\(recommended\)$/ })).toBeInTheDocument()
    expect(screen.getByText('12h 0m')).toBeInTheDocument()
    expect(screen.getByText('75.0 mi')).toBeInTheDocument()
  })

  it('highlights nothing when there is no deciding criterion', () => {
    render(<WhyTable routes={ROUTES} recommendedRouteId="A" decidingCriterion={null} />)
    expect(screen.queryByText('decided')).not.toBeInTheDocument()
  })
})
