import type { RiskLevelName, RoutePlan } from '@/shared/api/client'
import { riskLevel } from '@/shared/lib/riskColors'

/** Where the truck is at a given hour after departure, and the route's risk segments.
 * Precomputed once per route; each slider frame is then two binary searches. */

const MS_PER_HOUR = 3_600_000
const EARTH_RADIUS_MI = 3958.8

export interface RouteTimeline {
  /** Hours after departure at each checkpoint, ascending. */
  checkpointHours: number[]
  checkpointMiles: number[]
  /** Cumulative miles along the geometry, scaled so the last value is the route distance. */
  geometryMiles: number[]
  geometry: number[][]
  distanceMi: number
  arrivalHour: number
}

export function buildTimeline(route: RoutePlan, departureUtc: string): RouteTimeline {
  const start = Date.parse(departureUtc)
  const checkpointHours = route.checkpoints.map(
    (c) => (Date.parse(c.eta_utc) - start) / MS_PER_HOUR,
  )
  const checkpointMiles = route.checkpoints.map((c) => c.mile)
  const geometryMiles = cumulativeMiles(route.geometry, route.distance_mi)
  return {
    checkpointHours,
    checkpointMiles,
    geometryMiles,
    geometry: route.geometry,
    distanceMi: route.distance_mi,
    arrivalHour: checkpointHours[checkpointHours.length - 1] ?? 0,
  }
}

/** Miles driven after `hour` hours, interpolated between checkpoint ETAs. */
export function mileAtHour(timeline: RouteTimeline, hour: number): number {
  return interpolate(timeline.checkpointHours, timeline.checkpointMiles, hour)
}

/** [lon, lat] on the road at `mile`, so the marker follows the geometry, not straight lines
 * between checkpoints. */
export function pointAtMile(timeline: RouteTimeline, mile: number): [number, number] {
  const { geometryMiles, geometry } = timeline
  const i = upperIndex(geometryMiles, mile)
  const a = geometry[Math.max(0, i - 1)] ?? [0, 0]
  const b = geometry[i] ?? a
  const m0 = geometryMiles[Math.max(0, i - 1)] ?? 0
  const m1 = geometryMiles[i] ?? m0
  const f = m1 > m0 ? (mile - m0) / (m1 - m0) : 0
  const clamped = Math.min(1, Math.max(0, f))
  return [
    (a[0] ?? 0) + ((b[0] ?? 0) - (a[0] ?? 0)) * clamped,
    (a[1] ?? 0) + ((b[1] ?? 0) - (a[1] ?? 0)) * clamped,
  ]
}

export interface RiskSegment {
  /** Index of the checkpoint that starts the segment. */
  index: number
  startMi: number
  endMi: number
  level: RiskLevelName
}

/** Each stretch between two checkpoints takes the worse of its two levels (D5), the same rule
 * the backend uses for the risk-miles totals, so the strip and the cards always agree. */
export function riskSegments(route: RoutePlan): RiskSegment[] {
  const segments: RiskSegment[] = []
  for (let i = 0; i + 1 < route.checkpoints.length; i++) {
    const a = route.checkpoints[i]
    const b = route.checkpoints[i + 1]
    if (!a || !b) continue
    const worse =
      riskLevel(a.risk.level).rank >= riskLevel(b.risk.level).rank ? a.risk.level : b.risk.level
    segments.push({ index: i, startMi: a.mile, endMi: b.mile, level: worse })
  }
  return segments
}

function interpolate(xs: readonly number[], ys: readonly number[], x: number): number {
  if (xs.length === 0) return 0
  if (x <= (xs[0] ?? 0)) return ys[0] ?? 0
  if (x >= (xs[xs.length - 1] ?? 0)) return ys[ys.length - 1] ?? 0
  const i = upperIndex(xs, x)
  const x0 = xs[i - 1] ?? 0
  const x1 = xs[i] ?? x0
  const y0 = ys[i - 1] ?? 0
  const y1 = ys[i] ?? y0
  return x1 > x0 ? y0 + ((y1 - y0) * (x - x0)) / (x1 - x0) : y0
}

/** First index whose value is >= x (binary search; values ascending). */
function upperIndex(values: readonly number[], x: number): number {
  let lo = 0
  let hi = values.length - 1
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if ((values[mid] ?? 0) < x) lo = mid + 1
    else hi = mid
  }
  return lo
}

function cumulativeMiles(geometry: readonly number[][], distanceMi: number): number[] {
  const miles = [0]
  let total = 0
  for (let i = 1; i < geometry.length; i++) {
    total += haversineMi(geometry[i - 1] ?? [0, 0], geometry[i] ?? [0, 0])
    miles.push(total)
  }
  const scale = total > 0 ? distanceMi / total : 0
  return miles.map((m) => m * scale)
}

function haversineMi(a: readonly number[], b: readonly number[]): number {
  const toRad = Math.PI / 180
  const lat1 = (a[1] ?? 0) * toRad
  const lat2 = (b[1] ?? 0) * toRad
  const dLat = lat2 - lat1
  const dLon = ((b[0] ?? 0) - (a[0] ?? 0)) * toRad
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(h)))
}
