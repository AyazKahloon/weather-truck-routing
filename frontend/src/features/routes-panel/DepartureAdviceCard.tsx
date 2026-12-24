import { AlarmClockIcon } from 'lucide-react'
import type { DepartureAdvice } from '@/shared/api/client'
import { Button } from '@/shared/ui/button'

interface DepartureAdviceCardProps {
  advice: DepartureAdvice
  onUse: (advice: DepartureAdvice) => void
}

/** A later departure (2–12 h) that the backend found strictly safer or faster from the same
 * forecast (Spec Phase 10). "Use this time" re-plans the trip with it. */
export function DepartureAdviceCard({ advice, onUse }: DepartureAdviceCardProps) {
  return (
    <section
      aria-labelledby="departure-advice-heading"
      className="flex items-start gap-3 rounded-xl bg-sky-50 p-3.5 ring-1 ring-sky-200 animate-in fade-in-0 duration-300"
    >
      <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-white text-sky-700 ring-1 ring-sky-200">
        <AlarmClockIcon className="size-4" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <h3 id="departure-advice-heading" className="text-xs font-semibold text-sky-950">
          Wait {advice.offset_hours} hours?
        </h3>
        <p className="mt-0.5 text-[13px] leading-snug text-sky-900">{advice.reason}</p>
        <Button
          size="sm"
          variant="outline"
          className="mt-2 border-sky-300 bg-white text-sky-950 hover:bg-sky-100"
          onClick={() => onUse(advice)}
        >
          Use this time
        </Button>
      </div>
    </section>
  )
}
