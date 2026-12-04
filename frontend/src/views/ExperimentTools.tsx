import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { api, datasetQuery, planExplanationQuery } from '../api/client'
import type { BenchmarkRequest, EnvironmentRequest, ExperimentRequest, RouteBenchmark } from '../api/schema.generated'
import { BrainCircuit, GitBranch, Route, ShieldCheck } from 'lucide-react'
import Chart from '../components/DeferredChart'
import { TripDetail } from '../components/TripDetail'
import { VehicleChip } from '../components/Network'
import { tripKey } from '../playback'
import { Button, Disclosure, Empty, ErrorNotice, Input, Issues, Loading, MetricStrip, Notice, Panel, Pill, Select, Table } from '../components/ui'
import { humanize, isAnn, modeLabels, number, runMode, signed } from '../format'
import type { DayType, Mode } from '../format'
import { useWorkspace } from '../workspace'
import type { RunSnapshot } from '../workspace'

type ExperimentKind = NonNullable<ExperimentRequest['kind']>
type MatrixMode = NonNullable<BenchmarkRequest['mode']>
export const kindLabels: Record<ExperimentKind, string> = {
  baselines: 'Four-arm comparison', prediction: 'Forecast / reference replay',
  robustness: 'Robustness trials', sensitivity: 'Parameter sensitivity',
}

const parameters = ['aco.n_ants', 'aco.n_iterations', 'aco.alpha', 'aco.beta', 'aco.rho', 'aco.patience', 'aco.q',
  'aco.elitist_weight', 'ga.pop_size', 'ga.generations', 'ga.crossover_rate', 'ga.mutation_rate']

function parseList(value: string) {
  return value.split(',').map((token) => token.trim()).map((token) => token ? Number(token) : NaN)
}

export function ExperimentRunner({ onComplete }: { onComplete: (id: string) => void }) {
  const { executeExperiment, activeJob } = useWorkspace()
  const [mode, setMode] = useState<Mode>('ann_fixture')
  const [kind, setKind] = useState<ExperimentKind>('baselines')
  const [day, setDay] = useState<DayType>('Weekday')
  const [date, setDate] = useState('')
  const [seeds, setSeeds] = useState('42, 43')
  const [parameter, setParameter] = useState('aco.n_ants')
  const [levels, setLevels] = useState('3, 15')
  const [error, setError] = useState('')
  const mutation = useMutation({ mutationFn: executeExperiment, onSuccess: (result) => onComplete(result.experiment_id) })
  const needsDate = kind === 'prediction' || (kind === 'robustness' && isAnn(mode))
  const incompatible = kind === 'prediction' && !isAnn(mode)

  return <Panel title="Generate experiment" description="Execute a new bounded study on the local API and retain its report for this session.">
    <form className="stack" onSubmit={(event) => {
      event.preventDefault()
      setError('')
      const seedList = parseList(seeds)
      const levelList = parseList(levels)
      if (seedList.length > 12 || seedList.some((seed) => !Number.isInteger(seed) || seed < 0 || seed > 4294967295)
          || new Set(seedList).size !== seedList.length) {
        setError('Enter 1–12 unique integer seeds between 0 and 4,294,967,295.')
        return
      }
      if (kind === 'sensitivity' && (levelList.length > 5 || levelList.some((level) => !Number.isFinite(level))
          || new Set(levelList).size !== levelList.length)) {
        setError('Enter 1–5 unique numeric levels.')
        return
      }
      mutation.mutate({
        scenario: { mode, ...(isAnn(mode) && { day_type: day }), ...(mode !== 'fixture' && date && { reference_date: date }) },
        kind, seeds: seedList, ...(kind === 'sensitivity' && { parameter, levels: levelList }),
      })
    }}>
      <div className="form-grid">
        <Select label="Study" disabled={mutation.isPending} value={kind} onChange={(event) => setKind(event.target.value as ExperimentKind)}>
          {Object.entries(kindLabels).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </Select>
        <Select label="Execution mode" disabled={mutation.isPending} value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
          {Object.entries(modeLabels).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </Select>
        {isAnn(mode) && <Select label="Day type" disabled={mutation.isPending} value={day}
          onChange={(event) => setDay(event.target.value as DayType)}><option>Weekday</option><option>Weekend</option></Select>}
        {mode !== 'fixture' && <Input label={needsDate ? 'Reference date (required)' : 'Reference date (optional)'} type="date"
          required={needsDate} value={date} disabled={mutation.isPending} onChange={(event) => setDate(event.target.value)} />}
        <Input label="Paired seeds" value={seeds} required disabled={mutation.isPending} onChange={(event) => setSeeds(event.target.value)} />
        {kind === 'sensitivity' && <>
          <Select label="Parameter" value={parameter} disabled={mutation.isPending} onChange={(event) => setParameter(event.target.value)}>
            {parameters.map((key) => <option key={key}>{key}</option>)}
          </Select>
          <Input label="Levels" value={levels} required disabled={mutation.isPending} onChange={(event) => setLevels(event.target.value)} />
        </>}
      </div>
      {kind === 'robustness' && needsDate && <p className="prose-note">Forecast stress replays trips against a workbook date with the selected day type.</p>}
      {incompatible && <Notice tone="warn">Frozen forecast replay requires an ANN mode and a dated reference of the same day type.</Notice>}
      <p className="prose-note">Enter seeds and levels as comma-separated values. FastAPI enforces the schedule and benchmark budgets.</p>
      <div className="action-row"><Button type="submit" variant="primary" disabled={!!activeJob || incompatible}>Run experiment</Button></div>
      {error && <ErrorNotice error={new Error(error)} />}
      {mutation.isPending && <Loading>Executing paired trials and independent checks…</Loading>}
      {mutation.isError && <ErrorNotice error={mutation.error} />}
      {mutation.data && <p className="prose-note" role="status">Generated report <code>{mutation.data.experiment_id}</code>.</p>}
    </form>
  </Panel>
}

export function BenchmarkDetail({ item }: { item: RouteBenchmark }) {
  const [showTrace, setShowTrace] = useState(false)
  return <div className="stack">
    <p className="prose-note">Stops {item.stops.join(' · ') || 'none'} · Seed {item.seed} · {item.matrix_provenance.source}</p>
    <MetricStrip items={[
      { label: 'Exact tour', value: number(item.exact.distance_km, 3), unit: 'km' },
      { label: 'ACO gap', value: signed(item.aco_gap_km), unit: 'km', detail: item.aco_gap_pct == null ? 'Percentage unavailable' : `${signed(item.aco_gap_pct)}% against exact` },
      { label: 'Nearest Neighbor gap', value: signed(item.nearest_neighbor_gap_km), unit: 'km', detail: item.nearest_neighbor_gap_pct == null ? 'Percentage unavailable' : `${signed(item.nearest_neighbor_gap_pct)}% against exact` },
    ]} />
    <Table label="Exact and heuristic tours" columns={['Solver', 'Directed tour', 'Distance km', 'Gap km', 'Gap %']}
      rows={[
        ['Exhaustive oracle', item.exact.route.join(' → '), number(item.exact.distance_km, 3), '—', '—'],
        ['ACO', item.aco.route.join(' → '), number(item.aco.distance_km, 3), signed(item.aco_gap_km), signed(item.aco_gap_pct)],
        ['Nearest Neighbor', item.nearest_neighbor.route.join(' → '), number(item.nearest_neighbor.distance_km, 3),
          signed(item.nearest_neighbor_gap_km), signed(item.nearest_neighbor_gap_pct)],
      ]} />
    <details onToggle={(event) => setShowTrace(event.currentTarget.open)}><summary>Observed ACO best-distance trace</summary>
      {showTrace && <Trace label="Exact-benchmark ACO convergence" unit="km" values={item.aco_convergence_km} />}
    </details>
  </div>
}

function Trace({ label, unit, values }: { label: string; unit: string; values: number[] }) {
  return <Chart label={label} unit={unit} type="line" categories={values.map((_, index) => String(index + 1))}
    series={[{ name: 'Best observed', values }]} />
}

export function ExactRunner() {
  const { activeJob, runJob } = useWorkspace()
  const [mode, setMode] = useState<MatrixMode>('fixture')
  const [chosenStops, setStops] = useState<string[] | null>(null)
  const [seed, setSeed] = useState('42')
  const dataset = useQuery(datasetQuery(mode === 'fixture' ? 'fixture' : 'reference'))
  const areas = dataset.data?.areas ?? []
  const stops = chosenStops ?? areas.slice(0, mode === 'fixture' ? 2 : 3).map((area) => area.area_id)
  const benchmark = useMutation({
    mutationFn: (body: BenchmarkRequest) => runJob('Checking exact routing benchmark', () => api('POST /benchmarks/exact', { body })),
  })
  const applied = benchmark.variables
  const current = applied?.mode === mode && applied.seed === Number(seed) && applied.stops.join() === stops.join()

  return <Panel title="Exact routing oracle" description="Hold the stop set fixed and compare exhaustive permutations with the two routing heuristics.">
    <form className="stack" onSubmit={(event) => {
      event.preventDefault()
      benchmark.mutate({ mode, stops, seed: Number(seed) })
    }}>
      <div className="form-grid">
        <Select label="Distance matrix" value={mode} disabled={benchmark.isPending} onChange={(event) => {
          setMode(event.target.value as MatrixMode); setStops(null)
        }}>
          <option value="fixture">Directed fixture</option><option value="ann_fixture">Synthetic ring</option>
          <option value="reference">Verified GIS matrix</option>
        </Select>
        <Input label="Benchmark seed" type="number" min={0} max={4294967295} step={1} required value={seed}
          disabled={benchmark.isPending} onChange={(event) => setSeed(event.target.value)} />
      </div>
      {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
      <fieldset disabled={benchmark.isPending}><legend>Fixed stops</legend><div className="sets">
        {areas.map(({ area_id }) => <label className="check" key={area_id}><input type="checkbox" checked={stops.includes(area_id)}
          onChange={(event) => setStops(event.target.checked ? [...stops, area_id].sort() : stops.filter((id) => id !== area_id))} />{area_id}</label>)}
      </div></fieldset>
      <div className="action-row"><Button type="submit" disabled={!!activeJob || !stops.length || !dataset.data}>Compare tours</Button></div>
    </form>
    {benchmark.isPending && <Loading>Evaluating directed tours…</Loading>}
    {benchmark.isError && <ErrorNotice error={benchmark.error} />}
    {benchmark.data && !current && <Notice tone="warn">These results use the submitted benchmark inputs shown below.</Notice>}
    {benchmark.data && <div className="mt-3"><BenchmarkDetail item={benchmark.data} /></div>}
    <p className="prose-note mt-3">The Phase 3 asymmetric three-stop verification found a 5 km exact tour and 22 km for both heuristics at seed 42, a 17 km gap. The oracle tests trip ordering only.</p>
  </Panel>
}

const stages = [
  { icon: BrainCircuit, name: 'ANN · Estimate demand', detail: 'Use the workbook inputs and day type to estimate kilograms per area per day.' },
  { icon: GitBranch, name: 'GA · Assign areas', detail: 'Encode a vehicle index for each demand area. Search for a lower assignment score.' },
  { icon: Route, name: 'ACO · Order stops', detail: 'Search directed depot tours on each packed set of stops.' },
  { icon: ShieldCheck, name: 'Independent replay', detail: 'Check served mass, vehicle capacity and cumulative daily range.' },
]

export function PipelineStages() {
  return <ol className="architecture">{stages.map(({ icon: Icon, name, detail }) => <li key={name}>
    <Icon size={18} aria-hidden="true" /><strong>{name}</strong><small>{detail}</small>
  </li>)}</ol>
}

export function PlanTraces({ active, stage }: { active: RunSnapshot; stage?: 'ga' | 'aco' }) {
  const query = useQuery(planExplanationQuery(active.run.run_id))
  const evidence = query.data
  const { validation, plan } = active.run.result

  return <Panel title="Active run convergence" description={`Recorded execution evidence · Run ${active.run.run_id.slice(0, 8)}`}>
    {query.isPending && <Loading>Loading solver traces…</Loading>}
    {query.isError && <ErrorNotice error={query.error} retry={() => void query.refetch()} />}
    {evidence && <div className="stack">
      {stage !== 'aco' && <section className="stack">
        <h3 className="section-title">Assignment and GA fitness</h3>
        <p className="prose-note">For GA, each position in the chromosome corresponds to a positive-demand area in sorted ID order. Its value is the assigned truck index. Fitness combines estimated operating cost or a distance surrogate with penalties for estimated range excess and unassigned waste.</p>
        {!!evidence.ga_convergence.length && <Trace label="GA convergence by generation"
          unit={evidence.ga_objective === 'egp' ? 'penalized fitness score (cost-based)' : 'penalized fitness score (distance-based)'}
          values={evidence.ga_convergence} />}
        {!evidence.ga_convergence.length && <p className="prose-note">This run has no recorded GA generations.</p>}
        <Table label="Recorded truck allocation and scheduled outcomes" columns={['Truck', 'Assigned areas', 'Assigned kg', 'GA est. km', 'Scheduled km', 'GA est. EGP', 'Scheduled est. EGP', 'Unscheduled kg']}
          rows={evidence.assignment_diagnostics.map((row) => {
            const estimate = evidence.ga_truck_estimates.find((item) => item.truck_id === row.truck_id)
            const replay = validation.trucks.find((item) => item.truck_id === row.truck_id)
            return [<VehicleChip id={row.truck_id} />, row.areas.join(' · ') || '—', number(row.assigned_kg, 2),
              number(estimate?.estimated_distance_km, 2), number(row.scheduled_km, 2),
              number(estimate?.estimated_cost_egp, 2), number(replay?.estimated_cost_egp, 2), number(row.unscheduled_kg, 2)]
          })} />
        <p className="prose-note">Scheduled distance comes from independent replay. Scheduled cost applies workbook rates to those distances.</p>
      </section>}
      {stage !== 'ga' && <TripEvidence active={active} trips={plan.trips} />}
      {!!evidence.reasons?.length && <Disclosure title="Recorded planning issues"><Issues issues={evidence.reasons} /></Disclosure>}
      <p className="prose-note">{evidence.interpretation}</p>
    </div>}
  </Panel>
}

function TripEvidence({ active, trips }: { active: RunSnapshot; trips: RunSnapshot['run']['result']['plan']['trips'] }) {
  const { runJob, activeJob } = useWorkspace()
  const [selection, setSelection] = useState('')
  const trip = trips.find((item) => tripKey(item) === selection) ?? trips[0]
  const mode = runMode(active.run.result)
  const matrix = active.run.result.matrix_provenance
  const benchmark = useMutation({
    mutationFn: ({ body }: { key: string; body: BenchmarkRequest }) => runJob('Comparing fixed-stop tours', async () => {
      const comparison = await api('POST /benchmarks/exact', { body })
      if (comparison.matrix_provenance.source !== matrix.source || comparison.matrix_provenance.sha256 !== matrix.sha256) {
        throw new Error('The current benchmark matrix does not match the selected run provenance.')
      }
      return comparison
    }),
  })
  if (!trip) return <Empty title="No scheduled depot trips">There is no recorded trip search in this run.</Empty>
  const key = tripKey(trip)
  const current = benchmark.variables?.key === key
  const stops = [...new Set(trip.stops.map((stop) => stop.area_id))]
  return <section className="stack">
    <h3 className="section-title">Directed tour and ACO search</h3>
    <Select label="ACO trace by depot trip" value={key} onChange={(event) => setSelection(event.target.value)}>
      {trips.map((item) => <option key={tripKey(item)} value={tripKey(item)}>{item.truck_id} · Trip {item.index}</option>)}
    </Select>
    <p className="prose-note">{trip.aco
      ? `Recorded ACO · Seed ${trip.aco.seed} · ${trip.aco.iterations_run} iterations${trip.aco.stopped_early ? ' · stopped early' : ''}`
      : 'This trip has no recorded ACO trace.'} · Scheduled {number(trip.distance_km, 3)} km</p>
    {trip.aco && <Trace label="Recorded ACO best directed tour by iteration" unit="km" values={trip.aco.best_distance_by_iteration_km} />}
    <p className="scope-line"><strong>Scheduled order</strong>
      <span className="mono">{[trip.departure_depot, ...trip.stops.map((stop) => stop.area_id), trip.return_depot].join(' → ')}</span></p>
    <Disclosure title="Scheduled pickups and directed distances"><TripDetail trip={trip} /></Disclosure>
    <div className="action-row"><Button disabled={!stops.length || !!activeJob} onClick={() => benchmark.mutate({
      key, body: { mode: mode === 'ann' ? 'reference' : mode, stops, seed: trip.aco?.seed ?? active.run.result.seed,
        aco: active.request.scenario?.algorithms?.aco },
    })}>Compare this stop set with the exact oracle</Button></div>
    <p className="prose-note">A separate fixed-stop search compares ACO, Nearest Neighbor and the exhaustive directed oracle. Its scope is visit order.</p>
    {current && benchmark.isPending && <Loading>Solving the fixed-stop benchmark…</Loading>}
    {current && benchmark.isError && <ErrorNotice error={benchmark.error} />}
    {current && benchmark.data && <BenchmarkDetail item={benchmark.data} />}
  </section>
}

const optionalNumber = (value: string) => value.trim() === '' ? null : Number(value)
export function Environment({ active }: { active: RunSnapshot }) {
  const { baseline } = useWorkspace()
  const [fuel, setFuel] = useState('')
  const [price, setPrice] = useState('')
  const [emission, setEmission] = useState('')
  const [source, setSource] = useState('')
  const [compare, setCompare] = useState(false)
  const request: EnvironmentRequest = {
    factors: {
      provenance: source.trim(), liters_per_100_km: optionalNumber(fuel),
      egp_per_liter: optionalNumber(price), kg_co2_per_liter: optionalNumber(emission),
    },
    ...(compare && baseline && { baseline_run_id: baseline.run.run_id }),
  }
  const estimate = useMutation({
    mutationFn: (body: EnvironmentRequest) => api('POST /runs/{run_id}/environmental', { params: { run_id: active.run.run_id }, body }),
  })
  const data = estimate.data?.estimate
  return <Panel title="Environmental estimates" description={`Run ${active.run.run_id.slice(0, 8)} · direct operational estimates using independently validated distance`}>
    <form className="stack" onSubmit={(event) => { event.preventDefault(); estimate.mutate(request) }}>
      <div className="form-grid">
        <Input label="Fuel intensity (L/100 km)" type="number" min={0} max={1e5} step="any" value={fuel} onChange={(event) => setFuel(event.target.value)} />
        <Input label="Fuel price (EGP/L)" type="number" min={0} max={1e5} step="any" value={price} onChange={(event) => setPrice(event.target.value)} />
        <Input label="Direct CO₂ factor (kg/L)" type="number" min={0} max={1e5} step="any" value={emission} onChange={(event) => setEmission(event.target.value)} />
        <Input label="Source or assumption" maxLength={400} required value={source} onChange={(event) => setSource(event.target.value)} />
      </div>
      {baseline && baseline.run.run_id !== active.run.run_id && <label className="check">
        <input type="checkbox" checked={compare} onChange={(event) => setCompare(event.target.checked)} />
        Compare pinned run {baseline.run.run_id.slice(0, 8)}
      </label>}
      <p className="prose-note">Blank factors produce unavailable estimates. Comparison requires matching roads, fleet, demand and served quantities.</p>
      <div className="action-row"><Button type="submit" disabled={estimate.isPending || !active.run.result.validation.valid || !source.trim()}>Estimate operation</Button></div>
    </form>
    {estimate.isPending && <Loading>Estimating fuel and direct emissions…</Loading>}
    {estimate.isError && <ErrorNotice error={estimate.error} />}
    {data && <div className="stack mt-3">
      {JSON.stringify(estimate.variables) !== JSON.stringify(request) && <Notice tone="warn">Showing the previous estimate with the submitted factors below.</Notice>}
      <MetricStrip items={[
        { label: 'Validated distance', value: number(data.distance_km, 2), unit: 'km' },
        { label: 'Estimated fuel', value: number(data.fuel_liters, 2), unit: 'L' },
        { label: 'Estimated fuel cost', value: number(data.fuel_cost_egp, 2), unit: 'EGP' },
        { label: 'Direct operational CO₂', value: number(data.direct_co2_kg, 2), unit: 'kg' },
      ]} />
      <p className="prose-note"><strong>Submitted assumptions:</strong> {data.factors.provenance} · {number(data.factors.liters_per_100_km, 2)} L/100 km · {number(data.factors.egp_per_liter, 2)} EGP/L · {number(data.factors.kg_co2_per_liter, 3)} kg CO₂/L</p>
      {estimate.data?.comparison && <>
        <Pill>Current minus pinned {estimate.variables?.baseline_run_id?.slice(0, 8)}</Pill>
        <Table label="Environmental differences" columns={['Metric', 'Change']} rows={Object.entries(estimate.data.comparison)
          .map(([key, value]) => [humanize(key), signed(value)])} />
      </>}
    </div>}
  </Panel>
}
