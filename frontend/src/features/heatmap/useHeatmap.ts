import { useQuery } from '@tanstack/react-query'
import { api, call } from '@/shared/api/client'
import { parseHeatmap } from './heatmapData'

const TEN_MINUTES_MS = 10 * 60 * 1000

/** The heatmap for a plan, requested as soon as plan_id arrives (Spec §9). It is read as text
 * so a large payload can be parsed in a worker instead of by fetch on the main thread. */
export function useHeatmap(planId: string | undefined) {
  return useQuery({
    queryKey: ['heatmap', planId],
    queryFn: async ({ signal }) => {
      const text = await call(() =>
        api.GET('/api/heatmap/{plan_id}', {
          params: { path: { plan_id: planId ?? '' } },
          parseAs: 'text',
          signal,
        }),
      )
      return parseHeatmap(text)
    },
    enabled: Boolean(planId),
    staleTime: Infinity,
    gcTime: TEN_MINUTES_MS,
  })
}
