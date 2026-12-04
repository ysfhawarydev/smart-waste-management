import { useEffect, useMemo, useState } from 'react'
import { Pause, Play, RotateCcw } from 'lucide-react'
import type { RunGeometry } from '../api/schema.generated'
import { number, runMode } from '../format'
import { buildTimeline, playbackClock, sampleTimeline, tripKey } from '../playback'
import type { RunSnapshot } from '../workspace'
import { Network } from './Network'
import { Button, Empty, Notice, Pill, Select } from './ui'

const speeds = [0.5, 1, 2, 4]

type Props = { active: RunSnapshot; geometry?: RunGeometry; initialTruck?: string; initialTrip?: string }

export function Playback({ active, geometry, initialTruck, initialTrip }: Props) {
  const { plan, validation } = active.run.result
  const [truckId, setTruck] = useState(initialTruck || plan.trips[0]?.truck_id || active.fleet[0]?.truck_id || '')
  const [selection, setSelection] = useState(initialTrip ?? '')
  const truck = active.fleet.find((item) => item.truck_id === truckId)
  const trips = useMemo(() => plan.trips.filter((trip) => trip.truck_id === truckId), [plan.trips, truckId])
  const selected = trips.find((trip) => tripKey(trip) === selection)
  const scope = useMemo(() => selected ? [selected] : trips, [selected, trips])

  if (!validation.valid) return <Notice tone="warn">Playback requires a run that passed independent schedule validation.</Notice>

  return <div className="stack">
    <div className="form-grid">
      <Select label="Playback vehicle" value={truckId} onChange={(event) => { setTruck(event.target.value); setSelection('') }}>
        {active.fleet.map((item) => <option key={item.truck_id}>{item.truck_id}</option>)}
      </Select>
      <Select label="Playback trip" value={selected ? tripKey(selected) : ''} onChange={(event) => setSelection(event.target.value)}>
        <option value="">All scheduled trips for this vehicle</option>
        {trips.map((trip) => <option key={tripKey(trip)} value={tripKey(trip)}>Trip {trip.index}</option>)}
      </Select>
    </div>
    {!validation.feasible && <Notice tone="warn">Incomplete plan · {number(validation.uncollected_kg, 2)} kg remain uncollected in this run.</Notice>}
    {scope.length && truck ? <PlaybackTrack key={`${truckId}/${selection}`} active={active} geometry={geometry}
      trips={scope} capacity={truck.capacity_kg} /> : <Empty title="No scheduled trips">{truck?.active ? 'This vehicle is idle in the selected plan.' : 'This vehicle is unavailable in the selected plan.'}</Empty>}
  </div>
}

function PlaybackTrack({ active, geometry, trips, capacity }: {
  active: RunSnapshot; geometry?: RunGeometry; trips: RunSnapshot['run']['result']['plan']['trips']; capacity: number
}) {
  const timeline = useMemo(() => buildTimeline(trips), [trips])
  const clock = useMemo(() => playbackClock(timeline), [timeline])
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [position, setPosition] = useState(0)
  const frame = sampleTimeline(timeline, position)!
  const result = active.run.result
  const nodes = useMemo(() => result.demand.values.map((row) => row.area_id), [result.demand.values])
  const fullGeometry = !!geometry?.points.length && trips.every((trip) => {
    const route = geometry.trips.find((item) => item.truck_id === trip.truck_id && item.trip_index === trip.index)
    return route?.legs.length === trip.legs.length && route.legs.every((leg) => !!leg.coordinates)
  })
  const event = {
    departure: `Depart ${frame.node}`,
    travel: `${frame.leg?.origin} → ${frame.node}`,
    pickup: `Collect ${number(frame.amount, 2)} kg at ${frame.node}`,
    return: `Arrive at ${frame.node}`,
    unload: `Unload ${number(frame.amount, 2)} kg at ${frame.node}`,
  }[frame.phase]

  useEffect(() => {
    if (!playing) return
    let id: number
    let previous: number | undefined
    let published = -Infinity
    let lastStep = -1
    const tick = (now: number) => {
      const next = clock.set(clock.get() + (now - (previous ?? now)) * speed)
      previous = now
      const step = sampleTimeline(timeline, next)?.start
      if (step !== lastStep || now - published >= 100 || next >= timeline.duration) {
        setPosition(next)
        lastStep = step ?? -1
        published = now
      }
      if (next < timeline.duration) id = requestAnimationFrame(tick)
      else setPlaying(false)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [clock, playing, speed, timeline])

  function seek(value: number) {
    setPlaying(false)
    setPosition(clock.set(value))
  }

  return <div className="stack">
    {!!geometry?.points.length && !fullGeometry && <Notice tone="warn">Playback uses the schematic because the selected schedule has missing directed road geometry.</Notice>}
    <div className="playback-stage">
      <Network title="Collection playback" nodes={nodes} trips={trips} ring={runMode(result) === 'ann_fixture'}
        geometry={fullGeometry ? geometry : undefined} playback={clock.subscribe} />
      <div className="playback-controls">
        <div className="action-row">
          <Button variant="primary" onClick={() => {
            if (playing) seek(clock.get())
            else {
              if (clock.get() >= timeline.duration) setPosition(clock.set(0))
              setPlaying(true)
            }
          }}>{playing ? <Pause size={16} /> : <Play size={16} />}{playing ? 'Pause' : 'Play'}</Button>
          <Button onClick={() => seek(0)}><RotateCcw size={15} />Restart</Button>
          <Select label="Playback speed" value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
            {speeds.map((value) => <option key={value} value={value}>{value}×</option>)}
          </Select>
        </div>
        <label className="playback-timeline">Schedule timeline
          <input type="range" min="0" max={timeline.duration} step="any" value={position}
            aria-valuetext={`${Math.round(100 * position / timeline.duration)}% of schedule · Trip ${frame.trip.index} · ${event}`}
            onChange={(event) => seek(Number(event.target.value))} />
        </label>
        <div className="scope-line" role="status"><Pill>{frame.trip.truck_id} · Trip {frame.trip.index}</Pill><strong>{event}</strong></div>
        <dl className="playback-readouts">
          <div><dt>On board / capacity</dt><dd>{number(frame.payload, 2)} / {number(capacity, 2)} kg</dd></div>
          <div><dt>Collected in selection</dt><dd>{number(frame.collected, 2)} kg</dd></div>
          <div><dt>Trips completed / remaining</dt><dd>{frame.completed} / {timeline.tripCount - frame.completed}</dd></div>
          {frame.leg && <div><dt>Directed leg progress</dt><dd>{Math.floor(frame.fraction * 100)}% · {number(frame.leg.distance_km, 2)} km leg</dd></div>}
        </dl>
        <p className="prose-note">Illustrative timing · one vehicle at a time · no travel or service time estimates.</p>
      </div>
    </div>
  </div>
}
