import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { DepartureAdvice } from '@/shared/api/client'
import { wallClock } from '@/shared/lib/format'
import { DepartureAdviceCard } from './DepartureAdviceCard'

const ADVICE: DepartureAdvice = {
  departure_utc: '2026-12-28T18:00:00Z',
  offset_hours: 4,
  route_id: 'A',
  criterion: 'severe_mi',
  reason: 'Leaving at Mon 12:00 PM avoids all 50 severe miles (Route A).',
}

describe('DepartureAdviceCard', () => {
  it('shows how long to wait and why', () => {
    render(<DepartureAdviceCard advice={ADVICE} onUse={() => {}} />)

    expect(screen.getByRole('heading', { name: 'Wait 4 hours?' })).toBeInTheDocument()
    expect(screen.getByText(ADVICE.reason)).toBeInTheDocument()
  })

  it('hands the advice back when the driver takes it', () => {
    const onUse = vi.fn()
    render(<DepartureAdviceCard advice={ADVICE} onUse={onUse} />)

    fireEvent.click(screen.getByRole('button', { name: 'Use this time' }))

    expect(onUse).toHaveBeenCalledWith(ADVICE)
  })

  it('becomes the form departure in origin local time', () => {
    expect(wallClock('America/Chicago', new Date(ADVICE.departure_utc))).toBe('2026-12-28T12:00')
  })
})
