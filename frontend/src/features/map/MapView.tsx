import 'maplibre-gl/dist/maplibre-gl.css'
import { setWorkerUrl, type MapGeoJSONFeature, type MapLayerMouseEvent } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Map, {
  AttributionControl,
  Layer,
  NavigationControl,
  Source,
  type MapRef,
} from 'react-map-gl/maplibre'
import type { PlanResponse } from '@/shared/api/client'
import { useUiStore } from '@/shared/store/ui'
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
 * a new plan arrives; hover and selection go through feature-state on the map instance. */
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
  const hoverRef = useRef<{ source: string; id: string } | null>(null)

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
    hoverRef.current = null
    const bounds = mapReady && plan && planBounds(plan)
    if (bounds) {
      mapRef.current?.fitBounds(bounds, { padding: mapPadding(), duration: FIT_DURATION_MS })
    }
  }, [plan, mapReady])

  // Selection lives in the store; mirror it onto the map without re-rendering this component.
  useEffect(() => {
    if (!plan || !mapReady) return
    const apply = (selectedId: string | null) => {
      const map = mapRef.current?.getMap()
      const ready = map?.getSource(SOURCE.routes) && map.getSource(SOURCE.labels)
      if (!map || !ready || !map.getLayer(LAYER.checkpoints)) return false
      for (const route of plan.routes) {
        const state = { selected: route.id === selectedId }
        map.setFeatureState({ source: SOURCE.routes, id: route.id }, state)
        map.setFeatureState({ source: SOURCE.labels, id: route.id }, state)
      }
      map.setFilter(LAYER.checkpoints, ['==', ['get', 'routeId'], selectedId ?? ''])
      return true
    }
    const map = mapRef.current?.getMap()
    // Sources are added by react-map-gl once the style is in; until then retry as data lands.
    const retry = () => {
      if (apply(useUiStore.getState().selectedRouteId)) map?.off('sourcedata', retry)
    }
    if (!apply(useUiStore.getState().selectedRouteId)) map?.on('sourcedata', retry)
    const unsubscribe = useUiStore.subscribe((state, previous) => {
      if (state.selectedRouteId !== previous.selectedRouteId) apply(state.selectedRouteId)
    })
    return () => {
      unsubscribe()
      map?.off('sourcedata', retry)
    }
  }, [plan, mapReady])

  const setHover = useCallback((feature: MapGeoJSONFeature | undefined) => {
    const map = mapRef.current?.getMap()
    if (!map) return
    const next =
      feature?.id !== undefined ? { source: feature.source, id: String(feature.id) } : null
    const previous = hoverRef.current
    if (previous && (previous.id !== next?.id || previous.source !== next.source)) {
      map.setFeatureState({ source: previous.source, id: previous.id }, { hover: false })
    }
    if (next) map.setFeatureState(next, { hover: true })
    hoverRef.current = next
    map.getCanvas().style.cursor = next ? 'pointer' : ''
    const { hoverCheckpoint } = useUiStore.getState()
    if (next?.source === SOURCE.checkpoints && feature) {
      hoverCheckpoint({
        routeId: String(feature.properties.routeId),
        index: Number(feature.properties.index),
      })
    } else {
      hoverCheckpoint(null)
    }
  }, [])

  const onMouseMove = useCallback(
    (event: MapLayerMouseEvent) => setHover(event.features?.[0]),
    [setHover],
  )
  const onMouseLeave = useCallback(() => setHover(undefined), [setHover])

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
      {data ? (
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
