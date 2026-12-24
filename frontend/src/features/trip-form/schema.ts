import { z } from 'zod'
import type { IntervalMi, PlanRequest } from '@/shared/api/client'
import { wallClock } from '@/shared/lib/format'

export const INTERVALS: readonly IntervalMi[] = [10, 25, 50]
export const MIN_LOAD_LB = 1
export const MAX_LOAD_LB = 80_000
/** The backend accepts departures up to an hour in the past (Spec §9). */
const PAST_TOLERANCE_MS = 60 * 60 * 1000
/** Open-Meteo forecasts reach ~16 days; the trip itself must fit too, so stop a day short. */
const FORECAST_REACH_MS = 15 * 24 * 60 * 60 * 1000
/** Closer than ~1 mile (0.015° of latitude) counts as the same place. */
const SAME_PLACE_DEG = 0.015

const placeSchema = z.object({
  label: z.string(),
  lat: z.number(),
  lon: z.number(),
  tz: z.string(),
})
export type Place = z.infer<typeof placeSchema>

export const scenarioLive = 'live'

export function makeTripSchema(now: () => Date = () => new Date()) {
  return z
    .object({
      origin: placeSchema.nullable(),
      destination: placeSchema.nullable(),
      departureLocal: z.string(),
      loadLb: z
        .number({ error: 'Enter the load weight in pounds.' })
        .min(MIN_LOAD_LB, 'Load must be at least 1 lb.')
        .max(MAX_LOAD_LB, "Load can't exceed 80,000 lb (the US federal gross limit)."),
      intervalMi: z.union([z.literal(10), z.literal(25), z.literal(50)]),
      scenario: z.string(),
    })
    .superRefine((values, ctx) => {
      if (!values.origin) {
        ctx.addIssue({
          code: 'custom',
          path: ['origin'],
          message: 'Choose a starting point from the suggestions.',
        })
      }
      if (!values.destination) {
        ctx.addIssue({
          code: 'custom',
          path: ['destination'],
          message: 'Choose a destination from the suggestions.',
        })
      }
      if (values.origin && values.destination && samePlace(values.origin, values.destination)) {
        ctx.addIssue({
          code: 'custom',
          path: ['destination'],
          message: 'Origin and destination must be different places.',
        })
      }
      const departureIssue = checkDeparture(values.departureLocal, values.origin, now())
      if (departureIssue) {
        ctx.addIssue({ code: 'custom', path: ['departureLocal'], message: departureIssue })
      }
    })
}

export type TripFormValues = z.infer<ReturnType<typeof makeTripSchema>>

function samePlace(a: Place, b: Place): boolean {
  return Math.abs(a.lat - b.lat) < SAME_PLACE_DEG && Math.abs(a.lon - b.lon) < SAME_PLACE_DEG
}

/** Departure is wall-clock time at the origin (D9), so it is compared with the origin's
 * current wall-clock time, as "YYYY-MM-DDTHH:mm" strings that sort chronologically. */
function checkDeparture(departure: string, origin: Place | null, now: Date): string | null {
  if (!departure) return 'Pick a departure date and time.'
  if (!origin) return null
  const earliest = wallClock(origin.tz, new Date(now.getTime() - PAST_TOLERANCE_MS))
  const latest = wallClock(origin.tz, new Date(now.getTime() + FORECAST_REACH_MS))
  if (departure < earliest) return 'This departure time is in the past at the origin.'
  if (departure > latest) return 'Weather forecasts only reach about 15 days ahead.'
  return null
}

export function toPlanRequest(values: TripFormValues): PlanRequest {
  if (!values.origin || !values.destination) throw new Error('validated form without places')
  return {
    origin: { lat: values.origin.lat, lon: values.origin.lon, label: values.origin.label },
    destination: {
      lat: values.destination.lat,
      lon: values.destination.lon,
      label: values.destination.label,
    },
    departure_local: values.departureLocal,
    load_lb: values.loadLb,
    interval_mi: values.intervalMi,
    scenario: values.scenario === scenarioLive ? null : values.scenario,
  }
}

/** Tomorrow at 08:00: a sensible default in any timezone, since it is wall-clock time. */
export function defaultDeparture(now: Date = new Date()): string {
  const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${tomorrow.getFullYear()}-${pad(tomorrow.getMonth() + 1)}-${pad(tomorrow.getDate())}T08:00`
}

export function defaultValues(now: Date = new Date()): TripFormValues {
  return {
    origin: null,
    destination: null,
    departureLocal: defaultDeparture(now),
    loadLb: 42_000,
    intervalMi: 25,
    scenario: scenarioLive,
  }
}
