import type { FeatureCollection, Point } from 'geojson'
import type { ExpressionSpecification } from 'maplibre-gl'
import type { HeatmapResponse } from '@/shared/api/client'

/** Heatmap data, built ONCE per plan (Spec §10.4 rule 2): one FeatureCollection whose features
 * carry every hour as a property, h0 … h48, holding the risk level scaled to 0–1. Moving the
 * slider then only swaps the layer's weight expression: no refetch, no setData. */

const MAX_LEVEL = 4
/** Payloads above this are parsed in a Web Worker (§10.4 rule 7). */
export const WORKER_THRESHOLD_CHARS = 50_000
const FALLBACK_SPACING_DEG = 0.25

export type HeatmapProps = Record<string, number>

export interface HeatmapData {
  collection: FeatureCollection<Point, HeatmapProps>
  /** Hours available from departure (49 normally; fewer near the end of the forecast). */
  hours: number
  startUtc: string
  /** Grid step in degrees (the same in latitude and longitude). */
  spacingDeg: number
  /** Mean latitude, to convert the step to screen pixels. */
  midLat: number
}

export function buildHeatmap(response: HeatmapResponse): HeatmapData {
  const { points, levels, hours } = response
  const features: HeatmapData['collection']['features'] = []
  let latSum = 0
  for (let i = 0; i < points.length; i++) {
    const point = points[i]
    if (!point || point.length < 2) continue
    const [lon = 0, lat = 0] = point
    const row = levels[i] ?? []
    const properties: HeatmapProps = { id: i }
    for (let h = 0; h < hours; h++) properties[`h${h}`] = (row[h] ?? 0) / MAX_LEVEL
    features.push({
      type: 'Feature',
      properties,
      geometry: { type: 'Point', coordinates: [lon, lat] },
    })
    latSum += lat
  }
  return {
    collection: { type: 'FeatureCollection', features },
    hours,
    startUtc: response.start_utc,
    spacingDeg: gridSpacing(points),
    midLat: features.length ? latSum / features.length : 0,
  }
}

/** The grid is regular, so the smallest gap between distinct latitudes is the step. */
export function gridSpacing(points: readonly (readonly number[])[]): number {
  const lats = [...new Set(points.map((p) => p[1]).filter((v) => v !== undefined))].sort(
    (a, b) => a - b,
  )
  let best = Infinity
  for (let i = 1; i < lats.length; i++) {
    const gap = (lats[i] as number) - (lats[i - 1] as number)
    if (gap > 1e-6 && gap < best) best = gap
  }
  return Number.isFinite(best) ? best : FALLBACK_SPACING_DEG
}

/** How strongly each hourly layer shows at a slider position (Spec §10.4 rule 2, adapted).
 * h = floor(hour), f = hour - h: hour h and hour h + 1 share the frame.
 *
 * Blending `heatmap-weight` per frame makes MapLibre re-tile the whole source on every frame,
 * because the weight is data-driven. Instead each forecast hour is its own heatmap layer with a
 * fixed weight, and the slider cross-fades the two around it with `heatmap-opacity`, which only
 * repaints. Square roots keep the combined shade close to constant halfway between two hours. */
export function hourOpacities(hour: number, hours: number): Map<number, number> {
  const last = Math.max(0, hours - 1)
  const clamped = Math.min(Math.max(hour, 0), last)
  const h = Math.floor(clamped)
  const f = clamped - h
  const lit = new Map<number, number>([[h, Math.sqrt(1 - f)]])
  if (h < last && f > 0) lit.set(h + 1, Math.sqrt(f))
  return lit
}

/** Each point's kernel spans a little more than one grid step, so neighbours merge into a
 * continuous surface at every zoom. Web Mercator: 512 px per 360° at zoom 0, doubling per
 * zoom level; a degree of latitude is 1/cos(lat) taller than a degree of longitude. */
const RADIUS_STEPS = 1.15

export function radiusExpression(spacingDeg: number, midLat: number): ExpressionSpecification {
  const latStretch = 1 / Math.cos((Math.min(Math.abs(midLat), 70) * Math.PI) / 180)
  const radiusAt = (zoom: number) =>
    Math.max(1, ((spacingDeg * 512) / 360) * 2 ** zoom * latStretch * RADIUS_STEPS)
  return ['interpolate', ['exponential', 2], ['zoom'], 2, radiusAt(2), 10, radiusAt(10)]
}

export async function parseHeatmap(
  text: string,
  threshold = WORKER_THRESHOLD_CHARS,
): Promise<HeatmapData> {
  if (text.length > threshold && typeof Worker !== 'undefined') return parseInWorker(text)
  return buildHeatmap(JSON.parse(text) as HeatmapResponse)
}

function parseInWorker(text: string): Promise<HeatmapData> {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./heatmap.worker.ts', import.meta.url), {
      type: 'module',
    })
    worker.onmessage = (event: MessageEvent<HeatmapData>) => {
      resolve(event.data)
      worker.terminate()
    }
    worker.onerror = (event) => {
      reject(new Error(event.message || 'Could not read the weather layer.'))
      worker.terminate()
    }
    worker.postMessage(text)
  })
}

const DEFAULT_MAX_HOUR = 48

/** Last slider hour: 48, or less when the forecast ends sooner; 48 until the data arrives. */
export function heatmapMaxHour(hours: number | undefined): number {
  return hours ? Math.min(DEFAULT_MAX_HOUR, Math.max(1, hours - 1)) : DEFAULT_MAX_HOUR
}
