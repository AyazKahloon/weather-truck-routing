import { LoaderCircleIcon, MapPinIcon } from 'lucide-react'
import { useId, useState, type KeyboardEvent, type ReactNode } from 'react'
import { usePlaceSuggest } from '@/shared/api/queries'
import { useDebouncedValue } from '@/shared/hooks/useDebouncedValue'
import { cn } from '@/shared/lib/utils'
import type { Place } from './schema'

const DEBOUNCE_MS = 250

interface PlaceAutocompleteProps {
  label: string
  icon: ReactNode
  placeholder: string
  value: Place | null
  onChange: (place: Place | null) => void
  error?: string
}

/** An ARIA combobox: type to search, arrows to move, Enter to pick, Escape to close. Editing
 * the text after picking clears the place, so the form only ever submits coordinates the
 * user actually chose. */
export function PlaceAutocomplete({
  label,
  icon,
  placeholder,
  value,
  onChange,
  error,
}: PlaceAutocompleteProps) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const query = useDebouncedValue(open ? text : '', DEBOUNCE_MS)
  const suggestions = usePlaceSuggest(query)
  const results = suggestions.data ?? []

  // Keep the text in step when the place is set from outside (URL, swap button): adjusted
  // during render, not in an effect, so there is no extra render pass.
  const [shownValue, setShownValue] = useState(value)
  if (value !== shownValue) {
    setShownValue(value)
    setText(value?.label ?? '')
  }

  const choose = (place: Place) => {
    onChange(place)
    setText(place.label)
    setOpen(false)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' && results.length > 0) {
      event.preventDefault()
      setOpen(true)
      setActive((i) => (i + 1) % results.length)
    } else if (event.key === 'ArrowUp' && results.length > 0) {
      event.preventDefault()
      setActive((i) => (i - 1 + results.length) % results.length)
    } else if (event.key === 'Enter' && open && results[active]) {
      event.preventDefault()
      choose(results[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const listId = `${id}-list`
  const showList = open && query.trim().length >= 2
  const errorId = `${id}-error`

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1.5 block text-xs font-medium text-slate-600">
        {label}
      </label>
      <div
        className={cn(
          'flex h-10 items-center gap-2 rounded-lg border bg-white px-3 shadow-xs transition-[border-color,box-shadow] duration-150',
          'focus-within:border-slate-400 focus-within:ring-3 focus-within:ring-slate-900/8',
          error ? 'border-red-400' : 'border-slate-200',
        )}
      >
        <span className="text-slate-400" aria-hidden>
          {icon}
        </span>
        <input
          id={id}
          role="combobox"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && results[active] ? `${listId}-${active}` : undefined}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
          autoComplete="off"
          spellCheck={false}
          className="h-full min-w-0 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400"
          placeholder={placeholder}
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            setOpen(true)
            setActive(0)
            if (value) onChange(null)
          }}
          onFocus={() => text && !value && setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          onKeyDown={onKeyDown}
        />
        {suggestions.isFetching ? (
          <LoaderCircleIcon className="size-4 animate-spin text-slate-400" aria-hidden />
        ) : null}
      </div>
      {showList ? (
        <ul
          id={listId}
          role="listbox"
          aria-label={`${label} suggestions`}
          className="absolute inset-x-0 top-full z-30 mt-1.5 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-lg shadow-slate-900/10 animate-in fade-in-0 zoom-in-95 duration-150"
        >
          {results.length === 0 ? (
            <li className="px-3 py-2.5 text-sm text-slate-500">
              {suggestions.isFetching ? 'Searching…' : 'No places found in the US.'}
            </li>
          ) : (
            results.map((place, index) => (
              <li
                key={`${place.label}-${place.lat}-${place.lon}`}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                className={cn(
                  'flex cursor-pointer items-center gap-2.5 px-3 py-2 text-sm',
                  index === active ? 'bg-slate-100 text-slate-900' : 'text-slate-700',
                )}
                onMouseEnter={() => setActive(index)}
                onMouseDown={(event) => {
                  event.preventDefault()
                  choose(place)
                }}
              >
                <MapPinIcon className="size-4 shrink-0 text-slate-400" aria-hidden />
                <span className="min-w-0 flex-1 truncate">{place.label}</span>
                <span className="shrink-0 text-[11px] text-slate-400">
                  {place.tz.split('/').pop()?.replace('_', ' ')}
                </span>
              </li>
            ))
          )}
        </ul>
      ) : null}
      {error ? (
        <p id={errorId} className="mt-1 text-xs text-red-600">
          {error}
        </p>
      ) : null}
    </div>
  )
}
