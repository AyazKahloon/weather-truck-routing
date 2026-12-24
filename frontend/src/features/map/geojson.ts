import type { FeatureCollection, LineString, Point } from 'geojson'
import type { PlanResponse, RoutePlan } from '@/shared/api/client'
import { riskLevel } from '@/shared/lib/riskColors'

/** Map data, built once per plan (not per render): sources only change when the plan does. */

export interface RouteProps {
  id: string
  sortKey: number
}

export interface CheckpointProps {
  key: string
  routeId: string
  index: number
  level: string
  rank: number
}

export interface LabelProps {
  id: string
}

export interface EndpointProps {
  kind: 'origin' | 'destination'
}

export function routeFeatures(plan: PlanResponse): FeatureCollection<LineString, RouteProps> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((route) => ({
      type: 'Feature',
      properties: {
        id: route.id,
        // The recommended route is drawn on top (Spec §10.2).
        sortKey: route.id === plan.recommended_route_id ? 1 : 0,
      },
      geometry: { type: 'LineString', coordinates: route.geometry },
    })),
  }
}

export function checkpointFeatures(plan: PlanResponse): FeatureCollection<Point, CheckpointProps> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route) =>
      route.checkpoints.map((checkpoint) => ({
        type: 'Feature' as const,
        properties: {
          key: checkpointKey(route.id, checkpoint.index),
          routeId: route.id,
          index: checkpoint.index,
          level: checkpoint.risk.level,
          rank: riskLevel(checkpoint.risk.level).rank,
        },
        geometry: { type: 'Point' as const, coordinates: [checkpoint.lon, checkpoint.lat] },
      })),
    ),
  }
}

/** One letter badge per route, placed where the routes are most likely to be apart. */
export function labelFeatures(plan: PlanResponse): FeatureCollection<Point, LabelProps> {
  const positions = [0.5, 0.38, 0.62]
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((route, i) => ({
      type: 'Feature',
      properties: { id: route.id },
      geometry: { type: 'Point', coordinates: pointAlong(route, positions[i] ?? 0.5) },
    })),
  }
}

export function endpointFeatures(plan: PlanResponse): FeatureCollection<Point, EndpointProps> {
  const first = plan.routes[0]?.geometry
  const start = first?.[0]
  const end = first?.[first.length - 1]
  if (!start || !end) return { type: 'FeatureCollection', features: [] }
  return {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        properties: { kind: 'origin' },
        geometry: { type: 'Point', coordinates: start },
      },
      {
        type: 'Feature',
        properties: { kind: 'destination' },
        geometry: { type: 'Point', coordinates: end },
      },
    ],
  }
}

export function checkpointKey(routeId: string, index: number): string {
  return `${routeId}-${index}`
}

function pointAlong(route: RoutePlan, fraction: number): number[] {
  const index = Math.min(route.geometry.length - 1, Math.floor(route.geometry.length * fraction))
  return route.geometry[index] ?? [0, 0]
}

export type Bounds = [[number, number], [number, number]]

export function planBounds(plan: PlanResponse): Bounds | null {
  let minLon = Infinity
  let minLat = Infinity
  let maxLon = -Infinity
  let maxLat = -Infinity
  for (const route of plan.routes) {
    for (const [lon, lat] of route.geometry) {
      if (lon === undefined || lat === undefined) continue
      if (lon < minLon) minLon = lon
      if (lon > maxLon) maxLon = lon
      if (lat < minLat) minLat = lat
      if (lat > maxLat) maxLat = lat
    }
  }
  return Number.isFinite(minLon)
    ? [
        [minLon, minLat],
        [maxLon, maxLat],
      ]
    : null
}
