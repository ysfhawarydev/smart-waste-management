import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, MapPin, Maximize, Play, X } from 'lucide-react'
import { datasetQuery, healthQuery, runGeometryQuery } from '../api/client'
import { Network, VehicleChip } from '../components/Network'
import { Playback } from '../components/Playback'
import { WorkspaceDialog } from '../components/WorkspaceDialog'
import { tripKey } from '../playback'
import { TripDetail } from '../components/TripDetail'
import { Button, Disclosure, Empty, ErrorNotice, Loading, Notice, PageTitle, Panel, Pill, RunBanner, Select } from '../components/ui'
import { number, runMode } from '../format'
import { useWorkspace } from '../workspace'
import type { RunSnapshot } from '../workspace'

const linkFilters = () => new URLSearchParams(window.location.hash.split('?')[1])

function RouteWorkspace({ active }: { active: RunSnapshot }) {
  const [truckChoice, setTruck] = useState(() => linkFilters().get('truck') ?? '')
  const [areaChoice, setArea] = useState(() => linkFilters().get('area') ?? '')
  const [expanded, setExpanded] = useState(false)
  const [playback, setPlayback] = useState(false)
  const [tripId, setTrip] = useState(() => linkFilters().get('trip') ?? '')
  const { run } = active
  const { result } = run
  const nodes = result.demand.values.map((demand) => demand.area_id)
  const truck = active.fleet.some((item) => item.truck_id === truckChoice) ? truckChoice : ''
  const area = nodes.includes(areaChoice) ? areaChoice : ''
  const geometry = useQuery(runGeometryQuery(run.run_id))
  const trips = useMemo(() => result.plan.trips.filter((trip) =>
    (!truck || trip.truck_id === truck) && (!area || trip.stops.some((stop) => stop.area_id === area))),
  [result.plan.trips, truck, area])
  const selected = trips.find((trip) => tripKey(trip) === tripId ||
    (!!truck && String(trip.index) === tripId))
  const plotted = useMemo(() => selected ? [selected] : trips, [selected, trips])
  const inspected = selected ?? trips[0]
  const drawn = geometry.data?.points.length
  const plottedKeys = new Set(plotted.map(tripKey))
  const missing = geometry.data?.trips.filter((trip) => plottedKeys.has(`${trip.truck_id}/${trip.trip_index}`))
    .flatMap((trip) => trip.legs.filter((leg) => !leg.coordinates)).length

  function chooseArea(id: string) { setArea(id); setTrip('') }

  return <WorkspaceDialog label={expanded ? 'Expanded Route Atlas' : 'Atlas workspace'} modal={expanded} onClose={() => setExpanded(false)}>
    <div className={expanded ? 'dialog-inner atlas-content' : 'atlas-content'}>
      <div className="action-row atlas-actions">
        <Button aria-pressed={playback} onClick={() => setPlayback(!playback)}><Play size={16} />{playback ? 'Return to route inspection' : 'Animate schedule'}</Button>
        <Button data-dialog-focus onClick={() => setExpanded(!expanded)}>
          {expanded ? <><X size={16} />Close atlas</> : <><Maximize size={16} />Expand atlas</>}
        </Button>
      </div>
      <RunBanner snapshot={active} />
      {playback ? <Playback active={active} geometry={geometry.data} initialTruck={truck || inspected?.truck_id}
        initialTrip={selected ? tripKey(selected) : undefined} /> : <div className="atlas-workspace">
        <Network title="Directed route workspace" nodes={nodes} trips={plotted} ring={runMode(result) === 'ann_fixture'}
          geometry={geometry.data} loadingGeometry={geometry.isPending} area={area} onArea={chooseArea}
          advanced demand={result.demand.values} />
        <aside className="atlas-inspector" aria-label="Route inspector">
          <div className="atlas-inspector-header"><h2 className="section-title">Route inspector</h2><Pill>{trips.length} trips</Pill></div>
          <div className="atlas-filters">
            <div className="truck-switcher" role="group" aria-label="Truck filter">
              <button type="button" aria-pressed={!truck} onClick={() => { setTruck(''); setTrip('') }}>All trucks</button>
              {active.fleet.map((item) => <button key={item.truck_id} type="button" aria-pressed={truck === item.truck_id}
                onClick={() => { setTruck(item.truck_id); setTrip('') }}><VehicleChip id={item.truck_id} /></button>)}
            </div>
            <div className="form-grid">
              <Select label="Area" value={area} onChange={(event) => chooseArea(event.target.value)}>
                <option value="">All areas</option>{nodes.map((id) => <option key={id}>{id}</option>)}
              </Select>
              <Select label="Trip" value={selected ? tripKey(selected) : ''} onChange={(event) => setTrip(event.target.value)}>
                <option value="">All matching trips</option>
                {trips.map((trip) => <option key={tripKey(trip)} value={tripKey(trip)}>
                  {trip.truck_id} · Trip {trip.index}
                </option>)}
              </Select>
            </div>
          </div>
          <div className="atlas-sequence">
            {area && <p className="prose-note">{area} · {number(result.demand.values.find((item) => item.area_id === area)?.waste_kg, 2)} kg/day planning demand</p>}
            {inspected ? <><div className="scope-line">
              <strong>{inspected.truck_id} · Trip {inspected.index}</strong><Pill>{number(inspected.distance_km, 2)} km</Pill>
            </div>{!selected && <p className="prose-note">First matching trip</p>}
            <TripDetail trip={inspected} /></> : <Empty title="No matching trips">Change the area or vehicle filter to inspect another route.</Empty>}
          </div>
        </aside>
      </div>}
      {geometry.isError && <ErrorNotice error={geometry.error} retry={() => void geometry.refetch()} />}
      {!geometry.isPending && !drawn && <Notice tone="warn">
        This run has no verified coordinates. The schematic shows collection order and the distance values come from the run matrix.
      </Notice>}
      {!!drawn && <>
        {!!missing && <Notice tone="warn">{missing} selected directed legs lack verified geometry and are omitted from the map. All legs remain available in trip detail.</Notice>}
        <Disclosure title="GIS layer provenance">
          <dl className="key-value">
            <dt>Points</dt><dd>{geometry.data?.points_provenance?.source ?? 'Unavailable'}</dd>
            <dt>Road geometry</dt><dd>{geometry.data?.roads_provenance?.source ?? 'Unavailable'}</dd>
            <dt>Directed distances</dt><dd>{result.matrix_provenance.source}</dd>
          </dl>
        </Disclosure>
      </>}
    </div>
  </WorkspaceDialog>
}

function AtlasPreview() {
  const dataset = useQuery(datasetQuery())
  const health = useQuery(healthQuery)
  const [selected, setArea] = useState('')
  const nodes = dataset.data?.areas.map((item) => item.area_id) ?? []
  const area = dataset.data?.areas.find((item) => item.area_id === selected)
  return <>
    <div className="atlas-workspace">
      <Network title="Synthetic planning topology" nodes={nodes} ring={!!nodes.length} area={selected} onArea={setArea} advanced />
      <aside className="atlas-inspector" aria-label="Study area inspector">
        <div className="atlas-inspector-header"><h2 className="section-title">Area explorer</h2><Pill>Pre-execution</Pill></div>
        <div className="atlas-filters">
          {dataset.isPending && <Loading>Loading study areas…</Loading>}
          {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
          {nodes.length > 0 && <Select label="Study area" value={selected} onChange={(event) => setArea(event.target.value)}>
            <option value="">Choose an area</option>
            {nodes.map((id) => <option key={id}>{id}</option>)}
          </Select>}
          {area && <dl className="key-value">
            <dt>Area</dt><dd>{area.area_id} · {area.name}</dd>
            <dt>Population</dt><dd>{number(area.population, 0)}</dd>
            <dt>Extent</dt><dd>{number(area.area_km2, 3)} km²</dd>
            <dt>Source status</dt><dd>{area.data_status}</dd>
          </dl>}
          <p className="prose-note">{health.data?.geometry.ready ? 'Execute a GIS run to load its verified layers.' :
            'Synthetic ring preview. Run a scenario to see vehicle assignments and visit sequences.'}</p>
          <Button variant="primary" asChild><a href="#/simulation">Configure a run <ArrowUpRight size={15} /></a></Button>
        </div>
      </aside>
    </div>
    <Panel className="panel-flat" title="Available layers" action={<MapPin size={19} />}>
      <div className="action-row"><Pill>Synthetic topology</Pill><Pill tone={health.data?.geometry.ready ? 'good' : 'warn'}>
        {health.isPending ? 'Checking GIS' : health.isError ? 'GIS status unknown' : health.data.geometry.ready ? 'GIS geometry ready for runs' : 'Verified GIS geometry unavailable'}
      </Pill></div>
    </Panel>
  </>
}

export default function Atlas() {
  const { active } = useWorkspace()
  return <>
    <PageTitle title="Route Atlas" description="Inspect directed collection tours, depot returns and available geographic layers." />
    {active ? <RouteWorkspace key={active.run.run_id} active={active} /> : <AtlasPreview />}
  </>
}
