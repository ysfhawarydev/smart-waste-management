import { describe, expect, it, vi } from 'vitest'
import { buildTimeline, playbackClock, sampleTimeline } from './playback'
import { trips } from './test/playbackFixture'

describe('Validated schedule playback', () => {
  it('retains directed leg order at zero distance and performs pickups before returning and unloading', () => {
    const timeline = buildTimeline([...trips].reverse())
    expect(timeline.steps.map((step) => step.phase)).toEqual([
      'departure', 'travel', 'pickup', 'travel', 'pickup', 'travel', 'return', 'unload',
      'departure', 'travel', 'pickup', 'travel', 'return', 'unload',
    ])
    expect(timeline.steps.filter((step) => step.phase === 'travel').map((step) => step.leg))
      .toEqual(trips.flatMap((trip) => trip.legs))
    expect(timeline.steps.every((step) => step.end > step.start)).toBe(true)
  })

  it('replays recorded loads, repeated visits, unloads and capacity resets without mutating trips', () => {
    const original = structuredClone(trips)
    const timeline = buildTimeline(trips)
    const pickups = timeline.steps.filter((step) => step.phase === 'pickup')
    expect(pickups.map((step) => [step.node, step.amount, step.payload, step.collected]))
      .toEqual([['A1', 8, 8, 8], ['A2', 2, 10, 10], ['A1', 4, 4, 14]])
    const unloads = timeline.steps.filter((step) => step.phase === 'unload')
    expect(unloads.map((step) => [step.payload, step.amount, step.completed])).toEqual([[0, 10, 1], [0, 4, 2]])
    expect(sampleTimeline(timeline, unloads[0].end)).toMatchObject({ phase: 'departure', payload: 0, collected: 10, completed: 1 })
    expect(sampleTimeline(timeline, timeline.duration)).toMatchObject({ collected: 14, completed: 2, payload: 0 })
    expect(trips).toEqual(original)
  })

  it('returns exactly the same state after a backward seek and releases subscribers', () => {
    const timeline = buildTimeline(trips)
    const clock = playbackClock(timeline)
    const event = vi.fn()
    const release = clock.subscribe(event)
    const leg = timeline.steps[1]
    const middle = (leg.start + leg.end) / 2
    clock.set(middle)
    const first = event.mock.lastCall![0]
    expect(first).toMatchObject({ phase: 'travel', fraction: .5, payload: 0 })
    clock.set(Infinity)
    expect(clock.get()).toBe(timeline.duration)
    clock.set(middle)
    expect(event.mock.lastCall![0]).toEqual(first)
    expect(clock.set(-10)).toBe(0)
    release()
    clock.set(50)
    expect(event).toHaveBeenCalledTimes(5)
  })

  it('supports an idle vehicle and a scope limited to one selected trip', () => {
    expect(sampleTimeline(buildTimeline([]), 0)).toBeUndefined()
    const scope = buildTimeline([trips[1]])
    expect(sampleTimeline(scope, scope.duration)).toMatchObject({ collected: 4, completed: 1, trip: { index: 2 } })
  })
})
