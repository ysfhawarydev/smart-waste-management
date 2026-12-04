import { useMutation, useQuery } from '@tanstack/react-query'
import { BrainCircuit, Database, MapPinned, RefreshCw, ShieldCheck, Unplug } from 'lucide-react'
import { api, datasetQuery, healthQuery } from '../api/client'
import { Button, Disclosure, ErrorNotice, Issues, Loading, MetricStrip, Notice, PageTitle, Panel, Pill, RunBanner, Table } from '../components/ui'
import { number } from '../format'
import { useWorkspace } from '../workspace'
import type { RunSnapshot } from '../workspace'

function IndependentCheck({ snapshot }: { snapshot: RunSnapshot }) {
  const { run } = snapshot
  const validate = useMutation({
    mutationFn: () => api('POST /runs/{run_id}/validate', { params: { run_id: run.run_id } }),
  })
  const report = validate.data ?? run.result.validation
  return <Panel title="Independent plan replay" description="Mass conservation, capacity and cumulative vehicle range against the original run snapshot.">
    <div className="stack">
      <RunBanner snapshot={snapshot} />
      <div className="action-row">
        <Pill tone={report.valid ? 'good' : 'bad'}>{report.valid ? 'Valid schedule replay' : 'Invalid schedule replay'}</Pill>
        <Pill tone={report.feasible ? 'good' : 'warn'}>{report.feasible ? 'Complete and feasible' : 'Feasibility criteria unmet'}</Pill>
        <span className="small muted">{validate.data ? 'Fresh replay' : 'Stored validation at execution'}</span>
      </div>
      <MetricStrip items={[
        { label: 'Uncollected demand', value: number(report.uncollected_kg, 2), unit: 'kg' },
        { label: 'Coverage', value: number(report.coverage_pct, 2), unit: '%' },
        { label: 'Payload violations', value: report.capacity_violations },
        { label: 'Range violations', value: report.range_violations },
      ]} />
      <Issues issues={report.issues} />
      <div className="action-row"><Button onClick={() => validate.mutate()} disabled={validate.isPending}>
        <ShieldCheck size={15} aria-hidden="true" />Run independent replay
      </Button></div>
      {validate.isPending && <Loading>Replaying stored trips…</Loading>}
      {validate.isError && <ErrorNotice error={validate.error} />}
    </div>
  </Panel>
}

export default function Validation() {
  const { active } = useWorkspace()
  const health = useQuery(healthQuery)
  const dataset = useQuery(datasetQuery())
  const readiness = health.data
  const entries = readiness ? [
    { title: 'Workbook integrity', icon: Database, status: readiness.dataset, label: readiness.dataset.ready ? 'Readable' : 'Unavailable' },
    { title: 'ANN model', icon: BrainCircuit, status: readiness.ann, label: !readiness.ann.ready ? 'Unavailable' : readiness.ann_model_loaded ? 'Loaded' : 'Ready to load' },
    { title: 'Directed GIS matrix', icon: MapPinned, status: readiness.gis,
      label: readiness.gis.ready ? 'Contract passed' : readiness.gis.code === 'gis_manifest_missing' ? 'Handoff pending' : 'Unavailable' },
    { title: 'GIS geometry', icon: MapPinned, status: readiness.geometry, label: readiness.geometry.ready ? 'Available' : 'Unavailable' },
  ] : []

  return <>
    <PageTitle title="System Validation" description="Inspect input integrity, service readiness and independent feasibility evidence."
      action={<Button onClick={() => { void health.refetch(); void dataset.refetch() }}
        disabled={health.isFetching || dataset.isFetching}><RefreshCw size={15} aria-hidden="true" />Refresh readiness</Button>} />
    <section className="health-header dark-feature" aria-label="API connectivity">
      <div className="health-identity"><Unplug size={21} aria-hidden="true" />
        <div><h2>{health.isError ? 'API unavailable' : health.isPending ? 'Checking API' : 'API connected'}</h2>
          <p>{health.isError ? 'The health request could not be completed.' : readiness
            ? `FastAPI responded at ${new Date(health.dataUpdatedAt).toLocaleTimeString()}.`
            : 'Waiting for the local health response.'}</p></div>
      </div>
      {readiness && !health.isError && <span>{readiness.gis.ready ? 'GIS matrix available' : 'Verified GIS matrix pending'}</span>}
    </section>
    {health.isError && <ErrorNotice error={health.error} retry={() => void health.refetch()} />}
    {readiness && <div className="stack">
      {health.isError && <Notice tone="warn">Showing the last successful readiness response.</Notice>}
      <section className="readiness-list" aria-label="Dependency readiness">
        {entries.map(({ title, icon: Icon, status, label }) => <article key={title}>
          <span className="readiness-icon"><Icon size={19} aria-hidden="true" /></span>
          <div><h3>{title}</h3><p>{status.message}</p></div>
          <Pill tone={status.ready ? 'good' : 'warn'}>{label}</Pill>
        </article>)}
      </section>
      <div className="action-row">
        <Pill tone={readiness.ann_run_ready ? 'good' : 'warn'}>ANN with GIS · {readiness.ann_run_ready ? 'ready' : 'blocked'}</Pill>
        <Pill tone={readiness.reference_run_ready ? 'good' : 'warn'}>Reference with GIS · {readiness.reference_run_ready ? 'ready' : 'blocked'}</Pill>
        <Pill tone={readiness.fixture_run_ready ? 'good' : 'warn'}>Directed fixture · {readiness.fixture_run_ready ? 'ready' : 'blocked'}</Pill>
      </div>
      <Disclosure title="API diagnostics">
        <Table label="API diagnostic codes" columns={['Subsystem', 'Code']} rows={entries.map((entry) => [
          entry.title, <code>{entry.status.code}</code>,
        ])} />
        <p className="prose-note">Aggregate health response · <code>{readiness.state}</code></p>
      </Disclosure>
    </div>}
    <Panel title="Workbook integrity" description="Validated workbook inputs and open provenance discrepancies.">
      {dataset.isPending && <Loading>Loading dataset integrity evidence…</Loading>}
      {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
      {dataset.data && <div className="stack">
        <MetricStrip items={[
          { label: 'Study areas', value: dataset.data.areas.length },
          { label: 'Demand records', value: number(dataset.data.historical_records, 0) },
          { label: 'Recorded data issues', value: dataset.data.issues.length },
        ]} />
        <Issues issues={dataset.data.issues} />
        <Disclosure title="Workbook provenance and area register">
          <dl className="key-value mb-3">
            <dt>Source</dt><dd>{dataset.data.provenance.source}</dd>
            <dt>SHA-256</dt><dd><code>{dataset.data.provenance.sha256 ?? 'Unavailable'}</code></dd>
            <dt>History status</dt><dd>{dataset.data.historical_data_statuses.join(', ')}</dd>
          </dl>
          <Table label="Workbook area integrity" columns={['Area', 'Population', 'Area km²', 'Baseline kg/day', 'Provenance']}
            rows={dataset.data.areas.map((area) => [area.area_id, number(area.population, 0), number(area.area_km2, 3),
              number(area.reference_kg_per_day, 2), `${area.data_status} · ${area.source_reference}`])} />
        </Disclosure>
      </div>}
    </Panel>
    {active ? <IndependentCheck key={active.run.run_id} snapshot={active} /> : <Panel title="Independent plan replay"
      className="panel-flat" action={<Button asChild><a href="#/simulation">Open Simulation Lab</a></Button>}>
      <p className="prose-note">A completed request is needed to check its conservation, trip payload and daily range.</p>
    </Panel>}
    <Disclosure title="Recorded verification evidence">
      <Table label="Recorded verification evidence" columns={['Check', 'Verified evidence', 'Scope or limitation']} rows={[
        ['WasteFlow backend · Phase 6', '54 passed · 2 skipped · 0 failed', 'The two skipped scenarios require the verified directed GIS matrix.'],
        ['Original ACO cases · Phase 6', '14 passed · 1 collection error', 'Two real-matrix cases could not collect because the legacy run_pipeline module is absent.'],
        ['ANN runtime', '16 original-callable comparisons completed', 'The training targets were synthetic. Independent accuracy evidence is unavailable.'],
        ['Real route evidence', 'GIS handoff pending', 'Verified road geometry and a real-network schedule require the Person 2 handoff.'],
      ]} />
    </Disclosure>
  </>
}
