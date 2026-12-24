import { describe, expect, it, vi } from 'vitest'
import type { HeatmapResponse } from '@/shared/api/client'
import {
  buildHeatmap,
  gridSpacing,
  heatmapMaxHour,
  hourOpacities,
  parseHeatmap,
  radiusExpression,
} from './heatmapData'

const RESPONSE: HeatmapResponse = {
  start_utc: '2026-12-28T14:00:00Z',
  hours: 3,
  points: [
    [-97.0, 32.5],
    [-96.75, 32.5],
    [-97.0, 32.75],
  ],
  levels: [
    [0, 2, 4],
    [1, 1, 3],
    [4, 0, 0],
  ],
}

describe('hourOpacities (Spec §10.4 rule 2, cross-faded)', () => {
  it('shares the frame between the two hours around the slider', () => {
    const lit = hourOpacities(14.25, 49)
    expect([...lit.keys()]).toEqual([14, 15])
    expect(lit.get(14)).toBeCloseTo(Math.sqrt(0.75))
    expect(lit.get(15)).toBeCloseTo(Math.sqrt(0.25))
  })

  it('shows a single layer on a whole hour', () => {
    expect([...hourOpacities(14, 49)]).toEqual([[14, 1]])
  })

  it('keeps the combined shade steady halfway between hours', () => {
    const lit = hourOpacities(3.5, 49)
    const alpha = 0.5 // a typical colour-ramp alpha
    const combined = 1 - (1 - alpha * (lit.get(3) ?? 0)) * (1 - alpha * (lit.get(4) ?? 0))
    expect(combined).toBeGreaterThan(alpha * 0.95)
    expect(combined).toBeLessThan(alpha * 1.25)
  })

  it('clamps to the hours that exist when the forecast is short', () => {
    expect([...hourOpacities(30, 3)]).toEqual([[2, 1]])
    expect([...hourOpacities(-1, 3)]).toEqual([[0, 1]])
  })
})

describe('buildHeatmap', () => {
  it('builds one feature per point with h0…hN scaled to 0–1', () => {
    const data = buildHeatmap(RESPONSE)
    expect(data.collection.features).toHaveLength(3)
    expect(data.collection.features[0]).toEqual({
      type: 'Feature',
      properties: { id: 0, h0: 0, h1: 0.5, h2: 1 },
      geometry: { type: 'Point', coordinates: [-97.0, 32.5] },
    })
    expect(data.hours).toBe(3)
    expect(data.startUtc).toBe('2026-12-28T14:00:00Z')
  })

  it('finds the grid step and the mean latitude', () => {
    const data = buildHeatmap(RESPONSE)
    expect(data.spacingDeg).toBeCloseTo(0.25)
    expect(data.midLat).toBeCloseTo((32.5 + 32.5 + 32.75) / 3)
    expect(gridSpacing([[0, 1]])).toBe(0.25) // a single row falls back to the default
  })
})

describe('radiusExpression', () => {
  it('doubles per zoom level and covers a little more than one grid step', () => {
    const [, , , z2, r2, z10, r10] = radiusExpression(0.5, 0) as [
      string,
      unknown,
      unknown,
      number,
      number,
      number,
      number,
    ]
    expect([z2, z10]).toEqual([2, 10])
    expect(r10 / r2).toBeCloseTo(256)
    expect(r2).toBeGreaterThan(((0.5 * 512) / 360) * 4)
  })
})

describe('parseHeatmap', () => {
  it('parses small payloads on the main thread', async () => {
    const data = await parseHeatmap(JSON.stringify(RESPONSE))
    expect(data.collection.features).toHaveLength(3)
  })

  it('hands large payloads to a Web Worker (§10.4 rule 7)', async () => {
    const posted: string[] = []
    class FakeWorker {
      onmessage: ((event: MessageEvent) => void) | null = null
      onerror: ((event: ErrorEvent) => void) | null = null
      postMessage(text: string) {
        posted.push(text)
        queueMicrotask(() =>
          this.onmessage?.({ data: buildHeatmap(JSON.parse(text)) } as MessageEvent),
        )
      }
      terminate() {}
    }
    vi.stubGlobal('Worker', FakeWorker)
    const data = await parseHeatmap(JSON.stringify(RESPONSE), 10)
    expect(posted).toHaveLength(1)
    expect(data.hours).toBe(3)
    vi.unstubAllGlobals()
  })
})

describe('heatmapMaxHour', () => {
  it('is 48 by default and shorter when the forecast is', () => {
    expect(heatmapMaxHour(undefined)).toBe(48)
    expect(heatmapMaxHour(49)).toBe(48)
    expect(heatmapMaxHour(20)).toBe(19)
  })
})
