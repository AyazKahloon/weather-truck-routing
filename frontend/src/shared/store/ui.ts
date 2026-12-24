import { create } from 'zustand'

/** UI state (Spec §10.5). Components subscribe through the selector hooks below so each one
 * re-renders only when its own slice changes. The map reads this store imperatively via
 * `useUiStore.subscribe`, never through React renders. */
export interface HoveredCheckpoint {
  routeId: string
  index: number
}

interface UiState {
  selectedRouteId: string | null
  hoveredCheckpoint: HoveredCheckpoint | null
  sliderHour: number
  isPlaying: boolean
  selectRoute: (routeId: string | null) => void
  hoverCheckpoint: (checkpoint: HoveredCheckpoint | null) => void
  setSliderHour: (hour: number) => void
  setPlaying: (playing: boolean) => void
  resetForPlan: (recommendedRouteId: string) => void
}

export const useUiStore = create<UiState>()((set) => ({
  selectedRouteId: null,
  hoveredCheckpoint: null,
  sliderHour: 0,
  isPlaying: false,
  selectRoute: (selectedRouteId) => set({ selectedRouteId }),
  hoverCheckpoint: (hoveredCheckpoint) => set({ hoveredCheckpoint }),
  setSliderHour: (sliderHour) => set({ sliderHour }),
  setPlaying: (isPlaying) => set({ isPlaying }),
  resetForPlan: (recommendedRouteId) =>
    set({
      selectedRouteId: recommendedRouteId,
      hoveredCheckpoint: null,
      sliderHour: 0,
      isPlaying: false,
    }),
}))

export const useSelectedRouteId = () => useUiStore((s) => s.selectedRouteId)
export const useIsRouteSelected = (routeId: string) =>
  useUiStore((s) => s.selectedRouteId === routeId)
export const useSelectRoute = () => useUiStore((s) => s.selectRoute)
export const useResetForPlan = () => useUiStore((s) => s.resetForPlan)
