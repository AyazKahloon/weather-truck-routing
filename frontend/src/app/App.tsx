import { Button } from '@/shared/ui/button'
import { useBackendHealth } from './useBackendHealth'

export function App() {
  const { state, retry } = useBackendHealth()

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-8">
      <h1 className="text-2xl font-semibold">Weather-Aware Truck Routing</h1>
      <p role="status">
        {state.kind === 'loading' && 'Checking backend…'}
        {state.kind === 'ok' && `Backend status: ${state.status}`}
        {state.kind === 'error' && `Backend unreachable (${state.message})`}
      </p>
      <Button variant="outline" onClick={retry}>
        Check again
      </Button>
    </main>
  )
}
