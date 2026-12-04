import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { RunSnapshot } from '../workspace'
import { trips } from '../test/playbackFixture'
import { buildTimeline } from '../playback'
import { Playback } from './Playback'

const active = {
  run: { result: {
    demand: { mode: 'fixture', values: [{ area_id: 'A1', waste_kg: 12 }, { area_id: 'A2', waste_kg: 8 }] },
    plan: { trips },
    validation: { valid: true, feasible: false, uncollected_kg: 6 },
  } },
  fleet: [{ truck_id: 'T1', capacity_kg: 10, active: true }, { truck_id: 'T2', capacity_kg: 10, active: true }],
} as RunSnapshot

let host: HTMLDivElement
let root: ReturnType<typeof createRoot>
let frames: Map<number, FrameRequestCallback>
let nextFrame: number
beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  frames = new Map()
  nextFrame = 0
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    frames.set(++nextFrame, callback)
    return nextFrame
  })
  vi.stubGlobal('cancelAnimationFrame', (id: number) => frames.delete(id))
  host = document.createElement('div')
  root = createRoot(host)
})
afterEach(async () => {
  await act(async () => root.unmount())
  vi.unstubAllGlobals()
})

const button = (name: string) => [...host.querySelectorAll('button')].find((item) => item.textContent?.trim() === name)!
const slider = () => host.querySelector<HTMLInputElement>('input[type=range]')!
const choose = (index: number, value: string) => act(async () => {
  const select = host.querySelectorAll('select')[index]
  select.value = value
  select.dispatchEvent(new Event('change', { bubbles: true }))
})
const advance = (time: number) => act(async () => {
  const callbacks = [...frames.values()]
  frames.clear()
  callbacks.forEach((callback) => callback(time))
})

it('plays, pauses precisely, changes speed, scrubs both ways and restarts', async () => {
  await act(async () => root.render(<Playback active={active} />))
  expect(host.textContent).toContain('6 kg remain uncollected')
  await choose(2, '2')
  await act(async () => button('Play').click())
  await advance(0)
  await advance(500)
  expect(slider().value).toBe('1000')
  expect(host.textContent).toContain('Collect 8 kg at A1')
  await act(async () => button('Pause').click())
  expect(frames.size).toBe(0)
  const setRange = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
  const seek = (position: number) => act(async () => {
    setRange.call(slider(), String(position))
    slider().dispatchEvent(new Event('input', { bubbles: true }))
  })
  await seek(buildTimeline(trips).duration)
  expect(host.textContent).toContain('Unload 4 kg at TRANSFER')
  expect(host.textContent).toContain('14 kg')
  await seek(1000)
  expect(host.textContent).toContain('Collect 8 kg at A1')
  await act(async () => button('Restart').click())
  expect(slider().value).toBe('0')
  expect(host.textContent).toContain('Depart TRANSFER')
})

it('selects a trip and an idle vehicle and cancels the previous animation', async () => {
  await act(async () => root.render(<Playback active={active} />))
  await choose(1, 'T1/2')
  expect(host.textContent).toContain('T1 · Trip 2')
  await act(async () => button('Play').click())
  expect(frames.size).toBeGreaterThan(0)
  await choose(0, 'T2')
  expect(host.textContent).toContain('This vehicle is idle')
  expect(frames.size).toBe(0)
  expect(host.querySelector('input[type=range]')).toBeNull()
})
