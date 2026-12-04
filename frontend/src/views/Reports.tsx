import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowUpRight, BookOpen, Download, FileText, FolderOpen } from 'lucide-react'
import { archiveQuery, archiveUrl, archives, formats, methodology } from '../api/archive'
import type { ArchiveId, Format } from '../api/archive'
import { api, apiPath, ApiError } from '../api/client'
import type { Experiment } from '../api/schema.generated'
import { Button, ErrorNotice, Loading, MetricStrip, PageTitle, Panel, Pill } from '../components/ui'
import { experimentMode } from '../format'
import { useWorkspace } from '../workspace'

const formatLabels: Record<Format, string> = { json: 'JSON', csv: 'CSV', html: 'Printable HTML' }
const mime: Record<Format, string> = { json: 'application/json', csv: 'text/csv', html: 'text/html' }

async function downloadExperiment(id: string, format: Format) {
  const response = await fetch(apiPath('/experiments/{experiment_id}/report/{format}', { experiment_id: id, format }))
  if (!response.ok || !response.headers.get('content-type')?.includes(mime[format])) {
    throw new ApiError(response.status, response.status === 404 ? 'experiment_not_found' : 'report_unavailable',
      response.status === 404 ? 'FastAPI no longer retains this report. Generate a new experiment to export it.'
        : 'Could not download the report from FastAPI.')
  }
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `wasteflow-${id}.${format}`
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1_000)
}

function ReportMetrics({ result }: { result: Experiment }) {
  return <MetricStrip items={[
    { label: 'Trials', value: result.trials.length },
    { label: 'Variants', value: Object.keys(result.aggregates).length },
    { label: 'Fixed-trip checks', value: result.fixed_trip_benchmarks.length },
  ]} />
}

function GeneratedReport({ result }: { result: Experiment }) {
  const [expanded, expand] = useState(false)
  const download = useMutation({ mutationFn: (format: Format) => downloadExperiment(result.experiment_id, format) })
  const retrieve = useMutation({ mutationFn: () => api('GET /experiments/{experiment_id}', {
    params: { experiment_id: result.experiment_id },
  }) })
  return <article className="generated-report stack">
    <div className="scope-line">
      <div><h3>Experiment <code>{result.experiment_id}</code></h3><p>{experimentMode(result)}</p></div>
      <div className="action-row">
        {formats.map((format) => <Button key={format} disabled={download.isPending}
          aria-label={`Download ${formatLabels[format]} for ${result.experiment_id}`}
          onClick={() => download.mutate(format)}>{formatLabels[format]}</Button>)}
      </div>
    </div>
    <ReportMetrics result={result} />
    {download.isPending && <Loading>Preparing download…</Loading>}
    {download.isError && <ErrorNotice error={download.error} />}
    <div className="action-row">
      <Button variant="quiet" asChild><a href={`#/experiments?study=${result.experiment_id}`}>Inspect results <ArrowUpRight size={15} /></a></Button>
      <Button variant="quiet" onClick={() => { expand(!expanded); if (!expanded) retrieve.mutate() }}
        aria-expanded={expanded}>{expanded ? 'Hide configuration' : 'Load configuration'}</Button>
    </div>
    {expanded && <>
      {retrieve.isPending && <Loading>Loading experiment manifest…</Loading>}
      {retrieve.isError && <ErrorNotice error={retrieve.error} />}
      {retrieve.data && <pre>{JSON.stringify(retrieve.data.manifest, null, 2)}</pre>}
    </>}
  </article>
}

export default function Reports() {
  const { experiments } = useWorkspace()
  const [selected, setSelected] = useState<ArchiveId>(archives[0].id)
  const chosen = archives.find((item) => item.id === selected) ?? archives[0]
  const preview = useQuery(archiveQuery(chosen.id))
  return <>
    <PageTitle title="Reports" description="Browse experiment evidence, preview an archived report or download the reproducible record."
      action={<Button asChild><a href={methodology} download="WasteFlow-experiment-methodology.md"><BookOpen size={16} />Methodology</a></Button>} />
    <section className="report-library" aria-label="Phase 3 report archive">
      <div className="report-index">
        <div className="report-index-title"><FolderOpen size={18} /><h2 className="section-title">Phase 3 archive</h2></div>
        {archives.map((item) => <button key={item.id} type="button" aria-pressed={chosen.id === item.id} onClick={() => setSelected(item.id)}>
          <FileText size={17} aria-hidden="true" /><span><strong>{item.name}</strong><small>{item.sample}</small></span>
        </button>)}
      </div>
      <article className="report-preview">
        <div className="report-preview-cover dark-feature">
          <span className="eyebrow">Archived study · {chosen.sample}</span>
          <h2>{chosen.name}</h2>
          <p>{chosen.description}</p>
        </div>
        <div className="report-preview-body stack">
          {preview.isPending && <Loading>Reading the archived manifest…</Loading>}
          {preview.isError && <ErrorNotice error={preview.error} retry={() => void preview.refetch()} />}
          {preview.data && <>
            <ReportMetrics result={preview.data} />
            <div className="scope-line"><Pill>{experimentMode(preview.data)}</Pill><code>{preview.data.experiment_id}</code></div>
          </>}
          <div className="action-row">
            <Button variant="primary" asChild><a href={archiveUrl(chosen.id, 'html')} target="_blank" rel="noreferrer">Preview HTML <ArrowUpRight size={15} /></a></Button>
            <Button variant="quiet" asChild><a href={`#/experiments?study=${encodeURIComponent(chosen.id)}`}>Inspect study</a></Button>
          </div>
          <div className="action-row">{formats.map((format) => <Button asChild key={format}><a href={archiveUrl(chosen.id, format)}
            download={`wasteflow-${chosen.id.replace('/', '-') }.${format}`}
            aria-label={`Download ${formatLabels[format]} for ${chosen.name}`}><Download size={14} />{formatLabels[format]}</a></Button>)}</div>
        </div>
      </article>
    </section>
    <Panel className="panel-flat" title="Generated reports" description="FastAPI retains the four latest experiment results in process memory."
      action={<Button variant="quiet" asChild><a href="#/experiments">Experiment Laboratory <ArrowUpRight size={15} /></a></Button>}>
      {experiments.length ? <div className="stack">{experiments.map((result) => <GeneratedReport key={result.experiment_id} result={result} />)}</div>
        : <p className="prose-note">Completed studies from this session appear here with their trial summaries and exports.</p>}
    </Panel>
    <p className="prose-note">JSON manifests record source provenance, input hashes, settings, package versions and seeds. Printable HTML includes strategy totals, assumptions and trial evidence.</p>
  </>
}
