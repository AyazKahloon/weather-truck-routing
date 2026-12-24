import { CloudRainIcon, SnowflakeIcon, TriangleAlertIcon, WindIcon } from 'lucide-react'
import { Popup } from 'react-map-gl/maplibre'
import type { CheckpointPlan } from '@/shared/api/client'
import { formatEta, formatMiles, formatRate, formatWind } from '@/shared/lib/format'
import { DRIVER_LABELS, riskLevel } from '@/shared/lib/riskColors'

interface CheckpointPopupProps {
  routeId: string
  checkpoint: CheckpointPlan
  onClose: () => void
}

/** What a driver needs at one checkpoint: when they will be there (in local time there, D10),
 * the forecast, the level and the exact rule that produced it. */
export function CheckpointPopup({ routeId, checkpoint, onClose }: CheckpointPopupProps) {
  const level = riskLevel(checkpoint.risk.level)
  const Icon = level.icon
  const { weather } = checkpoint

  return (
    <Popup
      longitude={checkpoint.lon}
      latitude={checkpoint.lat}
      anchor="bottom"
      offset={14}
      maxWidth="280px"
      closeButton
      closeOnClick={false}
      onClose={onClose}
      className="checkpoint-popup"
    >
      <div className="w-60 text-slate-900">
        <p className="text-[11px] font-medium text-slate-500 tabular-nums">
          Route {routeId} · mile {formatMiles(checkpoint.mile).replace(' mi', '')}
        </p>
        <p className="mt-0.5 text-sm font-semibold tabular-nums">
          {formatEta(checkpoint.eta_utc, checkpoint.tz)}
        </p>
        <div className="mt-2 flex items-center gap-2 rounded-lg bg-slate-50 px-2.5 py-2 ring-1 ring-slate-200">
          <span
            className="grid size-6 place-items-center rounded-md text-white"
            style={{ backgroundColor: level.color }}
            aria-hidden
          >
            <Icon className="size-3.5" />
          </span>
          <div className="min-w-0">
            <p className="text-xs font-semibold">{level.label} risk</p>
            <p className="text-[11px] leading-snug text-slate-500">
              {checkpoint.risk.rule
                ? `${checkpoint.risk.drivers.map((d) => DRIVER_LABELS[d] ?? d).join(', ')}: ${checkpoint.risk.rule}`
                : 'All readings below the risk thresholds.'}
            </p>
          </div>
        </div>
        <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs tabular-nums">
          <Reading icon={<WindIcon />} label="Wind" value={formatWind(weather.wind_mph)} />
          <Reading icon={<WindIcon />} label="Gusts" value={formatWind(weather.gust_mph)} />
          <Reading icon={<CloudRainIcon />} label="Rain" value={formatRate(weather.rain_in_hr)} />
          <Reading icon={<SnowflakeIcon />} label="Snow" value={formatRate(weather.snow_in_hr)} />
        </dl>
        {checkpoint.data_missing ? (
          <p className="mt-2 flex items-start gap-1.5 text-[11px] text-amber-800">
            <TriangleAlertIcon className="mt-px size-3 shrink-0" aria-hidden />
            Wind data is missing here; the level uses rain and snow only.
          </p>
        ) : null}
        <p className="mt-2 text-[10px] text-slate-400">Gusts are shown for information only.</p>
      </div>
    </Popup>
  )
}

function Reading({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="text-slate-400 [&>svg]:size-3.5" aria-hidden>
        {icon}
      </span>
      <dt className="text-slate-500">{label}</dt>
      <dd className="ml-auto font-medium">{value}</dd>
    </div>
  )
}
