import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Maximize, Minimize, Pause, Play, X } from 'lucide-react'
import { useReducedMotion } from 'framer-motion'
import { section as MotionSlide } from 'framer-motion/m'
import { archiveQuery } from '../api/archive'
import { api, datasetQuery, fleetQuery, healthQuery, runGeometryQuery } from '../api/client'
import type { Experiment } from '../api/schema.generated'
import { AnnEvidence } from '../components/AnnEvidence'
import Chart from '../components/DeferredChart'
import { Network } from '../components/Network'
import { Playback } from '../components/Playback'
import { WorkspaceDialog } from '../components/WorkspaceDialog'
import { Button, Disclosure, Empty, ErrorNotice, Loading, MetricStrip, Notice, Pill, RunBanner, Select, Table } from '../components/ui'
import { experimentMode, number, runMode, tonnes, variantLabel } from '../format'
import { buildScenario, comparable, makeDraft } from '../scenario'
import { useWorkspace } from '../workspace'
import type { RunSnapshot } from '../workspace'
import { BenchmarkDetail, Environment, PipelineStages, PlanTraces } from './ExperimentTools'

const slides = [
  { title: 'Plan a day of waste collection', question: 'How can the available fleet serve demand without exceeding payload or daily range?' },
  { title: 'The Ibrahimia study', question: 'Which inputs describe the district, and where does the evidence end?' },
  { title: 'One pipeline, three decisions', question: 'Estimate demand, assign areas to trucks, then order each depot trip.' },
  { title: 'Demand by collection area', question: 'How does the configured ANN respond to the study inputs?' },
  { title: 'Assign areas to the fleet', question: 'How did the genetic search score the assignment, and what did independent replay confirm?' },
  { title: 'Order each directed tour', question: 'What did the ant colony search find for the scheduled stops?' },
  { title: 'Follow a truck through its day', question: 'See each pickup accumulate until the truck returns to unload.' },
  { title: 'Compare methods and exact tours', question: 'Compare strategies on paired seeds and check sampled stop orders with the exact oracle.' },
  { title: 'Stress the collection plan', question: 'What happens when demand, fleet availability, payload or range changes?' },
  { title: 'Estimate fuel and direct CO₂', question: 'Apply documented operating assumptions to the validated distance.' },
  { title: 'What the study supports', question: 'Close with validated outcomes and the evidence needed for a real deployment.' },
]

const lastSlide = slides.length - 1
const walkthroughDelay = 18_000
const interactiveSlides = [3, 4, 5, 6, 7, 8, 9]

export default function Presentation({ close }: { close: () => void }) {
  const { active } = useWorkspace()
  const [chosen, setRun] = useState<RunSnapshot | null>(active?.run.result.validation.valid ? active : null)
  return <WorkspaceDialog label="WasteFlow presentation" onClose={close}>
    <PresentationContent chosen={chosen} setRun={setRun} close={close} />
  </WorkspaceDialog>
}

function PresentationContent({ chosen, setRun, close }: {
  chosen: RunSnapshot | null; setRun: (run: RunSnapshot) => void; close: () => void
}) {
  const { active, activeJob, executeScenario } = useWorkspace()
  const reduceMotion = useReducedMotion()
  const [page, setPage] = useState(0)
  const [advancing, setAdvancing] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [fullscreenError, setFullscreenError] = useState(false)
  const ownsFullscreen = useRef(false)
  const layout = useRef<HTMLDivElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  const health = useQuery(healthQuery)
  const dataset = useQuery(datasetQuery())
  const fleet = useQuery({ ...fleetQuery(), enabled: page === 0 })
  const reusable = active?.run.result.validation.valid && runMode(active.run.result) === 'ann_fixture' ? active : null
  const demo = useMutation({
    mutationFn: async () => {
      if (reusable) return reusable
      if (!dataset.data || !fleet.data) throw new Error('The workbook and fleet must be available to execute the demo.')
      const scenario = buildScenario(makeDraft(null), dataset.data.areas, fleet.data.trucks)
      const run = await executeScenario(scenario.request, scenario.fleet)
      if (!run.run.result.validation.valid) throw new Error('The synthetic run failed independent validation. Inspect the result in System Validation.')
      return run
    },
    onSuccess: (run) => { setRun(run); navigate(1) },
  })
  const demoReady = !!reusable || (!!dataset.data && !!fleet.data && !!health.data?.ann.ready && !health.isError)
  const slide = slides[page]

  useEffect(() => {
    const changed = () => {
      if (!document.fullscreenElement) ownsFullscreen.current = false
      setFullscreen(ownsFullscreen.current && document.fullscreenElement === document.documentElement)
    }
    document.addEventListener('fullscreenchange', changed)
    return () => {
      document.removeEventListener('fullscreenchange', changed)
      if (ownsFullscreen.current && document.fullscreenElement === document.documentElement) {
        ownsFullscreen.current = false
        void document.exitFullscreen().catch(() => {})
      }
    }
  }, [])
  useEffect(() => {
    if (!advancing || interactiveSlides.includes(page) || page === lastSlide) return
    const timer = window.setTimeout(() => {
      if (interactiveSlides.includes(page + 1) || page + 1 === lastSlide) setAdvancing(false)
      setPage(page + 1)
    }, walkthroughDelay)
    return () => window.clearTimeout(timer)
  }, [advancing, page])
  useEffect(() => {
    title.current?.focus({ preventScroll: true })
    layout.current?.closest('dialog')?.scrollTo?.(0, 0)
  }, [page])

  function navigate(index: number) {
    setAdvancing(false)
    setPage(Math.max(0, Math.min(lastSlide, index)))
  }
  function onKeyDown(event: KeyboardEvent) {
    const target = event.target
    if (target instanceof Element && target.closest('input, select, textarea, [role="group"], .maplibre-host')) return
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      navigate(page + (event.key === 'ArrowLeft' ? -1 : 1))
    }
  }
  async function toggleFullscreen() {
    if (!document.documentElement.requestFullscreen) { setFullscreenError(true); return }
    try {
      if (ownsFullscreen.current) await document.exitFullscreen()
      else {
        ownsFullscreen.current = true
        await document.documentElement.requestFullscreen()
      }
      setFullscreenError(false)
    } catch {
      ownsFullscreen.current = false
      setFullscreenError(true)
    }
  }

  return <div className="presentation" ref={layout} onKeyDown={onKeyDown}>
    <header className="dialog-header presentation-header">
      <span className="eyebrow">WasteFlow · Guided presentation</span>
      <div className="action-row">
        <Button onClick={() => void toggleFullscreen()}>{fullscreen ? <Minimize size={16} /> : <Maximize size={16} />}{fullscreen ? 'Leave fullscreen' : 'Fullscreen'}</Button>
        <Button onClick={close}><X size={16} />Exit presentation</Button>
      </div>
    </header>
    {fullscreenError && <Notice tone="warn">Browser fullscreen is unavailable. The presentation remains open in expanded mode.</Notice>}
    <nav className="presentation-navigation" aria-label="Presentation navigation">
      <Button aria-label="Previous slide" disabled={page === 0} onClick={() => navigate(page - 1)}><ArrowLeft size={18} /></Button>
      <Select label="Slide" value={page} onChange={(event) => navigate(Number(event.target.value))}>
        {slides.map((item, index) => <option key={item.title} value={index}>{index + 1} / {slides.length} · {item.title}</option>)}
      </Select>
      <Button aria-label="Next slide" disabled={page === lastSlide} onClick={() => navigate(page + 1)}><ArrowRight size={18} /></Button>
      <Button disabled={interactiveSlides.includes(page) || page === lastSlide} onClick={() => setAdvancing(!advancing)}>
        {advancing ? <Pause size={16} /> : <Play size={16} />}{advancing ? 'Pause auto-advance' : 'Auto-advance slide'}
      </Button>
    </nav>
    <MotionSlide key={page} className="presentation-slide stack" initial={reduceMotion ? false : { opacity: 0 }} animate={{ opacity: 1 }}
      transition={{ duration: .2 }} aria-labelledby="slide-title">
      <div className="presentation-title">
        <h2 id="slide-title" data-dialog-focus ref={title} tabIndex={-1}>{slide.title}</h2>
        <p>{slide.question}</p>
      </div>
      {page === 0 ? <div className="presentation-intro">
        <Network title="Collection planning topology" nodes={dataset.data?.areas.map((row) => row.area_id) ?? []} ring />
        <section className="dark-feature quick-start">
          <h3>Start the synthetic demo</h3>
          <p>{reusable ? 'Use the independently validated ANN run already in the workspace.' : 'Execute the weekday ANN scenario with the workbook fleet, synthetic roads and seed 42.'}</p>
          <Button variant="primary" disabled={!demoReady || !!activeJob || demo.isPending} onClick={() => demo.mutate()}><Play size={17} />Start synthetic demo</Button>
          {chosen && <Button onClick={() => navigate(1)}>Continue with selected run</Button>}
          {!reusable && health.data && !health.data.ann.ready && <p>{health.data.ann.message}</p>}
          {health.data && !health.data.geometry.ready && <p>Verified geometry is unavailable. The demo uses a schematic.</p>}
          {demo.isPending && <Loading>Running the synthetic scenario and independent replay…</Loading>}
          {demo.isError && <ErrorNotice error={demo.error} />}
        </section>
      </div> : <SlideEvidence page={page} active={chosen} />}
      {chosen && page > 0 && <RunBanner snapshot={chosen} />}
    </MotionSlide>
    {page === 0 && !reusable && <div className="stack">
      {health.isError && <ErrorNotice error={health.error} retry={() => void health.refetch()} />}
      {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
      {fleet.isError && <ErrorNotice error={fleet.error} retry={() => void fleet.refetch()} />}
    </div>}
  </div>
}

function SlideEvidence({ page, active }: { page: number; active: RunSnapshot | null }) {
  switch (page) {
    case 1: return <StudyScope />
    case 2: return <><Pill>Conceptual illustration</Pill><PipelineStages /></>
    case 7: return <StudyResults kind="baselines" />
    case 8: return <><ScenarioPair active={active} /><StudyResults kind="robustness" /></>
    case 10: return <Conclusions active={active} />
  }
  if (!active) return <Empty title="No validated run selected">Start the synthetic demo on slide 1 to show run evidence.</Empty>
  switch (page) {
    case 3: return <ForecastSlide active={active} />
    case 4: return <PlanTraces active={active} stage="ga" />
    case 5: return <PlanTraces active={active} stage="aco" />
    case 6: return <PlaybackSlide active={active} />
    case 9: return <Environment active={active} />
  }
  return null
}

function StudyScope() {
  const dataset = useQuery(datasetQuery())
  const health = useQuery(healthQuery)
  return <div className="stack">
    {dataset.isPending && <Loading>Loading the study workbook…</Loading>}
    {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
    {dataset.data && <>
      <MetricStrip items={[
        { label: 'Workbook study areas', value: dataset.data.areas.length },
        { label: 'Historical records', value: dataset.data.historical_records },
        { label: 'Workbook coverage', value: `${dataset.data.first_date ?? '—'} – ${dataset.data.last_date ?? '—'}` },
      ]} />
      <p>Workbook · {dataset.data.provenance.source}. Historical data status · {dataset.data.historical_data_statuses.join(', ') || 'unavailable'}.</p>
      <Disclosure title="Workbook area provenance"><Table label="Study area inputs" columns={['Area', 'Population', 'km²', 'Status']}
        rows={dataset.data.areas.map((row) => [`${row.area_id} · ${row.name}`, number(row.population, 0), number(row.area_km2, 3), row.data_status])} /></Disclosure>
    </>}
    {health.isError && <ErrorNotice error={health.error} retry={() => void health.refetch()} />}
    {health.data && <Notice tone={health.data.geometry.ready ? 'info' : 'warn'}>{health.data.geometry.message}</Notice>}
  </div>
}

function ForecastSlide({ active }: { active: RunSnapshot }) {
  const { demand } = active.run.result
  const [area, setArea] = useState(demand.values[0]?.area_id ?? '')
  const ann = demand.mode === 'ann'
  const override = active.request.scenario
  return <div className="split split-equal">
    <div className="stack">
      <h3 className="section-title">{ann ? 'ANN-based planning demand' : 'Selected run planning demand'}</h3>
      <p className="prose-note">{demand.provenance.source} · {demand.day_type ?? demand.reference_date ?? demand.mode}</p>
      {ann && <p className="prose-note">The ANN learned from synthetic targets. {((override?.demand_multiplier ?? 1) !== 1 || override?.areas?.length)
        ? 'The selected scenario applies demand overrides to its predictions.' : 'The chart shows the demand used in this run.'}</p>}
      <Chart label="Selected run demand by area" unit="kg/day" categories={demand.values.map((entry) => entry.area_id)}
        onSelect={setArea} series={[{ name: 'Planning demand', values: demand.values.map((entry) => entry.waste_kg) }]} />
    </div>
    {ann && <div className="stack">
      <Select label="ANN response area" value={area} onChange={(event) => setArea(event.target.value)}>
        {demand.values.map((row) => <option key={row.area_id}>{row.area_id}</option>)}
      </Select>
      <AnnEvidence areaId={area} initialDay={demand.day_type ?? 'Weekday'} />
    </div>}
  </div>
}

function PlaybackSlide({ active }: { active: RunSnapshot }) {
  const geometry = useQuery(runGeometryQuery(active.run.run_id))
  return <div className="stack presentation-playback">
    {geometry.isPending && <Loading>Checking for verified directed road geometry…</Loading>}
    {geometry.isError && <ErrorNotice error={geometry.error} retry={() => void geometry.refetch()} />}
    <Playback active={active} geometry={geometry.data} />
  </div>
}

function StudyResults({ kind }: { kind: 'baselines' | 'robustness' }) {
  const { experiments } = useWorkspace()
  const archive = useQuery(archiveQuery(`ann_fixture/${kind}`))
  const [selection, setSelection] = useState('')
  const [sample, setSample] = useState(0)
  const studies = experiments.filter((item) => {
    const spec = item.manifest.spec
    return spec !== null && typeof spec === 'object' && 'kind' in spec && spec.kind === kind
  })
  const evidence = studies.find((item) => item.experiment_id === selection) ?? archive.data
  const benchmark = evidence?.fixed_trip_benchmarks[sample]
  const robustness = kind === 'robustness'
  return <div className="stack">
    {!!studies.length && <Select label="Experiment evidence" value={selection} onChange={(event) => {
      setSelection(event.target.value); setSample(0)
    }}>
      <option value="">Archived synthetic-road study</option>
      {studies.map((item) => <option key={item.experiment_id} value={item.experiment_id}>{item.experiment_id} · {experimentMode(item)}</option>)}
    </Select>}
    {!evidence && archive.isPending && <Loading>Opening archived evidence…</Loading>}
    {!evidence && archive.isError && <ErrorNotice error={archive.error} retry={() => void archive.refetch()} />}
    {evidence && <>
      <p><strong>{experimentMode(evidence)}</strong> · {evidence.experiment_id} · {evidence.trials.length} trials · {evidence.trials.filter((row) => !row.valid).length} invalid.</p>
      <StudyMeans evidence={evidence} robustness={robustness} />
      {robustness && <p className="prose-note">Reference shortfall reflects frozen trip replay against the study’s reference demand.</p>}
      {!!evidence.fixed_trip_benchmarks.length && <Disclosure title="Sampled exact routing benchmark">
        <div className="stack">
          <Select label="Benchmark stop set" value={sample} onChange={(event) => setSample(Number(event.target.value))}>
            {evidence.fixed_trip_benchmarks.map((item, index) => <option key={index} value={index}>{item.stops.join(' · ')} · seed {item.seed}</option>)}
          </Select>
          {benchmark && <BenchmarkDetail key={sample} item={benchmark} />}
          <p className="prose-note">The oracle evaluates visit order on a fixed stop set. Fleet scheduling is outside its scope.</p>
        </div>
      </Disclosure>}
      <Button variant="quiet" asChild><a href={`#/experiments?study=${encodeURIComponent(selection || `ann_fixture/${kind}`)}`}>Open trial register and sensitivity tools</a></Button>
    </>}
  </div>
}

function StudyMeans({ evidence, robustness }: { evidence: Experiment; robustness: boolean }) {
  return <Table label={robustness ? 'Robustness outcomes' : 'Baseline outcomes'}
    columns={[robustness ? 'Stress' : 'Method', 'Valid n', 'Mean scheduled km', 'Mean uncollected planning kg',
      robustness ? 'Mean unserved reference kg in replay' : 'Mean planning coverage %']}
    rows={Object.entries(evidence.aggregates).map(([id, row]) => [variantLabel(id), row.distance_km?.n ?? 0,
      number(row.distance_km?.mean, 2), number(row.uncollected_kg?.mean, 2),
      number(robustness ? row.realized_uncollected_kg?.mean : row.coverage_pct?.mean, 2)])} />
}

function ScenarioPair({ active }: { active: RunSnapshot | null }) {
  const { baseline } = useWorkspace()
  return <div className="stack">
    {active && baseline?.run.result.validation.valid && baseline.run.run_id !== active.run.run_id ? <>
      <h3 className="section-title">Selected run and pinned scenario</h3>
      {!comparable(active, baseline) && <Notice tone="warn">The scenarios have different inputs. This comparison is descriptive.</Notice>}
      <Table label="Pinned scenario comparison" columns={['Run', 'Demand kg', 'Uncollected kg', 'Distance km']}
        rows={[active, baseline].map((item) => {
          const result = item.run.result.validation
          return [item.run.run_id.slice(0, 8), number(result.planning_demand_kg, 2), number(result.uncollected_kg, 2), number(result.distance_km, 2)]
        })} />
    </> : <p>Use Simulation Lab to vary fleet and demand and pin a scenario for comparison.</p>}
    <Button variant="quiet" asChild><a href="#/simulation">Open Simulation Lab</a></Button>
    <h3 className="section-title">Robustness evidence</h3>
  </div>
}

function Conclusions({ active }: { active: RunSnapshot | null }) {
  const evaluation = useQuery({
    queryKey: ['ann', 'evaluation'],
    queryFn: ({ signal }) => api('GET /ann/evaluation', { signal }),
    staleTime: 300_000,
  })
  const result = active?.run.result
  const validation = result?.validation
  return <div className="stack">
    {validation && <MetricStrip items={[
      { label: 'Planned collection', value: tonnes(validation.planned_collected_kg), unit: 't' },
      { label: 'Uncollected', value: number(validation.uncollected_kg, 2), unit: 'kg' },
      { label: 'Trips', value: validation.trip_count },
      { label: 'Scheduled distance', value: number(validation.distance_km, 2), unit: 'km' },
    ]} />}
    {result && <p>The selected plan {result.validation.feasible ? 'passed feasibility checks' : 'retains a demand or feasibility shortfall'} on {result.matrix_provenance.source}.</p>}
    <p>Synthetic training targets limit generalization. The exact oracle bounds visit ordering only. Environmental estimates depend on documented factors.</p>
    {result?.matrix_provenance.kind === 'fixture' && <Notice tone="warn">Synthetic roads do not establish real collection distances or costs in Ibrahimia.</Notice>}
    {evaluation.isPending && <Loading>Checking independent ANN evidence…</Loading>}
    {evaluation.isError && <ErrorNotice error={evaluation.error} retry={() => void evaluation.refetch()} />}
    {evaluation.data?.state === 'unavailable' && <Notice tone="warn">Independent ANN evaluation unavailable. {evaluation.data.reason}</Notice>}
    {evaluation.data?.state === 'evaluated' && <p>Independent evaluation · {evaluation.data.test_rows} rows. {evaluation.data.limitation}</p>}
  </div>
}
