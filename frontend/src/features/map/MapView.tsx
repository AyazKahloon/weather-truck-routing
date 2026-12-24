import 'maplibre-gl/dist/maplibre-gl.css'
import {
  setWorkerUrl,
  type Map as MapLibreMap,
  type MapGeoJSONFeature,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Map, {
  AttributionControl,
  Layer,
  NavigationControl,
  Source,
  type MapRef,
} from 'react-map-gl/maplibre'
import { HeatmapLayer } from '@/features/heatmap/HeatmapLayer'
import type { PlanResponse } from '@/shared/api/client'
import { useUiStore, type HoveredCheckpoint } from '@/shared/store/ui'
import { CheckpointPopup } from './CheckpointPopup'
import {
  checkpointFeatures,
  checkpointKey,
  endpointFeatures,
  labelFeatures,
  planBounds,
  routeFeatures,
} from './geojson'
import {
  CHECKPOINT_FADE_MS,
  checkpointLayer,
  endpointLayer,
  LAYER,
  labelBadgeLayer,
  labelTextLayer,
  routeCasingLayer,
  routeLineLayer,
  SOURCE,
} from './layers'
import { mapPadding } from './padding'
import { TruckMarker } from './TruckMarker'

// MapLibre 6 looks for its worker next to its own module file, which Vite's dependency
// bundling (dev) and hashed chunks (build) both move; point it at the real file instead.
setWorkerUrl(workerUrl)

const MAP_STYLE =
  import.meta.env.VITE_MAP_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/positron'
const INITIAL_VIEW = { longitude: -97.5, latitude: 38.6, zoom: 3.7 }
const ATTRIBUTION = '© Stadia Maps, © OpenStreetMap contributors'
const FIT_DURATION_MS = 800
const INTERACTIVE = [LAYER.checkpoints, LAYER.routeLine, LAYER.labelBadge]

interface PopupTarget {
  planId: string
  routeId: string
  index: number
}

interface MapViewProps {
  plan: PlanResponse | undefined
}

/** The one map (Spec §10.4 rule 1): mounted once and never remounted. Sources change only when
 * a new plan arrives; hover, selection and the slider reach the map imperatively. */
export default function MapView({ plan }: MapViewProps) {
  const mapRef = useRef<MapRef>(null)
  const planId = plan?.plan_id
  const [popup, setPopup] = useState<PopupTarget | null>(null)
  // react-map-gl creates the map asynchronously, so a plan can arrive before the map exists.
  // Camera moves and feature-state need only the style, not the tiles, so readiness is the
  // first 'styledata' rather than 'load' (which waits for every initial tile: seconds on a
  // slow connection). 'load' stays as a fallback for a reused instance that already has a style.
  const [mapReady, setMapReady] = useState(false)
  const markReady = useCallback(() => setMapReady(true), [])
  const routeHoverRef = useRef<{ source: string; id: string } | null>(null)

  const data = useMemo(
    () =>
      plan && {
        routes: routeFeatures(plan),
        checkpoints: checkpointFeatures(plan),
        labels: labelFeatures(plan),
        endpoints: endpointFeatures(plan),
      },
    [plan],
  )

  // New plan: frame the routes. (A popup from an older plan hides itself: see popupCheckpoint.)
  useEffect(() => {
    routeHoverRef.current = null
    const bounds = mapReady && plan && planBounds(plan)
    if (bounds) {
      mapRef.current?.fitBounds(bounds, { padding: mapPadding(), duration: FIT_DURATION_MS })
    }
  }, [plan, mapReady])

  // Progressive rendering (§10.4 rule 6): the routes appear as grey lines at once; a couple of
  // frames later the selection is inked and the checkpoints fade in. Selection then follows
  // the store without re-rendering this component.
  useEffect(() => {
    if (!plan || !mapReady) return
    const map = mapRef.current?.getMap()
    if (!map) return
    let revealed = false
    let frame = 0

    const apply = (selectedId: string | null) => {
      if (!sourcesReady(map)) return false
      for (const route of plan.routes) {
        const state = { selected: route.id === selectedId }
        map.setFeatureState({ source: SOURCE.routes, id: route.id }, state)
        map.setFeatureState({ source: SOURCE.labels, id: route.id }, state)
      }
      map.setFilter(LAYER.checkpoints, ['==', ['get', 'routeId'], selectedId ?? ''])
      return true
    }
    const reveal = () => {
      if (revealed || !sourcesReady(map)) return
      revealed = true
      map.off('sourcedata', scheduleReveal)
      apply(useUiStore.getState().selectedRouteId)
      setCheckpointOpacity(map, 1, CHECKPOINT_FADE_MS)
    }
    function scheduleReveal() {
      if (revealed || frame) return
      frame = requestAnimationFrame(() => {
        frame = requestAnimationFrame(() => {
          frame = 0
          reveal()
        })
      })
    }

    if (map.getLayer(LAYER.checkpoints)) setCheckpointOpacity(map, 0, 0)
    // Sources are added by react-map-gl once the style is in; until then wait for them.
    if (sourcesReady(map)) scheduleReveal()
    else map.on('sourcedata', scheduleReveal)

    const unsubscribe = useUiStore.subscribe((state, previous) => {
      if (revealed && state.selectedRouteId !== previous.selectedRouteId) {
        apply(state.selectedRouteId)
      }
    })
    return () => {
      unsubscribe()
      map.off('sourcedata', scheduleReveal)
      if (frame) cancelAnimationFrame(frame)
    }
  }, [plan, mapReady])

  // Checkpoint hover lives in the store, so the risk strip and the map highlight each other.
  useEffect(() => {
    if (!plan || !mapReady) return
    const map = mapRef.current?.getMap()
    if (!map) return
    const setHover = (checkpoint: HoveredCheckpoint | null, hover: boolean) => {
      if (!checkpoint || !map.getSource(SOURCE.checkpoints)) return
      map.setFeatureState(
        { source: SOURCE.checkpoints, id: checkpointKey(checkpoint.routeId, checkpoint.index) },
        { hover },
      )
    }
    setHover(useUiStore.getState().hoveredCheckpoint, true)
    const unsubscribe = useUiStore.subscribe((state, previous) => {
      if (state.hoveredCheckpoint === previous.hoveredCheckpoint) return
      setHover(previous.hoveredCheckpoint, false)
      setHover(state.hoveredCheckpoint, true)
    })
    return unsubscribe
  }, [plan, mapReady])

  const onHoverFeature = useCallback((feature: MapGeoJSONFeature | undefined) => {
    const map = mapRef.current?.getMap()
    if (!map) return
    map.getCanvas().style.cursor = feature ? 'pointer' : ''

    // Checkpoints: through the store (one source of truth for map + strip).
    const { hoveredCheckpoint, hoverCheckpoint } = useUiStore.getState()
    const checkpoint =
      feature?.source === SOURCE.checkpoints
        ? { routeId: String(feature.properties.routeId), index: Number(feature.properties.index) }
        : null
    if (
      checkpoint?.routeId !== hoveredCheckpoint?.routeId ||
      checkpoint?.index !== hoveredCheckpoint?.index
    ) {
      hoverCheckpoint(checkpoint)
    }

    // Routes and their badges: straight onto the map.
    const route =
      feature && feature.source !== SOURCE.checkpoints && feature.id !== undefined
        ? { source: feature.source, id: String(feature.id) }
        : null
    const previous = routeHoverRef.current
    if (previous && (previous.id !== route?.id || previous.source !== route.source)) {
      map.setFeatureState(previous, { hover: false })
    }
    if (route) map.setFeatureState(route, { hover: true })
    routeHoverRef.current = route
  }, [])

  const onMouseMove = useCallback(
    (event: MapLayerMouseEvent) => onHoverFeature(event.features?.[0]),
    [onHoverFeature],
  )
  const onMouseLeave = useCallback(() => onHoverFeature(undefined), [onHoverFeature])

  const onClick = useCallback(
    (event: MapLayerMouseEvent) => {
      const feature = event.features?.[0]
      if (!feature) return
      if (feature.source === SOURCE.checkpoints) {
        setPopup({
          planId: planId ?? '',
          routeId: String(feature.properties.routeId),
          index: Number(feature.properties.index),
        })
      } else {
        useUiStore.getState().selectRoute(String(feature.properties.id))
      }
    },
    [planId],
  )

  const popupCheckpoint =
    popup && popup.planId === planId
      ? plan?.routes.find((r) => r.id === popup.routeId)?.checkpoints[popup.index]
      : undefined

  return (
    <Map
      ref={mapRef}
      initialViewState={INITIAL_VIEW}
      mapStyle={MAP_STYLE}
      attributionControl={false}
      interactiveLayerIds={data ? INTERACTIVE : []}
      onMouseMove={onMouseMove}
      onMouseLeave={onMouseLeave}
      onClick={onClick}
      onLoad={mapReady ? undefined : markReady}
      onStyleData={mapReady ? undefined : markReady}
      dragRotate={false}
      pitchWithRotate={false}
      style={{ position: 'absolute', inset: 0 }}
    >
      <AttributionControl position="bottom-right" compact customAttribution={ATTRIBUTION} />
      <NavigationControl position="bottom-left" showCompass={false} />
      {data && plan ? (
        <>
          <Source id={SOURCE.routes} type="geojson" data={data.routes} promoteId="id">
            <Layer {...routeCasingLayer} />
            <Layer {...routeLineLayer} />
          </Source>
          <Source id={SOURCE.checkpoints} type="geojson" data={data.checkpoints} promoteId="key">
            <Layer {...checkpointLayer} />
          </Source>
          <Source id={SOURCE.endpoints} type="geojson" data={data.endpoints}>
            <Layer {...endpointLayer} />
          </Source>
          <Source id={SOURCE.labels} type="geojson" data={data.labels} promoteId="id">
            <Layer {...labelBadgeLayer} />
            <Layer {...labelTextLayer} />
          </Source>
          {mapReady ? <HeatmapLayer planId={planId} /> : null}
          {mapReady ? <TruckMarker plan={plan} /> : null}
        </>
      ) : null}
      {popup && popupCheckpoint ? (
        <CheckpointPopup
          key={checkpointKey(popup.routeId, popup.index)}
          routeId={popup.routeId}
          checkpoint={popupCheckpoint}
          onClose={() => setPopup(null)}
        />
      ) : null}
    </Map>
  )
}

function sourcesReady(map: MapLibreMap): boolean {
  return Boolean(
    map.getSource(SOURCE.routes) && map.getSource(SOURCE.labels) && map.getLayer(LAYER.checkpoints),
  )
}

function setCheckpointOpacity(map: MapLibreMap, opacity: number, durationMs: number) {
  const transition = { duration: durationMs, delay: 0 }
  map.setPaintProperty(LAYER.checkpoints, 'circle-opacity-transition', transition)
  map.setPaintProperty(LAYER.checkpoints, 'circle-stroke-opacity-transition', transition)
  map.setPaintProperty(LAYER.checkpoints, 'circle-opacity', opacity)
  map.setPaintProperty(LAYER.checkpoints, 'circle-stroke-opacity', opacity)
}
