import { useState } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { BrainCircuit, ChartNoAxesCombined } from 'lucide-react'
import { api, datasetQuery } from '../api/client'
import { AnnEvidence } from '../components/AnnEvidence'
import { PipelineStages, PlanTraces } from './ExperimentTools'
import Chart from '../components/Chart'
import { Button, ChoiceStrip, Disclosure, ErrorNotice, Loading, MetricStrip, Notice, PageTitle, Panel, Pill, Select, Table } from '../components/ui'
import { humanize, number, tonnes } from '../format'
import type { DayType } from '../format'
import { useWorkspace } from '../workspace'

const dayTypes: DayType[] = ['Weekday', 'Weekend']
type DayFilter = DayType | 'Both'
type HistoryWindow = 'all' | '30'

export default function Intelligence() {
  const { activeJob, active } = useWorkspace()
  const [selectedArea, setArea] = useState('')
  const [filter, setFilter] = useState<DayFilter>('Both')
  const [windowSize, setWindowSize] = useState<HistoryWindow>('all')
  const dataset = useQuery(datasetQuery())
  const areas = dataset.data?.areas ?? []
  const predictions = useQueries({ queries: dayTypes.map((day_type) => ({
    queryKey: ['prediction', day_type],
    queryFn: ({ signal }: { signal: AbortSignal }) => api('POST /predictions', { body: { day_type }, signal }),
    staleTime: 300_000,
  })) })
  const areaIds = [...new Set([...areas.map((area) => area.area_id),
    ...predictions.flatMap((query) => query.data?.values.map((value) => value.area_id) ?? [])])].sort()
  const areaId = areaIds.includes(selectedArea) ? selectedArea : areaIds[0]
  const area = areas.find((item) => item.area_id === areaId)
  const evaluation = useQuery({
    queryKey: ['ann', 'evaluation'],
    queryFn: ({ signal }) => api('GET /ann/evaluation', { signal }),
    enabled: !activeJob,
    staleTime: 300_000,
  })
  const history = useQuery({
    queryKey: ['history', areaId],
    queryFn: ({ signal }) => api('GET /dataset/history', { query: { area_id: areaId! }, signal }),
    enabled: !!area,
    staleTime: 300_000,
  })
  const kg = (index: number, id: string) => predictions[index].data?.values.find((value) => value.area_id === id)?.waste_kg ?? null
  const historyRows = windowSize === '30' ? history.data?.slice(-30) : history.data
  const model = predictions.find((query) => query.data)?.data?.provenance

  return <>
    <PageTitle title="Waste Intelligence" description="Explore day-type forecasts, observed model responses and synthetic demand history."
      action={<Pill tone="good"><BrainCircuit size={14} /> ANN inference</Pill>} />
    <div className="forecast-workspace">
      <Panel title="Demand forecast by area" description="Actual estimates from the configured ANN. Training targets were synthetic."
        action={<ChartNoAxesCombined size={19} aria-hidden="true" />}>
        <ChoiceStrip<DayFilter> label="Forecast series" value={filter} onChange={setFilter}
          options={[{ value: 'Both', label: 'Compare days' }, ...dayTypes.map((value) => ({ value, label: value }))]} />
        {predictions.map((query, index) => <div key={dayTypes[index]}>
          {query.isPending && <Loading>Computing {dayTypes[index].toLowerCase()} forecast…</Loading>}
          {query.isError && <><p className="small">{dayTypes[index]} forecast</p><ErrorNotice error={query.error} retry={() => void query.refetch()} /></>}
        </div>)}
        {predictions.some((query) => query.data) && <>
          <Chart label="Day-type ANN estimates by area" unit="t/day" categories={areaIds} onSelect={setArea}
            series={dayTypes.flatMap((name, index) => filter !== 'Both' && filter !== name ? [] : [{
              name, color: index ? '--chart-b' : '--chart-a',
              values: areaIds.map((id) => { const value = kg(index, id); return value == null ? null : value / 1000 }),
            }])} />
          <Disclosure title="Forecast evidence and workbook baseline">
            <Table label="ANN forecasts and workbook baseline" columns={['Area', 'Weekday kg/day', 'Weekend kg/day', 'Workbook baseline kg/day']}
              rows={areaIds.map((id) => [id, number(kg(0, id), 2), number(kg(1, id), 2),
                number(areas.find((entry) => entry.area_id === id)?.reference_kg_per_day, 2)])} />
            {model?.sha256 && <p className="prose-note mt-2">Model artifact <code>{model.sha256}</code></p>}
          </Disclosure>
        </>}
      </Panel>
      <aside className="forecast-inspector dark-feature">
        <span className="eyebrow">Area profile</span>
        <h2>{areaId ? `${areaId}${area ? ` · ${area.name}` : ''}` : 'Collection area'}</h2>
        {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
        {!!areaIds.length && <Select label="Collection area" value={areaId} onChange={(event) => setArea(event.target.value)}>
          {areaIds.map((id) => <option key={id}>{id}</option>)}
        </Select>}
        {areaId && <MetricStrip items={dayTypes.map((name, index) => ({
          label: `${name} forecast`, value: tonnes(kg(index, areaId)), unit: 't/day',
        }))} />}
        {area && <dl className="key-value">
          <dt>Population</dt><dd>{number(area.population, 0)}</dd>
          <dt>Extent</dt><dd>{number(area.area_km2, 3)} km²</dd>
          <dt>Source status</dt><dd>{area.data_status}</dd>
        </dl>}
      </aside>
    </div>

    <div className="split split-equal">
      <Panel title={areaId ? `Demand history · ${areaId}` : 'Demand history'} description="Daily synthetic workbook observations">
        <ChoiceStrip<HistoryWindow> label="Historical window" value={windowSize} onChange={setWindowSize}
          options={[{ value: 'all', label: 'Full series' }, { value: '30', label: 'Latest 30 records' }]} />
        {area && history.isPending && <Loading>Loading area history…</Loading>}
        {history.isError && <ErrorNotice error={history.error} retry={() => void history.refetch()} />}
        {historyRows && <Chart label={`Synthetic history for ${areaId}`} unit="kg/day" type="line"
          categories={historyRows.map((row) => row.date)} series={[{ name: 'Workbook demand', values: historyRows.map((row) => row.waste_kg) }]} />}
        {history.data && <p className="prose-note">Source status · {[...new Set(history.data.map((row) => row.data_status))].join(', ') || 'No records'}</p>}
        {dataset.data?.first_date && <p className="prose-note">Workbook coverage · {number(dataset.data.historical_records, 0)} records · {dataset.data.first_date} – {dataset.data.last_date}</p>}
      </Panel>
      <AnnEvidence areaId={area?.area_id} />
    </div>
    <Panel title="How the planning pipeline works" description="Conceptual illustration · overview of each algorithm’s role.">
      <PipelineStages />
    </Panel>
    {active ? <Disclosure title="Recorded assignment and routing evidence" defer>
      <PlanTraces key={active.run.run_id} active={active} />
    </Disclosure> : <div className="action-row"><Button asChild><a href="#/simulation">Run a scenario to inspect solver evidence</a></Button></div>}
    <Panel title="Independent model evaluation" className="panel-flat">
      {evaluation.isError && <ErrorNotice error={evaluation.error} retry={() => void evaluation.refetch()} />}
      {evaluation.isPending && <Loading>{activeJob ? 'Waiting for the active API job…' : 'Checking evaluation evidence…'}</Loading>}
      {evaluation.data?.state === 'unavailable' && <Notice tone="warn">
        <strong>Independent evaluation unavailable.</strong> {evaluation.data.reason}
      </Notice>}
      {evaluation.data?.state === 'evaluated' && <>
        <p className="prose-note">{evaluation.data.source} · {evaluation.data.data_status} · {evaluation.data.test_rows} test records. {evaluation.data.limitation}</p>
        <Table label="Independent evaluation metrics" columns={['Model', 'MAE kg', 'RMSE kg']}
          rows={Object.entries(evaluation.data.metrics).map(([key, score]) => [humanize(key), number(score.mae_kg, 2), number(score.rmse_kg, 2)])} />
      </>}
    </Panel>
  </>
}
