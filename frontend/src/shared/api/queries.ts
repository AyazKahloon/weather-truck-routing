import { useMutation, useQuery } from '@tanstack/react-query'
import { api, call, type PlanRequest, type PlanResponse } from './client'

const MIN_QUERY_CHARS = 2
const ONE_HOUR_MS = 60 * 60 * 1000

/** Suggestions for a (debounced) query. TanStack Query passes an AbortSignal and aborts the
 * request when the key changes, so a stale request never overwrites a newer answer. */
export function usePlaceSuggest(query: string) {
  const q = query.trim()
  return useQuery({
    queryKey: ['places', q.toLowerCase()],
    queryFn: ({ signal }) =>
      call(() => api.GET('/api/places/suggest', { params: { query: { q } }, signal })),
    enabled: q.length >= MIN_QUERY_CHARS,
    staleTime: ONE_HOUR_MS,
    select: (data) => data.results,
  })
}

export function useScenarios() {
  return useQuery({
    queryKey: ['scenarios'],
    queryFn: ({ signal }) => call(() => api.GET('/api/scenarios', { signal })),
    staleTime: Infinity,
  })
}

export function usePlanTrip() {
  return useMutation<PlanResponse, Error, PlanRequest>({
    mutationKey: ['plan'],
    mutationFn: (body) => call(() => api.POST('/api/plan', { body })),
  })
}
