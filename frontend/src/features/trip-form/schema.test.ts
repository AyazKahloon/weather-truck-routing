import { describe, expect, it } from 'vitest'
import { defaultValues, makeTripSchema, toPlanRequest, type TripFormValues } from './schema'
import { decodeTrip, encodeTrip } from './urlState'

// 2026-12-28 12:00 UTC is 06:00 in Dallas (CST).
const NOW = new Date('2026-12-28T12:00:00Z')
const schema = makeTripSchema(() => NOW)
const DALLAS = { label: 'Dallas, TX, USA', lat: 32.7767, lon: -96.797, tz: 'America/Chicago' }
const DENVER = { label: 'Denver, CO, USA', lat: 39.7392, lon: -104.9903, tz: 'America/Denver' }

function valid(overrides: Partial<TripFormValues> = {}): TripFormValues {
  return {
    ...defaultValues(NOW),
    origin: DALLAS,
    destination: DENVER,
    departureLocal: '2026-12-28T08:00',
    ...overrides,
  }
}

function messages(values: TripFormValues): Record<string, string> {
  const result = schema.safeParse(values)
  if (result.success) return {}
  return Object.fromEntries(result.error.issues.map((i) => [i.path.join('.'), i.message]))
}

describe('trip form validation', () => {
  it('accepts a complete trip', () => {
    expect(messages(valid())).toEqual({})
  })

  it('asks for both places to be picked from the suggestions', () => {
    expect(messages(valid({ origin: null, destination: null }))).toEqual({
      origin: 'Choose a starting point from the suggestions.',
      destination: 'Choose a destination from the suggestions.',
    })
  })

  it('rejects the same place twice', () => {
    expect(messages(valid({ destination: { ...DALLAS, label: 'Dallas' } }))).toEqual({
      destination: 'Origin and destination must be different places.',
    })
  })

  it.each([
    [0, 'Load must be at least 1 lb.'],
    [80_001, "Load can't exceed 80,000 lb (the US federal gross limit)."],
    [Number.NaN, 'Enter the load weight in pounds.'],
  ])('rejects a load of %d lb', (loadLb, message) => {
    expect(messages(valid({ loadLb }))).toEqual({ loadLb: message })
  })

  it('accepts the load limits themselves', () => {
    expect(messages(valid({ loadLb: 1 }))).toEqual({})
    expect(messages(valid({ loadLb: 80_000 }))).toEqual({})
  })

  it('compares departure with the wall-clock time at the origin (D9)', () => {
    // 05:00 Dallas time is an hour ago: still accepted. 04:59 is not.
    expect(messages(valid({ departureLocal: '2026-12-28T05:00' }))).toEqual({})
    expect(messages(valid({ departureLocal: '2026-12-28T04:59' }))).toEqual({
      departureLocal: 'This departure time is in the past at the origin.',
    })
  })

  it('rejects departures beyond the forecast', () => {
    expect(messages(valid({ departureLocal: '2027-01-20T08:00' }))).toEqual({
      departureLocal: 'Weather forecasts only reach about 15 days ahead.',
    })
  })

  it('requires a departure time', () => {
    expect(messages(valid({ departureLocal: '' }))).toEqual({
      departureLocal: 'Pick a departure date and time.',
    })
  })

  it('sends the live forecast as a null scenario', () => {
    expect(toPlanRequest(valid()).scenario).toBeNull()
    expect(toPlanRequest(valid({ scenario: 'calm' })).scenario).toBe('calm')
  })
})

describe('shareable URL', () => {
  it('round-trips a trip', () => {
    const trip = valid({ loadLb: 45_000, intervalMi: 10, scenario: 'high-wind-plains' })
    const decoded = decodeTrip(`?${encodeTrip(trip)}`, defaultValues(NOW))
    expect(decoded).toEqual({ values: trip, complete: true })
  })

  it('runs a link without a departure at the default departure (evergreen demo links)', () => {
    const trip = valid()
    const params = new URLSearchParams(encodeTrip(trip))
    params.delete('depart')
    const decoded = decodeTrip(`?${params.toString()}`, defaultValues(NOW))
    expect(decoded.complete).toBe(true)
    expect(decoded.values.departureLocal).toBe(defaultValues(NOW).departureLocal)
  })

  it('ignores malformed values and does not auto-run an incomplete trip', () => {
    const decoded = decodeTrip('?from=Dallas&from_at=abc&every=7&depart=soon', defaultValues(NOW))
    expect(decoded.complete).toBe(false)
    expect(decoded.values).toEqual(defaultValues(NOW))
  })
})
