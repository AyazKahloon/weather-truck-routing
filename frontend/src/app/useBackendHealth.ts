import { useCallback, useEffect, useState } from 'react'

export type HealthState =
  { kind: 'loading' } | { kind: 'ok'; status: string } | { kind: 'error'; message: string }

const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

/** Polls the backend health endpoint once, so the placeholder page proves both apps talk. */
export function useBackendHealth(): { state: HealthState; retry: () => void } {
  const [state, setState] = useState<HealthState>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetch(`${API_BASE_URL}/api/health/`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const body = (await response.json()) as { status: string }
        setState({ kind: 'ok', status: body.status })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({
          kind: 'error',
          message: error instanceof Error ? error.message : 'Unknown error',
        })
      })
    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setState({ kind: 'loading' })
    setAttempt((value) => value + 1)
  }, [])

  return { state, retry }
}
