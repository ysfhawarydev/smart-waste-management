import type { Leg, Trip } from './api/schema.generated'

export const tripKey = (trip: Trip) => `${trip.truck_id}/${trip.index}`

type Phase = 'departure' | 'travel' | 'pickup' | 'return' | 'unload'
type Step = {
  phase: Phase
  trip: Trip
  node: string
  payload: number
  collected: number
  completed: number
  amount: number
  leg?: Leg
  legIndex?: number
  start: number
  end: number
}

export type PlaybackFrame = Step & { fraction: number }
export type FrameSubscription = (listener: (frame: PlaybackFrame) => void) => () => void

// Durations tune the reading pace of the illustration. They do not estimate service or driving time.
export function buildTimeline(trips: readonly Trip[]) {
  const steps: Step[] = []
  let duration = 0
  let collected = 0
  const ordered = [...trips].sort((a, b) => a.index - b.index)
  ordered.forEach((trip, index) => {
    let payload = trip.starting_load_kg
    const add = (phase: Phase, node: string, span: number, amount = 0, leg?: Leg, legIndex?: number) => {
      const start = duration
      duration += span
      steps.push({ phase, node, trip, start, end: duration, amount, payload, collected,
        completed: index + Number(phase === 'unload'), leg, legIndex })
    }
    add('departure', trip.departure_depot, 650)
    trip.legs.forEach((leg, legIndex) => {
      add('travel', leg.destination, Math.max(350, Math.min(2000, 350 + 220 * leg.distance_km)), 0, leg, legIndex)
      const stop = trip.stops[legIndex]
      if (stop) {
        payload = stop.load_after_kg
        collected += stop.pickup_kg
        add('pickup', stop.area_id, 950, stop.pickup_kg)
      }
    })
    add('return', trip.return_depot, 550)
    payload = 0
    add('unload', trip.return_depot, 1050, trip.unloaded_kg)
  })
  return { steps, duration, tripCount: ordered.length }
}

export type Timeline = ReturnType<typeof buildTimeline>

export function sampleTimeline(timeline: Timeline, position: number): PlaybackFrame | undefined {
  const { steps, duration } = timeline
  if (!steps.length) return undefined
  const time = Math.min(duration, Math.max(0, position))
  let low = 0
  let high = steps.length - 1
  while (low < high) {
    const middle = (low + high) >>> 1
    if (time < steps[middle].end) high = middle
    else low = middle + 1
  }
  const step = steps[low]
  return { ...step, fraction: Math.min(1, (time - step.start) / (step.end - step.start)) }
}

export function playbackClock(timeline: Timeline) {
  let position = 0
  const listeners = new Set<(frame: PlaybackFrame) => void>()
  return {
    set(time: number) {
      position = Math.min(timeline.duration, Math.max(0, time))
      const frame = sampleTimeline(timeline, position)
      if (frame) listeners.forEach((listener) => listener(frame))
      return position
    },
    get: () => position,
    subscribe(listener: (frame: PlaybackFrame) => void) {
      listeners.add(listener)
      const frame = sampleTimeline(timeline, position)
      if (frame) listener(frame)
      return () => { listeners.delete(listener) }
    },
  }
}
