import { lazy, Suspense, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowUpRight, BrainCircuit, GitBranch, Layers, MapPin, Play, Presentation as PresentationIcon, Route, ShieldCheck, Truck } from 'lucide-react'
import { archiveQuery } from '../api/archive'
import { datasetQuery, fleetQuery, healthQuery, runGeometryQuery } from '../api/client'
import { Network, VehicleChip } from '../components/Network'
import { Button, ErrorNotice, Loading, MetricStrip, PageTitle, Panel, Pill, RunBanner } from '../components/ui'
import { experimentMode, number, runMode, tonnes } from '../format'
import { buildScenario, makeDraft } from '../scenario'
import { useWorkspace } from '../workspace'

const Presentation = lazy(() => import('./Presentation'))

export default function Overview() {
  const [presenting, setPresenting] = useState(false)
  const [selected, setSelected] = useState('')
  const { active, activeJob, experiments, executeScenario } = useWorkspace()
  const run = active?.run
  const report = run?.result.validation
  const health = useQuery(healthQuery)
  const dataset = useQuery(datasetQuery())
  const fleet = useQuery({ ...fleetQuery(), enabled: !active })
  const archive = useQuery(archiveQuery('ann_fixture/baselines'))
  const quickRun = useMutation({
    mutationFn: () => {
      if (!dataset.data || !fleet.data) throw new Error('Load study and fleet inputs first.')
      const { request, fleet: snapshot } = buildScenario(makeDraft(null), dataset.data.areas, fleet.data.trucks)
      return executeScenario(request, snapshot)
    },
  })
  const runId = run?.run_id
  const geometry = useQuery(runGeometryQuery(runId))
  const ready = health.data
  const trucks = active?.fleet ?? fleet.data?.trucks
  const areas = run?.result.demand.values ?? dataset.data?.areas ?? archive.data?.trials[0]?.planning ?? []
  const area = areas.some((item) => item.area_id === selected) ? selected : ''
  const selectedPlanning = run?.result.demand.values.find((entry) => entry.area_id === area)
  const selectedSource = dataset.data?.areas.find((entry) => entry.area_id === area)
  const trips = run?.result.plan.trips
  const ring = run ? runMode(run.result) === 'ann_fixture' : areas.length > 0
  const latest = experiments[0] ?? archive.data
  const archiveBest = !experiments.length ? latest?.aggregates['ga+aco'] : undefined
  const available = trucks?.filter((truck) => truck.active).length
  const quickReady = !!dataset.data && !!fleet.data && !dataset.isError && !fleet.isError && !!ready?.ann.ready && !health.isError
  const metrics = report ? [
    { label: 'Planning demand', value: tonnes(report.planning_demand_kg), unit: 't/day' },
    { label: 'Planned collection', value: tonnes(report.planned_collected_kg), unit: 't' },
    { label: 'Planning coverage', value: number(report.coverage_pct, 2), unit: '%' },
    { label: 'Scheduled distance', value: number(report.distance_km, 2), unit: 'km' },
    { label: 'Depot trips', value: report.trip_count },
  ] : [
    { label: 'Study areas', value: number(dataset.data?.areas.length, 0), detail: 'Workbook inputs' },
    { label: 'Available vehicles', value: number(available, 0), detail: trucks ? `of ${trucks.length} in workbook fleet` : undefined },
    { label: 'Demand records', value: number(dataset.data?.historical_records, 0), detail: 'Synthetic daily history' },
    { label: 'Planning state', value: quickRun.isPending ? 'Running' : quickReady ? 'Ready to configure' : 'Awaiting inputs',
      detail: 'No active collection run' },
  ]
  const stages = [
    { icon: BrainCircuit, title: 'ANN demand', detail: 'Day-type forecast', state: run?.result.demand.mode === 'ann' ? 'Executed' : ready?.ann.ready ? 'Ready' : health.isPending ? 'Checking' : 'Unavailable' },
    { icon: GitBranch, title: 'GA assignment', detail: 'Truck allocation', state: run?.result.assignment.ga_estimates ? 'Executed' : 'Awaiting run' },
    { icon: Route, title: 'ACO routing', detail: 'Directed depot tours', state: trips?.some((trip) => trip.aco) ? 'Executed' : 'Awaiting trips' },
    { icon: ShieldCheck, title: 'Independent replay', detail: report ? `${number(report.uncollected_kg, 2)} kg uncollected` : 'Mass, payload and range',
      state: !report ? 'Awaiting run' : report.feasible ? 'Feasible' : report.valid ? 'Incomplete' : 'Invalid' },
  ]

  return <>
    <PageTitle title="Operations Overview" description="Plan collection across Ibrahimia and track the evidence behind each schedule."
      action={<div className="action-row">
        <Button onClick={() => setPresenting(true)}><PresentationIcon size={16} />Presentation</Button>
        <Button variant={active ? 'secondary' : 'quiet'} asChild><a href="#/simulation">Open Simulation Lab <ArrowUpRight size={15} /></a></Button>
      </div>} />
    {presenting && <Suspense fallback={<Loading>Opening presentation…</Loading>}>
      <Presentation close={() => setPresenting(false)} />
    </Suspense>}
    <section className="command-metrics" aria-label={active ? 'Current run metrics' : 'Available study inputs'}>
      <div className="scope-line"><span className="eyebrow">{active ? 'Current collection plan' : 'Available study inputs'}</span>
        {!active && <Pill>Pre-execution</Pill>}</div>
      <MetricStrip items={metrics} />
    </section>
    {active && <RunBanner snapshot={active} />}
    <div className="command-workspace">
      <Network nodes={areas.map((item) => item.area_id)} trips={trips?.filter((trip) => !area || trip.stops.some((stop) => stop.area_id === area))}
        ring={ring} geometry={geometry.data} loadingGeometry={!!runId && geometry.isPending} area={area} onArea={setSelected}
        title={run ? 'Collection network' : 'Ibrahimia study schematic'} />
      <div className="command-rail">
        {!active ? <section className="quick-start dark-feature" aria-labelledby="quick-start-title">
          <span className="eyebrow"><MapPin size={13} /> Synthetic road scenario</span>
          <h2 id="quick-start-title">Run the weekday plan</h2>
          <p>Use the ANN forecast, supplied fleet and synthetic ring. Weekday · seed 42.</p>
          <Button variant="primary" disabled={!!activeJob || !quickReady}
            onClick={() => { setSelected(''); quickRun.mutate() }}><Play size={16} />{quickRun.isPending ? 'Running…' : 'Run weekday scenario'}</Button>
          {ready && !ready.ann.ready && <p>{ready.ann.message}</p>}
        </section> : area ? <Panel title={`Area ${area}`} description="Selected from the collection diagram">
          <MetricStrip items={[{ label: 'Planning demand', value: number(selectedPlanning?.waste_kg, 2), unit: 'kg/day' }]} />
          <Button asChild variant="quiet"><a href={`#/atlas?area=${area}`}>Inspect area routes <ArrowUpRight size={15} /></a></Button>
        </Panel> : <Panel title="Route inspection" description="Select an area in the schematic or inspect the run’s full sequence in Route Atlas.">
          <Button asChild variant="quiet"><a href="#/atlas">Open Route Atlas <ArrowUpRight size={15} /></a></Button>
        </Panel>}
        <Panel title="Planning pipeline" className="pipeline-panel">
          <ol className="pipeline">{stages.map(({ icon: Icon, title, detail, state }) => <li key={title}>
            <span className="stage-icon"><Icon size={16} aria-hidden="true" /></span><div><strong>{title}</strong><small>{detail}</small></div>
            <Pill tone={['Ready', 'Executed', 'Feasible'].includes(state) ? 'good' : ['Incomplete', 'Unavailable', 'Invalid'].includes(state) ? 'warn' : 'neutral'}>{state}</Pill>
          </li>)}</ol>
        </Panel>
      </div>
    </div>
    {!active && area && selectedSource && <section className="selected-area"><MapPin size={17} />
      <strong>{area} · {selectedSource.name}</strong><span>Population {number(selectedSource.population, 0)}</span>
      <span>{number(selectedSource.area_km2, 3)} km²</span><span>{selectedSource.data_status}</span></section>}
    {quickRun.isError && <ErrorNotice error={quickRun.error} />}
    {geometry.isError && <ErrorNotice error={geometry.error} retry={() => void geometry.refetch()} />}
    {health.isError && <ErrorNotice error={health.error} retry={() => void health.refetch()} />}
    {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
    <div className="split split-equal">
      <Panel className="panel-flat" title="Fleet readiness" description={active ? 'Submitted scenario fleet' : 'Workbook vehicle register'}
        action={<Button variant="quiet" asChild><a href="#/fleet">Fleet details <ArrowUpRight size={15} /></a></Button>}>
        {fleet.isError && !active ? <ErrorNotice error={fleet.error} retry={() => void fleet.refetch()} />
          : trucks ? <div className="fleet-readiness">{trucks.map((truck) => <div key={truck.truck_id}>
            <Truck size={16} aria-hidden="true" /><VehicleChip id={truck.truck_id} />
            <span>{truck.active ? 'Available' : 'Unavailable'}</span>
          </div>)}</div> : <Loading>Loading fleet register…</Loading>}
      </Panel>
      <Panel className="panel-flat" title={experiments.length ? 'Latest generated experiment' : 'Archived comparison'}
        description={latest ? experimentMode(latest) : 'Phase 3 algorithm study'}
        action={<Button variant="quiet" asChild><a href={experiments.length && latest ? `#/experiments?study=${latest.experiment_id}` : '#/experiments'}>Inspect <ArrowUpRight size={15} /></a></Button>}>
        {latest ? <MetricStrip items={[
          { label: 'Trials', value: latest.trials.length },
          { label: 'Variants', value: Object.keys(latest.aggregates).length },
          archiveBest ? { label: 'GA + ACO mean distance', value: number(archiveBest.distance_km.mean), unit: 'km' }
            : { label: 'Invalid trials', value: latest.trials.filter((trial) => !trial.valid).length },
        ]} /> : archive.isError ? <ErrorNotice error={archive.error} retry={() => void archive.refetch()} />
          : <Loading><Layers size={15} aria-hidden="true" />Opening archive…</Loading>}
      </Panel>
    </div>
  </>
}
