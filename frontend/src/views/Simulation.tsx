import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Bookmark, Play, RotateCcw, SlidersHorizontal, Truck as TruckIcon } from 'lucide-react'
import { datasetQuery, fleetQuery, healthQuery } from '../api/client'
import type { ScenarioRequest, Truck, ValidationReport } from '../api/schema.generated'
import { VehicleChip } from '../components/Network'
import {
  Button, Disclosure, Empty, ErrorNotice, Input, Issues, Loading, MetricStrip, Notice, PageTitle, Panel, Pill, RunBanner, Select, Table,
} from '../components/ui'
import { isAnn, isFixture, modeLabels, number, runState, signed, tonnes } from '../format'
import type { DayType, Mode } from '../format'
import { buildScenario, comparable, makeDraft } from '../scenario'
import type { ScenarioDraft } from '../scenario'
import { useWorkspace } from '../workspace'
import type { RunSnapshot } from '../workspace'

const comparisonMetrics: { key: keyof ValidationReport; title: string }[] = [
  { key: 'planning_demand_kg', title: 'Planning demand (kg)' },
  { key: 'planned_collected_kg', title: 'Planned collection (kg)' },
  { key: 'uncollected_kg', title: 'Uncollected (kg)' },
  { key: 'coverage_pct', title: 'Coverage (%)' },
  { key: 'distance_km', title: 'Scheduled distance (km)' },
  { key: 'trip_count', title: 'Depot trips' },
  { key: 'estimated_cost_egp', title: 'Operating cost estimate (EGP)' },
]

function Comparison({ active, baseline }: { active: RunSnapshot; baseline: RunSnapshot | null }) {
  if (!baseline) return <Empty title="No comparison baseline">Pin a run, adjust the scenario inputs and execute a second run to compare their outcomes.</Empty>
  const a = active.run.result
  const b = baseline.run.result
  const same = active.run.run_id === baseline.run.run_id
  if (same) return <p className="prose-note">Run <code>{baseline.run.run_id.slice(0, 8)}</code> is pinned. Execute a second scenario to see the differences.</p>
  if (!comparable(active, baseline)) return <Notice tone="warn">
    The pinned run uses a different execution mode or input source. Pin a run with matching road and demand provenance to compare.
  </Notice>
  if (!a.validation.valid || !b.validation.valid) return <Notice tone="warn">
    Both snapshots need a valid independent replay before comparing their metrics.
  </Notice>
  const scenarioLabel = (result: typeof a) => [
    result.demand.day_type, result.demand.reference_date, `seed ${result.seed}`,
  ].filter(Boolean).join(' · ')
  return <div className="stack">
    <p className="prose-note">Deltas are current minus pinned. Changes in demand, constraints and seed can all affect the outcome.</p>
    <Table label="Scenario comparison"
      columns={['Metric', `Pinned · ${baseline.run.run_id.slice(0, 8)}`, `Current · ${active.run.run_id.slice(0, 8)}`, 'Change']}
      rows={[
        ['Scenario', scenarioLabel(b), scenarioLabel(a), '—'],
        ['Plan state', runState(b.state), runState(a.state), '—'],
        ...comparisonMetrics.map(({ key, title }) => {
          const first = b.validation[key]
          const second = a.validation[key]
          const x = typeof first === 'number' ? first : null
          const y = typeof second === 'number' ? second : null
          return [title, number(x, 2), number(y, 2), signed(y != null && x != null ? y - x : null)]
        }),
      ]} />
  </div>
}

function DemandControl({ label, value, disabled, onChange }: {
  label: string; value: string; disabled: boolean; onChange: (value: string) => void
}) {
  return <div className="demand-control">
    <label><span>{label}</span><input type="range" min={0} max={5} step=".05" disabled={disabled}
      value={Math.max(0, Math.min(5, Number(value) || 0))} onChange={(event) => onChange(event.target.value)} /></label>
    <Input label={`${label} (exact)`} type="number" min={0} max={5} step="any" value={value} disabled={disabled} required
      onChange={(event) => onChange(event.target.value)} />
  </div>
}

export default function Simulation() {
  const { active, baseline, pinBaseline, executeScenario, activeJob } = useWorkspace()
  const [draft, setDraft] = useState(() => makeDraft(active))
  const metadataMode = draft.mode === 'fixture' ? 'fixture' : 'reference'
  const dataset = useQuery(datasetQuery(metadataMode))
  const fleet = useQuery(fleetQuery(metadataMode))
  const health = useQuery(healthQuery)
  const run = useMutation({ mutationFn: ({ request, fleet }: { request: ScenarioRequest; fleet: Truck[] }) => executeScenario(request, fleet) })
  const inputsReady = !!dataset.data && !!fleet.data && !dataset.isError && !fleet.isError
  const prepared = buildScenario(draft, dataset.data?.areas ?? [], fleet.data?.trucks ?? [])
  const dirty = !!active && JSON.stringify(active.request) !== JSON.stringify(prepared.request)
  const gisUnavailable = !isFixture(draft.mode) && health.data && !health.data.gis.ready
  const annUnavailable = isAnn(draft.mode) && health.data && !health.data.ann.ready
  const disabled = !inputsReady || !!activeJob || !!gisUnavailable || !!annUnavailable
  const result = active?.run.result
  const replay = result?.validation
  const [selectedTruck, setSelectedTruck] = useState('')
  const [vehicleError, setVehicleError] = useState('')
  const tunedTruck = fleet.data?.trucks.find((truck) => truck.truck_id === selectedTruck) ?? fleet.data?.trucks[0]
  const tuning = tunedTruck && draft.trucks[tunedTruck.truck_id]
  const areaCount = prepared.request.scenario?.areas?.length ?? 0

  function changeMode(mode: Mode) {
    setDraft((previous) => ({ ...previous, mode, areas: {}, trucks: {}, date: '' }))
    setSelectedTruck('')
    setVehicleError('')
    run.reset()
  }

  function updateTruck(truckId: string, patch: ScenarioDraft['trucks'][string]) {
    setDraft((previous) => ({ ...previous,
      trucks: { ...previous.trucks, [truckId]: { ...previous.trucks[truckId], ...patch } },
    }))
    setVehicleError('')
  }

  return <>
    <PageTitle title="Simulation Lab" description="Shape demand, adjust the fleet and compare independently checked schedules."
      action={<Button onClick={() => { setDraft(makeDraft(null)); setSelectedTruck(''); setVehicleError(''); run.reset() }} disabled={run.isPending}>
        <RotateCcw size={15} aria-hidden="true" />Reset draft
      </Button>} />
    <div className="scenario-workspace">
      <form className="scenario-builder" onSubmit={(event) => {
        event.preventDefault()
        const invalid = prepared.request.scenario?.trucks?.find(({ capacity_kg, max_range_km }) =>
          (capacity_kg != null && (!Number.isFinite(capacity_kg) || capacity_kg < .000001 || capacity_kg > 1e7)) ||
          (max_range_km != null && (!Number.isFinite(max_range_km) || max_range_km < 0 || max_range_km > 1e5)))
        if (invalid) {
          setSelectedTruck(invalid.truck_id)
          setVehicleError(`Review payload and range for ${invalid.truck_id} before executing.`)
          return
        }
        if (!disabled) run.mutate(prepared)
      }}
        onInvalid={(event) => {
          if (event.target instanceof HTMLElement) {
            const disclosure = event.target.closest('details')
            if (disclosure) disclosure.open = true
          }
        }}>
        <section className="scenario-section">
          <h2><SlidersHorizontal size={18} />Scenario basis</h2>
          <div className="form-grid">
            <Select label="Execution mode" value={draft.mode} onChange={(event) => changeMode(event.target.value as Mode)} disabled={run.isPending}>
              {Object.entries(modeLabels).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
            </Select>
            {isAnn(draft.mode) && <Select label="Day type" value={draft.day} disabled={run.isPending}
              onChange={(event) => setDraft({ ...draft, day: event.target.value as DayType })}>
              <option>Weekday</option><option>Weekend</option>
            </Select>}
            {draft.mode === 'reference' && <Input label="Reference date (optional)" type="date" min={dataset.data?.first_date ?? undefined}
              max={dataset.data?.last_date ?? undefined} value={draft.date} disabled={run.isPending}
              onChange={(event) => setDraft({ ...draft, date: event.target.value })} />}
          </div>
          {draft.mode === 'ann_fixture' && <p className="prose-note">Actual ANN inference · synthetic directed ring · workbook fleet</p>}
          {draft.mode === 'fixture' && <p className="prose-note">Hand-calculated synthetic fixture · two collection areas and one truck</p>}
          {draft.mode === 'reference' && <p className="prose-note">Blank date uses the workbook baseline. A date selects synthetic historical demand for that day.</p>}
          {gisUnavailable && <Notice tone="warn">{health.data?.gis.message}</Notice>}
          {annUnavailable && <Notice tone="warn">{health.data?.ann.message}</Notice>}
        </section>
        <section className="scenario-section">
          <h2>Demand profile</h2>
          <div className="preset-row" role="group" aria-label="Demand presets">
            {[{ label: 'Nominal ×1', scale: '1' }, { label: 'Surge ×1.25', scale: '1.25' }, { label: 'Lower ×0.8', scale: '.8' }].map(({ label, scale }) =>
              <button key={scale} type="button" disabled={run.isPending} aria-pressed={Number(draft.scale) === Number(scale)}
                onClick={() => setDraft({ ...draft, scale })}>{label}</button>)}
          </div>
          <DemandControl label="Global demand multiplier" value={draft.scale} disabled={run.isPending}
            onChange={(scale) => setDraft({ ...draft, scale })} />
          {inputsReady && <Disclosure title={`Area overrides${areaCount ? ` · ${areaCount} adjusted` : ''}`}>
            <p className="prose-note mb-2">Area factors apply on top of the global demand multiplier.</p>
            <div className="area-tuning">
              {dataset.data?.areas.map((area) => <DemandControl key={area.area_id} label={`${area.area_id} multiplier`}
                value={draft.areas[area.area_id] ?? '1'} disabled={run.isPending}
                onChange={(value) => setDraft({ ...draft, areas: { ...draft.areas, [area.area_id]: value } })} />)}
            </div>
          </Disclosure>}
        </section>
        {inputsReady && <section className="scenario-section">
          <h2><TruckIcon size={18} />Fleet dispatch</h2>
          <div className="dispatch-list">
            {fleet.data?.trucks.map((truck) => {
              const available = draft.trucks[truck.truck_id]?.active ?? truck.active
              return <label className="dispatch-switch" key={truck.truck_id}>
                <VehicleChip id={truck.truck_id} /><span>{available ? 'Available' : 'Out of service'}</span>
                <input type="checkbox" role="switch" aria-label={`${truck.truck_id} available`} checked={available}
                  disabled={run.isPending} onChange={(event) => updateTruck(truck.truck_id, { active: event.target.checked })} />
              </label>
            })}
          </div>
          {tunedTruck && <Disclosure title="Vehicle payload and range">
            <div className="form-grid">
              <Select label="Vehicle to adjust" value={tunedTruck.truck_id} disabled={run.isPending}
                onChange={(event) => setSelectedTruck(event.target.value)}>
                {fleet.data?.trucks.map((truck) => <option key={truck.truck_id}>{truck.truck_id}</option>)}
              </Select>
              <Input label={`${tunedTruck.truck_id} payload (kg/trip)`} type="number" min={.000001} max={1e7} step="any"
                required disabled={run.isPending} value={tuning?.capacity ?? tunedTruck.capacity_kg}
                onChange={(event) => updateTruck(tunedTruck.truck_id, { capacity: event.target.value })} />
              <Input label={`${tunedTruck.truck_id} range (km/day)`} type="number" min={0} max={1e5} step="any"
                required disabled={run.isPending} value={tuning?.range ?? tunedTruck.max_range_km}
                onChange={(event) => updateTruck(tunedTruck.truck_id, { range: event.target.value })} />
            </div>
          </Disclosure>}
        </section>}
        <section className="scenario-section">
          <Disclosure title="Advanced settings">
            <Input label="Random seed" type="number" min={0} max={4294967295} step={1} value={draft.seed} required disabled={run.isPending}
              onChange={(event) => setDraft({ ...draft, seed: event.target.value })} />
          </Disclosure>
          {dataset.isError && <ErrorNotice error={dataset.error} retry={() => void dataset.refetch()} />}
          {fleet.isError && <ErrorNotice error={fleet.error} retry={() => void fleet.refetch()} />}
          {(dataset.isPending || fleet.isPending) && <Loading>Loading scenario inputs…</Loading>}
        </section>
        <div className="scenario-submit">
          <div><strong>{modeLabels[draft.mode]}</strong><small>
            {[isAnn(draft.mode) ? draft.day : draft.date, `×${draft.scale || '—'} demand`,
              `${prepared.fleet.filter((truck) => truck.active).length} available`, `seed ${draft.seed || '—'}`].filter(Boolean).join(' · ')}
          </small></div>
          <Button variant="primary" type="submit" disabled={disabled}>
            <Play size={16} aria-hidden="true" />{run.isPending ? 'Executing scenario…' : 'Execute scenario'}
          </Button>
        </div>
        {vehicleError && <Notice tone="error">{vehicleError}</Notice>}
        {run.isError && <ErrorNotice error={run.error} />}
      </form>
      <div className="scenario-outcome stack">
        <Panel title={active ? 'Run outcome' : 'Configuration summary'} description={active ? 'Independently replayed planning result' : 'Review the inputs before dispatching a scenario.'}>
          {run.isPending && <Loading>FastAPI is planning and independently replaying the schedule…</Loading>}
          {!active && !run.isPending && <div className="stack">
            <dl className="key-value">
              <dt>Execution mode</dt><dd>{modeLabels[draft.mode]}</dd>
              <dt>Demand factor</dt><dd>×{draft.scale || '—'}</dd>
              <dt>Area overrides</dt><dd>{areaCount}</dd>
              <dt>Vehicle overrides</dt><dd>{prepared.request.scenario?.trucks?.length ?? 0}</dd>
              <dt>Seed</dt><dd>{draft.seed || '—'}</dd>
            </dl>
            <p className="prose-note">The run will return coverage, scheduled distance and load and range checks.</p>
          </div>}
          {active && replay && result && <div className="stack">
            {(dirty || run.isPending || run.isError) && <Notice tone="warn">
              Showing the previous run snapshot. {run.isPending ? 'The new request is running.' : 'The current draft has no new result.'}
            </Notice>}
            <RunBanner snapshot={active} />
            <MetricStrip items={[
              { label: 'Collected', value: tonnes(replay.planned_collected_kg), unit: 't' },
              { label: 'Uncollected', value: tonnes(replay.uncollected_kg), unit: 't' },
              { label: 'Distance', value: number(replay.distance_km, 2), unit: 'km' },
              { label: 'Coverage', value: number(replay.coverage_pct, 2), unit: '%' },
            ]} />
            <Pill tone={replay.feasible ? 'good' : 'warn'}>{replay.feasible ? 'Feasible by independent replay'
              : replay.valid ? 'Valid replay · incomplete demand coverage' : 'Independent replay failed'}</Pill>
            <Issues issues={[...result.plan.reasons, ...replay.issues]} />
            <div className="action-row">
              <Button onClick={pinBaseline} disabled={baseline?.run.run_id === active.run.run_id}><Bookmark size={15} />Pin as baseline</Button>
              <Button variant="quiet" asChild><a href="#/atlas">Inspect routes <ArrowUpRight size={15} /></a></Button>
            </div>
            <Disclosure title="Submitted configuration"><pre>{JSON.stringify(active.request, null, 2)}</pre></Disclosure>
          </div>}
        </Panel>
        {active && <Panel title="Scenario comparison" className="panel-flat"><Comparison active={active} baseline={baseline} /></Panel>}
      </div>
    </div>
  </>
}
