import { useSyncExternalStore } from 'react'

/** Matches Tailwind's `lg` breakpoint, so a component can mount in ONE place (side dock on
 * desktop, bottom sheet on mobile) instead of rendering twice and hiding one with CSS. */
const QUERY = '(min-width: 1024px)'

function subscribe(onChange: () => void) {
  const media = window.matchMedia(QUERY)
  media.addEventListener('change', onChange)
  return () => media.removeEventListener('change', onChange)
}

export function useIsDesktop(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => true,
  )
}
