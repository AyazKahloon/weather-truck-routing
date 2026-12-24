import type { Place, TripFormValues } from './schema'
import { INTERVALS, scenarioLive } from './schema'

/** Shareable URLs (Spec §10.5): trip inputs mirrored into the query string. A link with a
 * complete trip re-runs the plan on load. Example:
 * ?from=Dallas, TX&from_at=32.7767,-96.797&from_tz=America/Chicago&to=…&depart=2026-12-28T08:00
 *  &load=42000&every=25&scenario=calm
 * `depart` is optional: without it the trip leaves at the form's default (tomorrow 8:00 AM at the
 * origin), so a demo link written once keeps working instead of expiring into the past. */

const LOCAL_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/

export function encodeTrip(values: TripFormValues): string {
  const params = new URLSearchParams()
  writePlace(params, 'from', values.origin)
  writePlace(params, 'to', values.destination)
  params.set('depart', values.departureLocal)
  params.set('load', String(values.loadLb))
  params.set('every', String(values.intervalMi))
  if (values.scenario !== scenarioLive) params.set('scenario', values.scenario)
  return params.toString()
}

function writePlace(params: URLSearchParams, key: string, place: Place | null) {
  if (!place) return
  params.set(key, place.label)
  params.set(`${key}_at`, `${place.lat},${place.lon}`)
  params.set(`${key}_tz`, place.tz)
}

function readPlace(params: URLSearchParams, key: string): Place | null {
  const label = params.get(key)
  const at = params.get(`${key}_at`)?.split(',').map(Number)
  const tz = params.get(`${key}_tz`)
  if (!label || !tz || !at || at.length !== 2) return null
  const [lat, lon] = at
  if (lat === undefined || lon === undefined || !Number.isFinite(lat) || !Number.isFinite(lon)) {
    return null
  }
  return { label, lat, lon, tz }
}

/** Values found in the URL (anything malformed is ignored), and whether they form a trip. */
export function decodeTrip(search: string, defaults: TripFormValues) {
  const params = new URLSearchParams(search)
  const values: TripFormValues = { ...defaults }
  values.origin = readPlace(params, 'from')
  values.destination = readPlace(params, 'to')
  const depart = params.get('depart')
  if (depart && LOCAL_TIME.test(depart)) values.departureLocal = depart
  const load = Number(params.get('load'))
  if (params.has('load') && Number.isFinite(load)) values.loadLb = load
  const every = Number(params.get('every'))
  const interval = INTERVALS.find((i) => i === every)
  if (interval) values.intervalMi = interval
  const scenario = params.get('scenario')
  if (scenario) values.scenario = scenario
  const complete = Boolean(values.origin && values.destination)
  return { values, complete }
}
