import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

export type Schemas = components['schemas']
export type PlanRequest = Schemas['PlanRequest']
export type PlanResponse = Schemas['PlanResponse']
export type RoutePlan = Schemas['Route']
export type CheckpointPlan = Schemas['Checkpoint']
export type RiskLevelName = Schemas['LevelEnum']
export type DecidingCriterion = Schemas['DecidingCriterionEnum']
export type IntervalMi = Schemas['IntervalMiEnum']
export type PlaceSuggestion = Schemas['PlaceSuggestion']
export type Scenario = Schemas['Scenario']
export type HeatmapResponse = Schemas['HeatmapResponse']
export type DepartureAdvice = Schemas['DepartureAdvice']

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export const api = createClient<paths>({ baseUrl: API_BASE_URL })

/** Every backend error has the shape {"error": {code, message}} (Spec §9). Network failures
 * and unexpected bodies are folded into the same shape so the UI has one thing to render. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number

  constructor(code: string, message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

export const NETWORK_ERROR = 'NETWORK_ERROR'

function isErrorBody(body: unknown): body is Schemas['Error'] {
  if (typeof body !== 'object' || body === null || !('error' in body)) return false
  const error = (body as { error: unknown }).error
  return typeof error === 'object' && error !== null && 'code' in error && 'message' in error
}

/** Turns an openapi-fetch result into data or a thrown ApiError. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined && result.response.ok) return result.data
  if (isErrorBody(result.error)) {
    throw new ApiError(result.error.error.code, result.error.error.message, result.response.status)
  }
  throw new ApiError(
    'INTERNAL_ERROR',
    `The server answered ${result.response.status}.`,
    result.response.status,
  )
}

/** fetch() rejects only on network failure or abort; aborts are passed through untouched. */
export async function call<T>(
  request: () => Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result: Awaited<ReturnType<typeof request>>
  try {
    result = await request()
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(NETWORK_ERROR, 'Could not reach the server. Check your connection.', 0)
  }
  return unwrap(result)
}
