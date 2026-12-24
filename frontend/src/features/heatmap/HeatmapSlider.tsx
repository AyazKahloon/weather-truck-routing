import { PauseIcon, PlayIcon } from 'lucide-react'
import { formatEta } from '@/shared/lib/format'
import { useUiStore } from '@/shared/store/ui'
import { Slider } from '@/shared/ui/slider'

const MS_PER_HOUR = 3_600_000

interface HeatmapSliderProps {
  departureUtc: string
  originTz: string
  maxHour: number
}

/** Hours after departure, 0–48 in tenths (Spec §10.2). This component re-renders as the thumb
 * moves; the map does not, it reads the hour from the store imperatively. Playback advances
 * the hour every frame, but the slider and label only show tenths, so the selector rounds to
 * tenths: about 20 renders a second while playing instead of 60. The heatmap and the truck
 * still follow the exact hour. */
export function HeatmapSlider({ departureUtc, originTz, maxHour }: HeatmapSliderProps) {
  const hour = useUiStore((s) => Math.round(Math.min(s.sliderHour, maxHour) * 10) / 10)
  const isPlaying = useUiStore((s) => s.isPlaying)
  const { setSliderHour, setPlaying } = useUiStore.getState()
  const at = new Date(Date.parse(departureUtc) + hour * MS_PER_HOUR).toISOString()
  const label = `+${hour.toFixed(1)}h · ${formatEta(at, originTz)}`

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <button
        type="button"
        onClick={() => setPlaying(!isPlaying)}
        aria-label={isPlaying ? 'Pause the forecast timeline' : 'Play the forecast timeline'}
        className="grid size-8 shrink-0 place-items-center rounded-full bg-slate-900 text-white shadow-md shadow-slate-900/25 transition-transform duration-150 hover:scale-105 focus-visible:ring-3 focus-visible:ring-slate-900/20 focus-visible:outline-none active:scale-95 motion-reduce:transition-none"
      >
        {isPlaying ? (
          <PauseIcon className="size-3.5" fill="currentColor" aria-hidden />
        ) : (
          <PlayIcon className="ml-0.5 size-3.5" fill="currentColor" aria-hidden />
        )}
      </button>
      <div className="min-w-0 flex-1">
        <Slider
          min={0}
          max={maxHour}
          step={0.1}
          value={[hour]}
          onValueChange={([value]) => {
            if (isPlaying) setPlaying(false)
            setSliderHour(value ?? 0)
          }}
          aria-label="Hours after departure"
          aria-valuetext={label}
          className="py-2 [&_[data-slot=slider-range]]:bg-slate-900 [&_[data-slot=slider-thumb]]:size-4 [&_[data-slot=slider-thumb]]:border-2 [&_[data-slot=slider-thumb]]:border-slate-900 [&_[data-slot=slider-track]]:h-1.5 [&_[data-slot=slider-track]]:bg-slate-200"
        />
        <div className="flex justify-between text-[10px] text-slate-400 tabular-nums" aria-hidden>
          <span>Departure</span>
          <span>+{Math.round(maxHour / 2)}h</span>
          <span>+{maxHour}h</span>
        </div>
      </div>
      <output
        className="order-first basis-full text-xs font-medium text-slate-900 tabular-nums lg:order-none lg:w-[11.5rem] lg:shrink-0 lg:basis-auto lg:text-right"
        aria-live="off"
      >
        {label}
      </output>
    </div>
  )
}
