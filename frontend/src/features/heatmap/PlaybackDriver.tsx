import { useEffect } from 'react'
import { useUiStore } from '@/shared/store/ui'

/** Plays the timeline at ~2 forecast hours per second (Spec §10.2). One instance for the app,
 * however many sliders are on screen. With reduced motion it steps an hour at a time instead
 * of animating continuously. */
export const PLAY_HOURS_PER_SECOND = 2
const REDUCED_STEP_MS = 500

export function PlaybackDriver({ maxHour }: { maxHour: number }) {
  const isPlaying = useUiStore((s) => s.isPlaying)

  useEffect(() => {
    if (!isPlaying) return
    const { setSliderHour, setPlaying } = useUiStore.getState()
    if (useUiStore.getState().sliderHour >= maxHour) setSliderHour(0)

    const advance = (hours: number) => {
      const next = Math.min(maxHour, useUiStore.getState().sliderHour + hours)
      setSliderHour(next)
      if (next >= maxHour) setPlaying(false)
      return next < maxHour
    }

    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const timer = window.setInterval(() => {
        if (!advance(PLAY_HOURS_PER_SECOND * (REDUCED_STEP_MS / 1000))) window.clearInterval(timer)
      }, REDUCED_STEP_MS)
      return () => window.clearInterval(timer)
    }

    let frame = 0
    let last = performance.now()
    const tick = (now: number) => {
      const seconds = Math.min(0.1, (now - last) / 1000) // a stalled tab must not jump ahead
      last = now
      if (advance(seconds * PLAY_HOURS_PER_SECOND)) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [isPlaying, maxHour])

  return null
}
