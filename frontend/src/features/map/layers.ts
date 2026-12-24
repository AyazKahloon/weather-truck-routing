import type { ExpressionSpecification } from 'maplibre-gl'
import type { LayerProps } from 'react-map-gl/maplibre'
import type { RiskLevelName } from '@/shared/api/client'
import { riskLevel } from '@/shared/lib/riskColors'

/** Layer styles as module-level constants (Spec §10.4 rule 4): stable references, so React
 * never asks MapLibre to re-apply a style. Interaction (hover, selection) is expressed with
 * feature-state and changed imperatively. Routes use ink, not hue, so they never compete with
 * the risk colours of the checkpoints. */

export const SOURCE = {
  routes: 'routes',
  checkpoints: 'checkpoints',
  labels: 'route-labels',
  endpoints: 'endpoints',
  heatmap: 'heatmap',
} as const

export const LAYER = {
  routeCasing: 'route-casing',
  routeLine: 'route-line',
  checkpoints: 'checkpoints',
  labelBadge: 'route-label-badge',
  labelText: 'route-label-text',
  endpoints: 'endpoints',
  heatmap: 'heatmap',
} as const

const INK = '#0f172a'
const MUTED = '#94a3b8'
const HOVER = '#475569'
const SURFACE = '#ffffff'

const selected: ExpressionSpecification = ['boolean', ['feature-state', 'selected'], false]
const hovered: ExpressionSpecification = ['boolean', ['feature-state', 'hover'], false]
const recommended: ExpressionSpecification = ['==', ['get', 'sortKey'], 1]

const colorOf = (name: RiskLevelName) => riskLevel(name).color

const riskColor: ExpressionSpecification = [
  'match',
  ['get', 'level'],
  'LOW',
  colorOf('LOW'),
  'MODERATE',
  colorOf('MODERATE'),
  'HIGH',
  colorOf('HIGH'),
  'SEVERE',
  colorOf('SEVERE'),
  'NO_TRAVEL',
  colorOf('NO_TRAVEL'),
  MUTED,
]

/** MapLibre allows zoom only as the input of a top-level interpolate, so data-driven parts
 * go inside each stop: width doubles from zoom 4 to 10, recommended route a bit wider. */
const zoomWidth = (recommendedWidth: number, otherWidth: number): ExpressionSpecification => [
  'interpolate',
  ['linear'],
  ['zoom'],
  4,
  ['case', recommended, recommendedWidth, otherWidth],
  10,
  ['case', recommended, recommendedWidth * 2, otherWidth * 2],
]

/** Radius grows with rank (a second channel beside colour) and on hover. */
const checkpointRadius = (base: number): ExpressionSpecification => [
  '+',
  base,
  ['*', ['get', 'rank'], 0.9],
  ['case', hovered, 2.5, 0],
]

export const routeCasingLayer: LayerProps = {
  id: LAYER.routeCasing,
  type: 'line',
  source: SOURCE.routes,
  layout: { 'line-join': 'round', 'line-cap': 'round', 'line-sort-key': ['get', 'sortKey'] },
  paint: {
    'line-color': SURFACE,
    'line-width': zoomWidth(8, 6),
    'line-opacity': ['case', selected, 1, 0.8],
  },
}

export const routeLineLayer: LayerProps = {
  id: LAYER.routeLine,
  type: 'line',
  source: SOURCE.routes,
  layout: { 'line-join': 'round', 'line-cap': 'round', 'line-sort-key': ['get', 'sortKey'] },
  paint: {
    'line-color': ['case', selected, INK, hovered, HOVER, MUTED],
    'line-width': zoomWidth(4.5, 3),
    'line-opacity': ['case', selected, 1, hovered, 0.95, 0.75],
    'line-color-transition': { duration: 200 },
  },
}

/** Size grows with the level, a second channel beside colour; a 2px surface ring keeps each
 * dot legible on top of the route line. */
export const checkpointLayer: LayerProps = {
  id: LAYER.checkpoints,
  type: 'circle',
  source: SOURCE.checkpoints,
  paint: {
    'circle-color': riskColor,
    'circle-radius': [
      'interpolate',
      ['linear'],
      ['zoom'],
      4,
      checkpointRadius(3),
      9,
      checkpointRadius(5),
    ],
    'circle-stroke-color': SURFACE,
    'circle-stroke-width': ['case', hovered, 3, 2],
    // Start hidden: the map shows grey route lines first, then fades checkpoints in
    // (progressive rendering, §10.4 rule 6). MapView sets these to 1.
    'circle-opacity': 0,
    'circle-stroke-opacity': 0,
  },
}

export const CHECKPOINT_FADE_MS = 400

/** Colour by accumulated risk weight (level / 4). Low risk stays transparent so the shading
 * only marks weather worth noticing; the stops sit on the levels' own colours. */
const rgba = (hex: string, alpha: number) => {
  const n = Number.parseInt(hex.slice(1), 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`
}

export const heatmapLayer = {
  id: LAYER.heatmap,
  type: 'heatmap',
  source: SOURCE.heatmap,
  maxzoom: 10,
  paint: {
    'heatmap-weight': ['get', 'h0'],
    // Tuned so an area of uniform level L reaches a density of about L / 4 (see heatmapData).
    'heatmap-intensity': 2.1,
    'heatmap-color': [
      'interpolate',
      ['linear'],
      ['heatmap-density'],
      0,
      'rgba(0, 0, 0, 0)',
      0.1,
      rgba(colorOf('MODERATE'), 0),
      0.25,
      rgba(colorOf('MODERATE'), 0.42),
      0.5,
      rgba(colorOf('HIGH'), 0.5),
      0.75,
      rgba(colorOf('SEVERE'), 0.55),
      1,
      rgba(colorOf('NO_TRAVEL'), 0.6),
    ],
    'heatmap-opacity': heatmapOpacity(0),
    // The slider cross-fades hours every frame; a style transition would make it lag behind.
    'heatmap-opacity-transition': { duration: 0, delay: 0 },
  },
} satisfies LayerProps

/** One heatmap layer per forecast hour; the slider shows at most two (see hourOpacities). */
export function heatmapHourLayerId(hour: number): string {
  return `${LAYER.heatmap}-${hour}`
}

/** An hour layer's opacity: its share of the current slider frame, faded out once zoomed into a
 * few towns, where the heavy blur stops helping. Zoom-only, so changing it never re-tiles. */
export function heatmapOpacity(share: number): ExpressionSpecification {
  return ['interpolate', ['linear'], ['zoom'], 7.5, share, 9.5, 0]
}

export const labelBadgeLayer: LayerProps = {
  id: LAYER.labelBadge,
  type: 'circle',
  source: SOURCE.labels,
  paint: {
    'circle-radius': 11,
    'circle-color': ['case', selected, INK, SURFACE],
    'circle-stroke-color': ['case', selected, SURFACE, INK],
    'circle-stroke-width': 1.5,
  },
}

export const labelTextLayer: LayerProps = {
  id: LAYER.labelText,
  type: 'symbol',
  source: SOURCE.labels,
  layout: {
    'text-field': ['get', 'id'],
    'text-font': ['Noto Sans Bold'],
    'text-size': 12,
    'text-allow-overlap': true,
    'text-ignore-placement': true,
  },
  paint: { 'text-color': ['case', selected, SURFACE, INK] },
}

export const endpointLayer: LayerProps = {
  id: LAYER.endpoints,
  type: 'circle',
  source: SOURCE.endpoints,
  paint: {
    'circle-radius': 7,
    'circle-color': ['match', ['get', 'kind'], 'origin', SURFACE, INK],
    'circle-stroke-color': ['match', ['get', 'kind'], 'origin', INK, SURFACE],
    'circle-stroke-width': 3,
  },
}
