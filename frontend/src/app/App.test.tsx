import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'

vi.mock('@/features/map/padding', () => ({ webglSupported: () => false, mapPadding: () => ({}) }))

describe('App', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders the trip form and the demo trips', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify([]), { status: 200 })),
    )

    render(<App />)

    expect(screen.getByRole('form', { name: 'Plan a trip' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /find the safest route/i })).toBeInTheDocument()
    expect(await screen.findByText('Dallas → Denver')).toBeInTheDocument()
  })

  it('explains when the map cannot be drawn', () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('[]', { status: 200 })))

    render(<App />)

    expect(screen.getByText('The map needs WebGL')).toBeInTheDocument()
  })
})
