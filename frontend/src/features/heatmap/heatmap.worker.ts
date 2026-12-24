import type { HeatmapResponse } from '@/shared/api/client'
import { buildHeatmap } from './heatmapData'

/** Parses a large heatmap payload and builds its FeatureCollection off the main thread
 * (Spec §10.4 rule 7), so the map keeps animating while it arrives. */
const scope = self as unknown as {
  onmessage: ((event: MessageEvent<string>) => void) | null
  postMessage: (message: unknown) => void
}

scope.onmessage = (event) => {
  scope.postMessage(buildHeatmap(JSON.parse(event.data) as HeatmapResponse))
}
