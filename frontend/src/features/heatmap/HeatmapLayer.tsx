import { useEffect, useMemo } from 'react'
import { Layer, Source, useMap, type LayerProps } from 'react-map-gl/maplibre'
import {
  LAYER,
  SOURCE,
  heatmapHourLayerId,
  heatmapLayer,
  heatmapOpacity,
} from '@/features/map/layers'
import { useUiStore } from '@/shared/store/ui'
import { hourOpacities, radiusExpression } from './heatmapData'
import { useHeatmap } from './useHeatmap'

/** The weather-risk surface around the routes. Data is set once per plan, as one heatmap layer
 * per forecast hour. The slider only cross-fades the two hours around it with `heatmap-opacity`,
 * imperatively and at most once per animation frame: no setData, no re-tiling, and React never
 * re-renders this component while the slider moves (§10.4 rules 2-3). */
export function HeatmapLayer({ planId }: { planId: string | undefined }) {
  const { current: mapRef } = useMap()
  const { data } = useHeatmap(planId)

  // Built once per plan. The starting opacities come from the slider at that moment; after
  // that only the subscription below changes them, so React's props never fight it.
  const layers = useMemo<LayerProps[]>(() => {
    if (!data) return []
    const radius = radiusExpression(data.spacingDeg, data.midLat)
    const lit = hourOpacities(useUiStore.getState().sliderHour, data.hours)
    return Array.from({ length: data.hours }, (_, hour) => ({
      ...heatmapLayer,
      id: heatmapHourLayerId(hour),
      paint: {
        ...heatmapLayer.paint,
        'heatmap-radius': radius,
        'heatmap-weight': ['get', `h${hour}`],
        'heatmap-opacity': heatmapOpacity(lit.get(hour) ?? 0),
      },
    }))
  }, [data])

  useEffect(() => {
    const map = mapRef?.getMap()
    if (!map || !data) return
    let shown = hourOpacities(useUiStore.getState().sliderHour, data.hours)
    let frame = 0
    let pendingHour: number | null = null
    const flush = () => {
      frame = 0
      if (pendingHour === null) return
      const next = hourOpacities(pendingHour, data.hours)
      pendingHour = null
      for (const hour of new Set([...shown.keys(), ...next.keys()])) {
        const share = next.get(hour) ?? 0
        const id = heatmapHourLayerId(hour)
        if (share !== shown.get(hour) && map.getLayer(id)) {
          map.setPaintProperty(id, 'heatmap-opacity', heatmapOpacity(share))
        }
      }
      shown = next
    }
    const unsubscribe = useUiStore.subscribe((state, previous) => {
      if (state.sliderHour === previous.sliderHour) return
      pendingHour = state.sliderHour
      if (!frame) frame = requestAnimationFrame(flush)
    })
    return () => {
      unsubscribe()
      if (frame) cancelAnimationFrame(frame)
    }
  }, [mapRef, data])

  if (!data) return null
  return (
    <Source id={SOURCE.heatmap} type="geojson" data={data.collection} promoteId="id">
      {layers.map((layer) => (
        <Layer key={layer.id} {...layer} beforeId={LAYER.routeCasing} />
      ))}
    </Source>
  )
}
