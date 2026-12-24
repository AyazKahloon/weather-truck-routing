import {
  BanIcon,
  CircleAlertIcon,
  CircleCheckIcon,
  OctagonAlertIcon,
  TriangleAlertIcon,
  type LucideIcon,
} from 'lucide-react'
import type { RiskLevelName } from '@/shared/api/client'

/**
 * Risk colours (Spec §10.3), used everywhere: map, cards, tables, legend.
 *
 * The palette is fixed by the spec, and it fails a categorical colour-blindness check
 * (green/yellow are only ΔE 4 apart under protanopia; green, yellow and orange are below 3:1 on
 * white). So colour is never the only channel: every level also carries an icon, a text label,
 * its 0-4 rank, and on the map a size that grows with the level. Text is never drawn in these
 * colours; a swatch or icon beside the text carries identity.
 */
export interface RiskLevelInfo {
  name: RiskLevelName
  rank: 0 | 1 | 2 | 3 | 4
  label: string
  color: string
  icon: LucideIcon
}

export const RISK_LEVELS: readonly RiskLevelInfo[] = [
  { name: 'LOW', rank: 0, label: 'Low', color: '#22c55e', icon: CircleCheckIcon },
  { name: 'MODERATE', rank: 1, label: 'Moderate', color: '#eab308', icon: CircleAlertIcon },
  { name: 'HIGH', rank: 2, label: 'High', color: '#f97316', icon: TriangleAlertIcon },
  { name: 'SEVERE', rank: 3, label: 'Severe', color: '#dc2626', icon: OctagonAlertIcon },
  { name: 'NO_TRAVEL', rank: 4, label: 'No Travel', color: '#581c87', icon: BanIcon },
] as const

const BY_NAME = new Map(RISK_LEVELS.map((level) => [level.name, level]))

export function riskLevel(name: RiskLevelName): RiskLevelInfo {
  const level = BY_NAME.get(name)
  if (!level) throw new Error(`Unknown risk level ${name}`)
  return level
}

export function riskLevelByRank(rank: number): RiskLevelInfo {
  const level = RISK_LEVELS[rank]
  if (!level) throw new Error(`Unknown risk rank ${rank}`)
  return level
}

export const DRIVER_LABELS: Record<string, string> = {
  wind: 'Wind',
  'wind+load': 'Wind (load rule)',
  rain: 'Rain',
  snow: 'Snow',
}
