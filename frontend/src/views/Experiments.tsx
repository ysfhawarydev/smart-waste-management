import { lazy, Suspense, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, FlaskConical } from 'lucide-react'
import { archives, archiveQuery } from '../api/archive'
import type { ArchiveId } from '../api/archive'
import type { Experiment } from '../api/schema.generated'
import Chart from '../components/Chart'
import { Button, ChoiceStrip, Disclosure, Empty, ErrorNotice, Loading, MetricStrip, Notice, PageTitle, Panel, Pill, Select, Table } from '../components/ui'
import { experimentMode, humanize, number, signed, variantLabel } from '../format'
import { useWorkspace } from '../workspace'
import { BenchmarkDetail, Environment, ExactRunner, ExperimentRunner, PlanTraces } from './ExperimentTools'

const PairedScatter = lazy(() => import('../components/PairedScatter'))

const metrics = {
  distance_km: { label: 'Scheduled distance', unit: 'km' },
  planned_collected_kg: { label: 'Planned collection', unit: 'kg' },
  uncollected_kg: { label: 'Uncollected planning demand', unit: 'kg' },
  coverage_pct: { label: 'Planning coverage', unit: '%' },
  realized_collected_kg: { label: 'Reference demand served in replay', unit: 'kg' },
  realized_uncollected_kg: { label: 'Reference demand unserved in replay', unit: 'kg' },
  realized_coverage_pct: { label: 'Reference coverage in replay', unit: '%' },
  estimated_cost_egp: { label: 'Estimated workbook operating cost', unit: 'EGP' },
  trip_count: { label: 'Depot trips', unit: 'trips' },
  runtime_seconds: { label: 'Planning and replay duration', unit: 's' },
} as const

type Metric = keyof typeof metrics

function initialSelection() {
  const wanted = new URLSearchParams(window.location.hash.split('?')[1]).get('study')
  return wanted ?? archives[0].id
}

function Evidence({ result }: { result: Experiment }) {
  const [chosenMetric, setMetric] = useState<Metric | null>(null)
  const [benchmark, setBenchmark] = useState(0)
  const [plot, setPlot] = useState<'mean' | 'trials'>('mean')
  const variants = Object.keys(result.aggregates)
  const replay = variants.includes('ann_ga_aco')
  const hasReference = result.trials.some((row) => row.metrics.realized_collected_kg != null)
  const preferred = replay ? 'realized_uncollected_kg' : 'distance_km'
  const available = (Object.keys(metrics) as Metric[]).filter((id) => result.trials.some((row) => row.metrics[id] != null))
  const metric = chosenMetric && available.includes(chosenMetric) ? chosenMetric
    : available.includes(preferred) ? preferred : available[0] ?? preferred
  const { label, unit } = metrics[metric]
  const seeds = [...new Set(result.trials.map((row) => row.seed))].sort((a, b) => a - b)
  const trials = result.trials
  const exact = result.fixed_trip_benchmarks
  const status = trials.filter((row) => !row.valid).length
  const paired = Object.entries(result.paired_differences_from_baseline)
  const report = exact[benchmark]
  const strongestGap = exact.reduce<number | null>((highest, item) =>
    item.aco_gap_pct == null ? highest : Math.max(highest ?? item.aco_gap_pct, item.aco_gap_pct), null)
  const forecastUnserved = result.aggregates.ann_ga_aco?.realized_uncollected_kg?.mean

  return <>
    <section className="evidence-strip" aria-label="Selected study scope">
      <div className="scope-line"><div className="action-row">
        <Pill>{experimentMode(result)}</Pill><code>{result.experiment_id}</code>
      </div><Button variant="quiet" asChild><a href="#/reports">Report library <ArrowUpRight size={15} /></a></Button></div>
      <MetricStrip items={[
        { label: 'Trials', value: trials.length },
        { label: 'Variants', value: variants.length },
        { label: 'Invalid trials', value: status },
        exact.length ? { label: 'Largest sampled ACO gap', value: number(strongestGap, 2), unit: '%' }
          : { label: 'Paired seeds', value: seeds.length },
      ]} />
    </section>
    {forecastUnserved != null && forecastUnserved > 0 && <Notice tone="warn">
      The ANN plan left a mean {number(forecastUnserved, 2)} kg of dated synthetic reference demand unserved in frozen replay. Compare distance alongside served mass.
    </Notice>}
    {!!status && <Notice tone="warn">Invalid trials remain in the trial register. Aggregate statistics and rankings exclude them.</Notice>}
    <div className="experiment-analysis">
      <Panel title="Study comparison" description={plot === 'mean' ? 'Mean of valid trials by variant.' : 'Each point is a valid trial. Seeds align paired comparisons.'}>
        {available.length ? <div className="stack">
          <div className="analysis-controls">
            <ChoiceStrip label="Result visualization" value={plot} onChange={setPlot}
              options={[{ value: 'mean', label: 'Mean by variant' }, { value: 'trials', label: 'Paired trials' }]} />
            <Select label="Trial metric" value={metric} onChange={(event) => setMetric(event.target.value as Metric)}>
              {available.map((id) => <option key={id} value={id}>{metrics[id].label}</option>)}
            </Select>
          </div>
          {plot === 'mean' ? <Chart label={`Mean ${label.toLowerCase()} by variant`} unit={unit}
            categories={variants.map(variantLabel)} series={[{ name: label, values: variants.map((id) => result.aggregates[id]?.[metric]?.mean ?? null) }]} />
            : <Suspense fallback={<Loading>Opening paired trial chart…</Loading>}><PairedScatter label={`${label} by trial seed`} unit={unit} categories={seeds.map(String)}
              series={variants.map((variant) => ({ name: variantLabel(variant),
                values: seeds.map((seed) => trials.find((row) => row.seed === seed && row.variant === variant && row.valid)?.metrics[metric] ?? null),
              }))} /></Suspense>}
        </div> : <Empty title="No comparable observations">Review trial states and issues below.</Empty>}
      </Panel>
      <Panel title="Statistical summary" description={`${label} · ${unit}`}>
        <ul className="rank-list">{variants.map((id) => {
          const row = result.aggregates[id]?.[metric]
          return <li key={id}><span>{variantLabel(id)}</span><strong>{number(row?.mean, 2)} <small>{unit}</small></strong></li>
        })}</ul>
        <Disclosure title="Distribution statistics">
          <Table label="Metric distributions by variant" columns={['Variant', 'n', 'Mean', 'SD', 'Median', 'Min', 'Max']}
            rows={variants.map((id) => {
              const row = result.aggregates[id]?.[metric]
              return [variantLabel(id), row?.n ?? '—', number(row?.mean, 2), number(row?.sample_std, 2), number(row?.median, 2),
                number(row?.minimum, 2), number(row?.maximum, 2)]
            })} />
        </Disclosure>
        {paired.length > 0 && <Disclosure title={`Paired differences from nominal · ${unit}`}>
          <Table label="Paired differences from baseline" columns={['Variant', 'Paired n', 'Mean change', 'Min', 'Max']}
            rows={paired.map(([key, values]) => [variantLabel(key), values[metric]?.n ?? '—', signed(values[metric]?.mean),
              signed(values[metric]?.minimum), signed(values[metric]?.maximum)])} />
        </Disclosure>}
      </Panel>
    </div>
    <Panel className="panel-flat" title={replay ? 'Frozen reference replay' : 'Trial register'}
      description={replay ? 'Both arms replay against the same dated synthetic demand with routes and planned pickup caps held fixed.'
        : 'Every scheduled trial with its coverage, operational totals and plan state.'}>
      {result.ranking && <p className="prose-note mb-3">Ranking · {result.ranking.map(variantLabel).join(' / ')}</p>}
      <Disclosure title={`Inspect all ${trials.length} trials`}><Table label="Experiment trial register" columns={['Variant', 'Seed', 'State', 'Planned kg', 'Uncollected kg', 'Km',
        ...(hasReference ? ['Reference served kg', 'Reference unserved kg'] : []), 'Notes']}
        rows={trials.map((row) => [variantLabel(row.variant), row.seed,
          <Pill tone={!row.valid ? 'bad' : row.state === 'completed' ? 'good' : 'warn'}>{humanize(row.state)}</Pill>,
          number(row.metrics.planned_collected_kg, 2), number(row.metrics.uncollected_kg, 2),
          number(row.metrics.distance_km, 2), ...(hasReference ? [number(row.metrics.realized_collected_kg, 2),
            number(row.metrics.realized_uncollected_kg, 2)] : []), row.reason_codes.join(', ') || '—',
        ])} /></Disclosure>
    </Panel>
    {exact.length > 0 && <Panel title="Fixed-trip benchmark sample" description={`${exact.length} stop-set and seed comparisons. Scope is trip ordering on the experiment matrix.`}>
      <details><summary>All optimality gaps</summary>
        <Table label="Archived exact benchmark comparisons" columns={['Stops', 'Seed', 'Exact km', 'ACO km', 'ACO gap km', 'ACO gap %', 'NN gap %']}
          rows={exact.map((item) => [item.stops.join(' · '), item.seed, number(item.exact.distance_km, 3),
            number(item.aco.distance_km, 3), signed(item.aco_gap_km), signed(item.aco_gap_pct), signed(item.nearest_neighbor_gap_pct)])} />
      </details>
      <div className="stack mt-3">
        <Select label="Inspect fixed trip" value={benchmark} onChange={(event) => setBenchmark(Number(event.target.value))}>
          {exact.map((item, index) => <option key={index} value={index}>{item.stops.join(', ')} · seed {item.seed}</option>)}
        </Select>
        {report && <BenchmarkDetail item={report} />}
      </div>
    </Panel>}
    <Disclosure title="Experiment configuration and provenance"><pre>{JSON.stringify(result.manifest, null, 2)}</pre></Disclosure>
  </>
}

export default function Experiments() {
  const [selection, setSelection] = useState(initialSelection)
  const { active, experiments } = useWorkspace()
  const archive = archives.find((item) => item.id === selection)
  const saved = experiments.find((item) => item.experiment_id === selection)
  const chosen = archive?.id as ArchiveId | undefined
  const query = useQuery({ ...archiveQuery(chosen ?? archives[0].id), enabled: !!chosen })
  const result = chosen ? query.data : saved

  return <>
    <PageTitle title="Experiment Laboratory" description="Compare methods, inspect paired trials and examine the limits of each result." />
    <section className="study-navigation" aria-label="Evidence sets">
      <div className="study-navigation-heading"><FlaskConical size={18} /><h2 className="section-title">Study library</h2></div>
      <ChoiceStrip label="Archived study" value={selection} onChange={setSelection}
        options={archives.map((item) => ({ value: item.id, label: item.name }))} />
      {!!experiments.length && <Select label="Generated study" value={saved?.experiment_id ?? ''} onChange={(event) => {
        if (event.target.value) setSelection(event.target.value)
      }}>
        <option value="">Select a study</option>
        {experiments.map((item) => <option key={item.experiment_id} value={item.experiment_id}>{item.experiment_id} · {experimentMode(item)}</option>)}
      </Select>}
      {chosen && query.isPending && <Loading>Opening experiment evidence…</Loading>}
      {chosen && query.isError && <ErrorNotice error={query.error} retry={() => void query.refetch()} />}
      {!chosen && !saved && <Empty title="Report unavailable">Choose an archived report or generate a new experiment.</Empty>}
    </section>
    {result && <Evidence key={result.experiment_id} result={result} />}
    <section className="research-tools" aria-label="Research tools">
      <h2 className="section-title">Research tools</h2>
      <Disclosure title="Configure an experiment"><ExperimentRunner onComplete={setSelection} /></Disclosure>
      <Disclosure title="Run exact routing oracle"><ExactRunner /></Disclosure>
      {active ? <>
        <Disclosure title="Active run convergence" defer><PlanTraces key={active.run.run_id} active={active} /></Disclosure>
        <Disclosure title="Fuel and emissions estimates" defer><Environment key={active.run.run_id} active={active} /></Disclosure>
      </> : <p className="prose-note">Convergence and environmental estimates become available after a run in <a className="text-link" href="#/simulation">Simulation Lab</a>.</p>}
    </section>
  </>
}
