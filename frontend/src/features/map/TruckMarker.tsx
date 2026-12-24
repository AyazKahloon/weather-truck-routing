import { Marker } from 'maplibre-gl'
import { useEffect, useMemo } from 'react'
import { useMap } from 'react-map-gl/maplibre'
import { buildTimeline, mileAtHour, pointAtMile } from '@/features/timeline/routeTimeline'
import type { PlanResponse } from '@/shared/api/client'
import { useUiStore } from '@/shared/store/ui'

/** Where the truck would be on the selected route at the slider hour (Spec §10.2). A DOM
 * marker moved with setLngLat inside requestAnimationFrame: no React render per frame. */
export function TruckMarker({ plan }: { plan: PlanResponse }) {
  const { current: mapRef } = useMap()
  const timelines = useMemo(
    () => new Map(plan.routes.map((r) => [r.id, buildTimeline(r, plan.departure_utc)])),
    [plan],
  )

  useEffect(() => {
    const map = mapRef?.getMap()
    if (!map) return
    const element = document.createElement('div')
    element.className = 'truck-marker'
    element.setAttribute('aria-hidden', 'true')
    element.innerHTML =
      '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg>'
    const marker = new Marker({ element })
    let frame = 0

    const place = () => {
      frame = 0
      const { selectedRouteId, sliderHour } = useUiStore.getState()
      const timeline = selectedRouteId ? timelines.get(selectedRouteId) : undefined
      if (!timeline) {
        marker.remove()
        return
      }
      marker.setLngLat(pointAtMile(timeline, mileAtHour(timeline, sliderHour)))
      element.dataset.arrived = String(sliderHour >= timeline.arrivalHour)
      if (!marker.getElement().isConnected) marker.addTo(map)
    }
    place()
    const unsubscribe = useUiStore.subscribe((state, previous) => {
      if (
        state.sliderHour !== previous.sliderHour ||
        state.selectedRouteId !== previous.selectedRouteId
      ) {
        if (!frame) frame = requestAnimationFrame(place)
      }
    })
    return () => {
      unsubscribe()
      if (frame) cancelAnimationFrame(frame)
      marker.remove()
    }
  }, [mapRef, timelines])

  return null
}
