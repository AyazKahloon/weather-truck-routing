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
} as const

export const LAYER = {
  routeCasing: 'route-casing',
  routeLine: 'route-line',
  checkpoints: 'checkpoints',
  labelBadge: 'route-label-badge',
  labelText: 'route-label-text',
  endpoints: 'endpoints',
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
    'circle-opacity': 1,
    'circle-opacity-transition': { duration: 300 },
  },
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
