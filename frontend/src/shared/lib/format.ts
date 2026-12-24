/** Display formatting. ETAs are shown in each checkpoint's own timezone (D10). */

const SECONDS_PER_MINUTE = 60
const MINUTES_PER_HOUR = 60

/** "13h 13m", "45m", "2h 0m": the same style the backend uses in its reason text. */
export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / SECONDS_PER_MINUTE)
  const hours = Math.floor(totalMinutes / MINUTES_PER_HOUR)
  const minutes = totalMinutes % MINUTES_PER_HOUR
  return hours > 0 ? `${hours}h ${minutes}m` : `${minutes}m`
}

const MILES_ONE_DECIMAL = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})
const MILES_WHOLE = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

/** Under 100 mi one decimal ("12.5 mi"); above that whole miles with separators ("2,846 mi"). */
export function formatMiles(miles: number): string {
  const format = Math.abs(miles) < 100 ? MILES_ONE_DECIMAL : MILES_WHOLE
  return `${format.format(miles)} mi`
}

const POUNDS = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

export function formatPounds(pounds: number): string {
  return `${POUNDS.format(pounds)} lb`
}

export function formatAvgRisk(value: number): string {
  return value.toFixed(2)
}

const etaFormats = new Map<string, Intl.DateTimeFormat>()

function etaFormat(timeZone: string): Intl.DateTimeFormat {
  let format = etaFormats.get(timeZone)
  if (!format) {
    format = new Intl.DateTimeFormat('en-US', {
      timeZone,
      weekday: 'short',
      hour: 'numeric',
      minute: '2-digit',
      timeZoneName: 'short',
    })
    etaFormats.set(timeZone, format)
  }
  return format
}

/** "Tue 4:18 AM CST": the wall-clock time where the truck will be (D10). */
export function formatEta(utcIso: string, timeZone: string): string {
  return etaFormat(timeZone).format(new Date(utcIso)).replace(',', '')
}

/** "CST" / "MDT" for a timezone at a given moment (abbreviations change with DST). */
export function timeZoneAbbreviation(timeZone: string, at: Date = new Date()): string {
  const part = new Intl.DateTimeFormat('en-US', { timeZone, timeZoneName: 'short' })
    .formatToParts(at)
    .find((p) => p.type === 'timeZoneName')
  return part?.value ?? timeZone
}

/** The wall-clock time in a timezone as "YYYY-MM-DDTHH:mm", the format of datetime-local
 * inputs, so local departures can be compared as plain strings. */
export function wallClock(timeZone: string, at: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(at)
  const get = (type: Intl.DateTimeFormatPartTypes) => parts.find((p) => p.type === type)?.value
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`
}

export function formatWind(mph: number | null): string {
  return mph === null ? 'no data' : `${Math.round(mph)} mph`
}

export function formatRate(inchesPerHour: number): string {
  return `${inchesPerHour.toFixed(2)} in/hr`
}
