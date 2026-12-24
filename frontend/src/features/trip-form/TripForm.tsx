import { zodResolver } from '@hookform/resolvers/zod'
import {
  ArrowDownUpIcon,
  CircleDotIcon,
  FlagIcon,
  LoaderCircleIcon,
  RouteIcon,
  WeightIcon,
} from 'lucide-react'
import { useEffect, useMemo, useRef } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { ScenarioPicker } from '@/features/scenario-picker/ScenarioPicker'
import { timeZoneAbbreviation } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ToggleGroup, ToggleGroupItem } from '@/shared/ui/toggle-group'
import { PlaceAutocomplete } from './PlaceAutocomplete'
import { INTERVALS, makeTripSchema, MAX_LOAD_LB, type TripFormValues } from './schema'

interface TripFormProps {
  initialValues: TripFormValues
  autoSubmit: boolean
  isPending: boolean
  onSubmit: (values: TripFormValues) => void
}

const fieldLabel = 'mb-1.5 block text-xs font-medium text-slate-600'

export function TripForm({ initialValues, autoSubmit, isPending, onSubmit }: TripFormProps) {
  const schema = useMemo(() => makeTripSchema(), [])
  const {
    control,
    handleSubmit,
    register,
    setValue,
    getValues,
    formState: { errors },
  } = useForm<TripFormValues>({
    resolver: zodResolver(schema),
    defaultValues: initialValues,
    mode: 'onSubmit',
    reValidateMode: 'onChange',
  })
  const origin = useWatch({ control, name: 'origin' })
  const submit = handleSubmit(onSubmit)

  // A shared link with a complete trip plans it straight away (Spec §10.5).
  const autoSubmitted = useRef(false)
  useEffect(() => {
    if (autoSubmit && !autoSubmitted.current) {
      autoSubmitted.current = true
      void submit()
    }
  }, [autoSubmit, submit])

  const swap = () => {
    const { origin: from, destination: to } = getValues()
    setValue('origin', to, { shouldValidate: Boolean(errors.origin) })
    setValue('destination', from, { shouldValidate: Boolean(errors.destination) })
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4" aria-label="Plan a trip">
      <div className="relative flex flex-col gap-3">
        <Controller
          control={control}
          name="origin"
          render={({ field, fieldState }) => (
            <PlaceAutocomplete
              label="From"
              icon={<CircleDotIcon className="size-4" />}
              placeholder="City, address or place"
              value={field.value}
              onChange={field.onChange}
              error={fieldState.error?.message}
            />
          )}
        />
        <Controller
          control={control}
          name="destination"
          render={({ field, fieldState }) => (
            <PlaceAutocomplete
              label="To"
              icon={<FlagIcon className="size-4" />}
              placeholder="City, address or place"
              value={field.value}
              onChange={field.onChange}
              error={fieldState.error?.message}
            />
          )}
        />
        <button
          type="button"
          onClick={swap}
          aria-label="Swap origin and destination"
          className="absolute top-[34px] right-2 z-10 grid size-7 translate-y-[26px] place-items-center rounded-full border border-slate-200 bg-white text-slate-500 shadow-sm transition-transform duration-200 hover:rotate-180 hover:text-slate-900 motion-reduce:transition-none"
        >
          <ArrowDownUpIcon className="size-3.5" aria-hidden />
        </button>
      </div>

      <div>
        <label htmlFor="departure" className={fieldLabel}>
          Departure
          <span className="ml-1.5 rounded bg-slate-100 px-1.5 py-0.5 font-normal text-slate-500">
            {origin
              ? `local time at origin · ${origin.tz.replace('_', ' ')} (${timeZoneAbbreviation(origin.tz)})`
              : 'local time at origin'}
          </span>
        </label>
        <input
          id="departure"
          type="datetime-local"
          aria-invalid={Boolean(errors.departureLocal)}
          aria-describedby={errors.departureLocal ? 'departure-error' : undefined}
          className={cn(
            'h-10 w-full rounded-lg border bg-white px-3 text-sm text-slate-900 shadow-xs tabular-nums outline-none transition-[border-color,box-shadow] duration-150 focus:border-slate-400 focus:ring-3 focus:ring-slate-900/8',
            errors.departureLocal ? 'border-red-400' : 'border-slate-200',
          )}
          {...register('departureLocal')}
        />
        {errors.departureLocal ? (
          <p id="departure-error" className="mt-1 text-xs text-red-600">
            {errors.departureLocal.message}
          </p>
        ) : null}
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-3">
        <div>
          <label htmlFor="load" className={fieldLabel}>
            Load weight
          </label>
          <div
            className={cn(
              'flex h-10 items-center gap-2 rounded-lg border bg-white px-3 shadow-xs focus-within:border-slate-400 focus-within:ring-3 focus-within:ring-slate-900/8',
              errors.loadLb ? 'border-red-400' : 'border-slate-200',
            )}
          >
            <WeightIcon className="size-4 text-slate-400" aria-hidden />
            <input
              id="load"
              type="number"
              inputMode="numeric"
              min={1}
              max={MAX_LOAD_LB}
              step={500}
              aria-invalid={Boolean(errors.loadLb)}
              aria-describedby="load-hint"
              className="h-full min-w-0 flex-1 bg-transparent text-sm text-slate-900 tabular-nums outline-none"
              {...register('loadLb', { valueAsNumber: true })}
            />
            <span className="text-xs text-slate-400">lb</span>
          </div>
        </div>
        <div>
          <span className={fieldLabel} id="interval-label">
            Checkpoints
          </span>
          <Controller
            control={control}
            name="intervalMi"
            render={({ field }) => (
              <ToggleGroup
                type="single"
                variant="outline"
                spacing={0}
                aria-labelledby="interval-label"
                className="h-10 bg-white"
                value={String(field.value)}
                onValueChange={(value) => {
                  const interval = INTERVALS.find((i) => String(i) === value)
                  if (interval) field.onChange(interval)
                }}
              >
                {INTERVALS.map((interval) => (
                  <ToggleGroupItem
                    key={interval}
                    value={String(interval)}
                    aria-label={`Every ${interval} miles`}
                    className="h-10 px-2.5 text-xs tabular-nums data-[state=on]:bg-slate-900 data-[state=on]:text-white"
                  >
                    {interval} mi
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            )}
          />
        </div>
      </div>
      <p id="load-hint" className="-mt-2 text-xs text-slate-500">
        {errors.loadLb ? (
          <span className="text-red-600">{errors.loadLb.message}</span>
        ) : (
          'Heavier loads raise wind risk above 30,000 and 40,000 lb.'
        )}
      </p>

      <div>
        <label htmlFor="scenario" className={fieldLabel}>
          Weather
        </label>
        <Controller
          control={control}
          name="scenario"
          render={({ field }) => (
            <ScenarioPicker id="scenario" value={field.value} onChange={field.onChange} />
          )}
        />
      </div>

      <Button
        type="submit"
        size="lg"
        disabled={isPending}
        className="h-11 w-full rounded-xl bg-slate-900 text-sm font-semibold text-white shadow-lg shadow-slate-900/20 hover:bg-slate-800"
      >
        {isPending ? (
          <>
            <LoaderCircleIcon className="animate-spin" aria-hidden />
            Checking routes and weather…
          </>
        ) : (
          <>
            <RouteIcon aria-hidden />
            Find the safest route
          </>
        )}
      </Button>
    </form>
  )
}
