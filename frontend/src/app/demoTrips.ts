import type { TripFormValues } from '@/features/trip-form/schema'
import type { Place } from '@/features/trip-form/schema'

/** One-click trips that show off each part of the app, for reviewers and demos. */
const PLACES = {
  dallas: { label: 'Dallas, TX, USA', lat: 32.7767, lon: -96.797, tz: 'America/Chicago' },
  denver: { label: 'Denver, CO, USA', lat: 39.7392, lon: -104.9903, tz: 'America/Denver' },
  saltLake: { label: 'Salt Lake City, UT, USA', lat: 40.7608, lon: -111.891, tz: 'America/Denver' },
  omaha: { label: 'Omaha, NE, USA', lat: 41.2565, lon: -95.9345, tz: 'America/Chicago' },
  losAngeles: {
    label: 'Los Angeles, CA, USA',
    lat: 34.0522,
    lon: -118.2437,
    tz: 'America/Los_Angeles',
  },
  newYork: { label: 'New York, NY, USA', lat: 40.7128, lon: -74.006, tz: 'America/New_York' },
} satisfies Record<string, Place>

export interface DemoTrip {
  id: string
  title: string
  detail: string
  values: Pick<TripFormValues, 'origin' | 'destination' | 'loadLb' | 'scenario'>
}

export const DEMO_TRIPS: readonly DemoTrip[] = [
  {
    id: 'plains-wind',
    title: 'Dallas → Denver',
    detail: 'High winds · 45,000 lb load rule',
    values: {
      origin: PLACES.dallas,
      destination: PLACES.denver,
      loadLb: 45_000,
      scenario: 'high-wind-plains',
    },
  },
  {
    id: 'i80-snow',
    title: 'Salt Lake City → Omaha',
    detail: 'Winter storm on I-80',
    values: {
      origin: PLACES.saltLake,
      destination: PLACES.omaha,
      loadLb: 30_000,
      scenario: 'winter-storm-i80',
    },
  },
  {
    id: 'cross-country',
    title: 'Los Angeles → New York',
    detail: 'Live forecast · six time zones',
    values: {
      origin: PLACES.losAngeles,
      destination: PLACES.newYork,
      loadLb: 42_000,
      scenario: 'live',
    },
  },
]
