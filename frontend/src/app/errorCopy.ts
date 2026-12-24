import { ApiError, NETWORK_ERROR } from '@/shared/api/client'

/** A title and next step for every error code the API can return (Spec §9), shown with the
 * server's own message, which is written for the driver. */
export interface ErrorCopy {
  title: string
  hint: string
}

const COPY: Record<string, ErrorCopy> = {
  VALIDATION_ERROR: { title: 'Check the trip details', hint: 'One of the fields needs fixing.' },
  INVALID_REQUEST: { title: "This trip can't be planned", hint: 'Adjust the places or time.' },
  UNKNOWN_SCENARIO: { title: 'Unknown weather scenario', hint: 'Pick another scenario.' },
  NO_ROUTE: {
    title: 'No truck route found',
    hint: 'Try nearby places: both ends must be reachable by road in the lower 48 states.',
  },
  BEYOND_FORECAST: {
    title: 'Beyond the weather forecast',
    hint: 'Forecasts reach about 16 days ahead. Choose an earlier departure.',
  },
  QUOTA_EXCEEDED: {
    title: "Today's routing limit is reached",
    hint: 'The free routing plan has a daily cap. Try again tomorrow, or use a demo trip.',
  },
  UPSTREAM_UNAVAILABLE: {
    title: 'A data provider is busy',
    hint: 'Weather or routing is temporarily unavailable. Try again in a minute.',
  },
  THROTTLED: {
    title: 'Too many requests',
    hint: 'You can plan 20 trips an hour. Please wait a little.',
  },
  [NETWORK_ERROR]: {
    title: "Can't reach the server",
    hint: 'Check your connection; the backend may be starting up.',
  },
  INTERNAL_ERROR: { title: 'Something went wrong', hint: 'Please try again.' },
}

export function errorCopy(error: unknown): ErrorCopy & { message: string; code: string } {
  const code = error instanceof ApiError ? error.code : 'INTERNAL_ERROR'
  const copy = COPY[code] ?? (COPY.INTERNAL_ERROR as ErrorCopy)
  const message = error instanceof Error ? error.message : 'Unexpected error.'
  return { ...copy, message, code }
}
