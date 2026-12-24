import { describe, expect, it } from 'vitest'
import { formatAvgRisk, formatDuration, formatEta, formatMiles, wallClock } from './format'

describe('formatDuration', () => {
  it.each([
    [0, '0m'],
    [59 * 60, '59m'],
    [3600, '1h 0m'],
    [13 * 3600 + 13 * 60, '13h 13m'],
    [13 * 3600 + 13 * 60 + 40, '13h 14m'],
  ])('%d seconds is %s', (seconds, expected) => {
    expect(formatDuration(seconds)).toBe(expected)
  })
})

describe('formatMiles', () => {
  it('keeps one decimal under 100 miles', () => {
    expect(formatMiles(25)).toBe('25.0 mi')
    expect(formatMiles(0.04)).toBe('0.0 mi')
  })
  it('rounds and groups long distances', () => {
    expect(formatMiles(887.6)).toBe('888 mi')
    expect(formatMiles(2790.2)).toBe('2,790 mi')
  })
})

describe('formatAvgRisk', () => {
  it('shows two decimals', () => {
    expect(formatAvgRisk(0)).toBe('0.00')
    expect(formatAvgRisk(1.234)).toBe('1.23')
  })
})

describe('formatEta (local time at the checkpoint, D10)', () => {
  const eta = '2026-12-28T14:00:00Z'
  it('shows Central time in Dallas', () => {
    expect(formatEta(eta, 'America/Chicago')).toBe('Mon 8:00 AM CST')
  })
  it('shows Mountain time in Denver for the same instant', () => {
    expect(formatEta(eta, 'America/Denver')).toBe('Mon 7:00 AM MST')
  })
  it('handles Arizona, which skips daylight time', () => {
    expect(formatEta('2026-07-01T19:00:00Z', 'America/Phoenix')).toBe('Wed 12:00 PM MST')
  })
})

describe('wallClock', () => {
  it('gives the wall-clock time in the zone as YYYY-MM-DDTHH:mm', () => {
    const at = new Date('2026-12-28T05:30:00Z')
    expect(wallClock('America/New_York', at)).toBe('2026-12-28T00:30')
    expect(wallClock('America/Los_Angeles', at)).toBe('2026-12-27T21:30')
  })
})
