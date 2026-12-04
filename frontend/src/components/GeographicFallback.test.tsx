import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { expect, it, vi } from 'vitest'
import { Network } from './Network'

vi.mock('maplibre-gl', () => ({
  Map: class UnsupportedMap {
    constructor() { throw new Error('WebGL unavailable') }
  },
}))

it('removes the geographic surface and keeps the selectable schematic after WebGL initialization fails', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  const rootHost = document.createElement('div')
  const root = createRoot(rootHost)
  const onArea = vi.fn()
  try {
    await act(async () => root.render(<Network nodes={['A1']} onArea={onArea} advanced geometry={{
      state: 'partial',
      points: [{ node_id: 'A1', longitude: 0, latitude: 0 }],
      points_provenance: null, roads_provenance: null, trips: [],
    }} />))
    await vi.waitFor(async () => {
      await act(async () => {})
      expect(rootHost.textContent).toContain('Map rendering unavailable')
    })
    expect(rootHost.querySelector('.maplibre-host')).toBeNull()
    expect(rootHost.textContent).toContain('NO GEOGRAPHIC SCALE')
    const node = rootHost.querySelector('[aria-label="Filter routes by area A1"]')!
    await act(async () => node.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true })))
    expect(onArea).toHaveBeenCalledWith('A1')
  } finally {
    await act(async () => root.unmount())
    vi.unstubAllGlobals()
  }
})
