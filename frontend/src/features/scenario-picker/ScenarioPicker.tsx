import { CloudSunIcon, FlaskConicalIcon } from 'lucide-react'
import { useScenarios } from '@/shared/api/queries'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/shared/ui/select'
import { scenarioLive } from '@/features/trip-form/schema'

interface ScenarioPickerProps {
  id: string
  value: string
  onChange: (scenario: string) => void
}

/** Live forecast, or one of the backend's synthetic storms (Spec §8.4). Routes stay real;
 * only the weather is simulated, and the map says so. */
export function ScenarioPicker({ id, value, onChange }: ScenarioPickerProps) {
  const scenarios = useScenarios()
  const selected = scenarios.data?.find((s) => s.id === value)

  return (
    <div>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger id={id} className="h-10 w-full bg-white">
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" className="max-w-[var(--radix-select-trigger-width)]">
          <SelectItem value={scenarioLive}>
            <CloudSunIcon className="text-sky-600" aria-hidden />
            Live forecast (Open-Meteo)
          </SelectItem>
          {scenarios.data?.map((scenario) => (
            <SelectItem key={scenario.id} value={scenario.id}>
              <FlaskConicalIcon className="text-violet-600" aria-hidden />
              {scenario.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {selected ? (
        <p className="mt-1.5 text-xs leading-relaxed text-slate-500">{selected.description}</p>
      ) : null}
    </div>
  )
}
