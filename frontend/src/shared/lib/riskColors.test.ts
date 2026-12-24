import { describe, expect, it } from 'vitest'
import { RISK_LEVELS, riskLevel, riskLevelByRank } from './riskColors'

describe('risk colours (Spec §10.2)', () => {
  it('maps every level to its spec colour, in rank order', () => {
    expect(RISK_LEVELS.map((l) => [l.name, l.rank, l.color])).toEqual([
      ['LOW', 0, '#22c55e'],
      ['MODERATE', 1, '#eab308'],
      ['HIGH', 2, '#f97316'],
      ['SEVERE', 3, '#dc2626'],
      ['NO_TRAVEL', 4, '#581c87'],
    ])
  })

  it('gives every level a label and an icon, so colour is never alone', () => {
    for (const level of RISK_LEVELS) {
      expect(level.label).toMatch(/\w/)
      expect(level.icon).toBeTruthy()
    }
    expect(new Set(RISK_LEVELS.map((l) => l.icon)).size).toBe(RISK_LEVELS.length)
  })

  it('looks levels up by name and by rank', () => {
    expect(riskLevel('SEVERE').label).toBe('Severe')
    expect(riskLevelByRank(4).name).toBe('NO_TRAVEL')
    expect(() => riskLevelByRank(5)).toThrow()
  })
})
