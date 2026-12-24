import { describe, expect, it } from 'vitest'
import type { CheckpointPlan, RiskLevelName, RoutePlan } from '@/shared/api/client'
import { buildTimeline, mileAtHour, pointAtMile, riskSegments } from './routeTimeline'

const DEPART = '2026-12-28T14:00:00Z'

function checkpoint(index: number, mile: number, hours: number, level: RiskLevelName) {
  return {
    index,
    mile,
    lat: 0,
    lon: mile / 69,
    eta_utc: new Date(Date.parse(DEPART) + hours * 3_600_000).toISOString(),
    tz: 'America/Chicago',
    weather: { wind_mph: 10, gust_mph: 15, rain_in_hr: 0, snow_in_hr: 0 },
    risk: { level, drivers: [], rule: null },
    data_missing: false,
  } as unknown as CheckpointPlan
}

// A straight 100-mile road along the equator, checkpoints at 0, 50 and 100 mi.
const ROUTE = {
  id: 'A',
  distance_mi: 100,
  duration_s: 2 * 3600,
  geometry: [
    [0, 0],
    [0.7236, 0],
    [1.4472, 0],
  ],
  checkpoints: [
    checkpoint(0, 0, 0, 'LOW'),
    checkpoint(1, 50, 0.5, 'SEVERE'),
    checkpoint(2, 100, 2, 'MODERATE'),
  ],
  summary: {},
} as unknown as RoutePlan

describe('truck position on the timeline', () => {
  const timeline = buildTimeline(ROUTE, DEPART)

  it('interpolates miles between checkpoint ETAs', () => {
    expect(mileAtHour(timeline, 0)).toBe(0)
    expect(mileAtHour(timeline, 0.25)).toBeCloseTo(25)
    expect(mileAtHour(timeline, 1.25)).toBeCloseTo(75)
  })

  it('stays at the ends before departure and after arrival', () => {
    expect(mileAtHour(timeline, -1)).toBe(0)
    expect(mileAtHour(timeline, 30)).toBe(100)
    expect(timeline.arrivalHour).toBe(2)
  })

  it('places the truck on the road geometry', () => {
    const [lon, lat] = pointAtMile(timeline, 50)
    expect(lon).toBeCloseTo(0.7236, 3)
    expect(lat).toBe(0)
    expect(pointAtMile(timeline, 100)[0]).toBeCloseTo(1.4472, 3)
  })
})

describe('riskSegments', () => {
  it('gives each stretch the worse of its two checkpoints (D5)', () => {
    expect(riskSegments(ROUTE)).toEqual([
      { index: 0, startMi: 0, endMi: 50, level: 'SEVERE' },
      { index: 1, startMi: 50, endMi: 100, level: 'SEVERE' },
    ])
  })
})
