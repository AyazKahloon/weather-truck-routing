/** Keeps fitted routes clear of the floating panels: side panels on desktop, the bottom sheet
 * on small screens. Read at fit time, so it follows the current window size. */
const DESKTOP_MIN_WIDTH = 1024

export function mapPadding() {
  if (window.innerWidth >= DESKTOP_MIN_WIDTH) {
    return { top: 64, bottom: 220, left: 450, right: 480 } // clear of the timeline dock
  }
  return { top: 72, bottom: Math.round(window.innerHeight * 0.58), left: 24, right: 24 }
}

export function webglSupported(): boolean {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}
