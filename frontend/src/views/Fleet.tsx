import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Gauge, Truck as TruckIcon, Weight } from 'lucide-react'
import { fleetQuery, planExplanationQuery } from '../api/client'
import type { Truck, TruckMetrics, Trip } from '../api/schema.generated'
import { TripDetail } from '../components/TripDetail'
import { Button, Empty, ErrorNotice, Issues, Loading, Meter, PageTitle, Panel, Pill, RunBanner, Select, Table } from '../components/ui'
import { number, truckColor } from '../format'
import { useWorkspace } from '../workspace'

function VehicleProfile({ truck, metrics, areas, trips, headroom, active }: {
  truck: Truck; metrics?: TruckMetrics; areas: string[]; trips: Trip[]; headroom?: number; active: boolean
}) {
  const [tripIndex, setTripIndex] = useState(0)
  const [expanded, setExpanded] = useState(false)
  const selected = trips.find((trip) => trip.index === tripIndex) ?? trips[0]
  return <article className="vehicle-profile">
    <header>
      <div className="vehicle-identity">
        <span className="vehicle-icon" style={{ borderBottomColor: truckColor(truck.truck_id) }}><TruckIcon size={22} aria-hidden="true" /></span>
        <div><h3>{truck.truck_id}</h3><span>{active ? 'Scenario vehicle' : 'Workbook vehicle'}</span></div>
      </div>
      <Pill tone={truck.active ? 'good' : 'neutral'}>{truck.active ? 'Available' : 'Unavailable'}</Pill>
    </header>
    <dl className="vehicle-specs">
      <div><dt><Weight size={15} aria-hidden="true" /> Payload</dt><dd>{number(truck.capacity_kg, 2)} <small>kg/trip</small></dd></div>
      <div><dt><Gauge size={15} aria-hidden="true" /> Daily range</dt><dd>{number(truck.max_range_km, 2)} <small>km/day</small></dd></div>
    </dl>
    <p className="prose-note">Workbook cost rate · {number(truck.cost_per_km_egp, 2)} EGP/km</p>
    {active && <>
      <div className="vehicle-assignments">
        <span>Assigned areas</span>
        {areas.length ? areas.map((area) => <a key={area} href={`#/atlas?truck=${truck.truck_id}&area=${area}`}>{area}</a>)
          : <strong>None assigned</strong>}
      </div>
      {metrics && <div className="stack">
        <Meter label={`${truck.truck_id} payload utilization`} value={metrics.capacity_utilization_pct}
          caption={metrics.capacity_utilization_pct == null ? 'Unavailable' : `${number(metrics.capacity_utilization_pct, 2)}%`} />
        <Meter label={`${truck.truck_id} daily range used`} value={truck.max_range_km > 0 ? 100 * metrics.distance_km / truck.max_range_km : null}
          caption={`${number(metrics.distance_km, 2)} / ${number(truck.max_range_km, 2)} km`} />
        <p className="prose-note">{number(metrics.planned_collected_kg, 2)} kg collected{headroom != null && ` · ${number(headroom, 2)} km headroom`}</p>
      </div>}
      <details className="vehicle-schedule" onToggle={(event) => setExpanded(event.currentTarget.open)}>
        <summary>{trips.length} depot {trips.length === 1 ? 'trip' : 'trips'}</summary>
        {expanded && (selected ? <div className="stack">
          <Select label={`${truck.truck_id} trip`} value={selected.index} onChange={(event) => setTripIndex(Number(event.target.value))}>
            {trips.map((trip) => <option key={trip.index} value={trip.index}>Trip {trip.index} · {number(trip.distance_km, 2)} km</option>)}
          </Select>
          <TripDetail trip={selected} />
          <Button asChild variant="quiet"><a href={`#/atlas?truck=${truck.truck_id}&trip=${selected.index}`}>Locate trip in atlas <ArrowUpRight size={15} /></a></Button>
        </div> : <p className="prose-note">No trips were dispatched for this vehicle.</p>)}
      </details>
    </>}
  </article>
}

export default function Fleet() {
  const { active } = useWorkspace()
  const fleet = useQuery({ ...fleetQuery(), enabled: !active })
  const trucks = active?.fleet ?? fleet.data?.trucks ?? []
  const result = active?.run.result
  const explanation = useQuery(planExplanationQuery(active?.run.run_id))
  const shortfall = result?.plan.uncollected.filter((area) => area.waste_kg > 0) ?? []
  return <>
    <PageTitle title="Fleet Management" description="Check vehicle availability and constraints, then inspect utilization and depot trips for the active run."
      action={<Button asChild><a href="#/simulation">Configure fleet <ArrowUpRight size={15} /></a></Button>} />
    {active && <RunBanner snapshot={active} />}
    <section className="fleet-register" aria-label={active ? 'Scenario fleet register' : 'Workbook fleet register'}>
      <header className="scope-line">
        <h2 className="section-title">{active ? 'Scenario fleet register' : 'Workbook fleet register'}</h2>
        {!!trucks.length && <Pill tone="good">{trucks.filter((truck) => truck.active).length} of {trucks.length} available</Pill>}
      </header>
      {!active && fleet.isPending && <Loading>Loading vehicle register…</Loading>}
      {!active && fleet.isError && <ErrorNotice error={fleet.error} retry={() => void fleet.refetch()} />}
      <div className="vehicle-grid">{trucks.map((truck) => <VehicleProfile
        key={`${active?.run.run_id ?? 'workbook'}/${truck.truck_id}`}
        truck={truck} active={!!active}
        metrics={result?.validation.trucks.find((entry) => entry.truck_id === truck.truck_id)}
        areas={result?.assignment.assignments.find((entry) => entry.truck_id === truck.truck_id)?.area_ids ?? []}
        trips={result?.plan.trips.filter((trip) => trip.truck_id === truck.truck_id) ?? []}
        headroom={explanation.data?.assignment_diagnostics.find((entry) => entry.truck_id === truck.truck_id)?.remaining_range_km}
      />)}</div>
      {!active && trucks.length > 0 && <p className="prose-note">Assignments, utilization and depot schedules appear here after execution.</p>}
    </section>
    {active && explanation.isError && <ErrorNotice error={explanation.error} retry={() => void explanation.refetch()} />}
    {result && <Panel className="panel-flat" title="Uncollected demand" description="Planning demand left behind by this schedule.">
      {shortfall.length > 0 ? <Table label="Uncollected demand by area" columns={['Area', 'Uncollected kg']}
        rows={shortfall.map((area) => [area.area_id, number(area.waste_kg, 2)])} />
        : <Pill tone={result.validation.valid ? 'good' : 'warn'}>{result.validation.valid ? 'No recorded shortfall' : 'Validation failed'}</Pill>}
      <Issues issues={result.plan.reasons} />
    </Panel>}
    {!active && !fleet.isPending && !fleet.isError && !trucks.length && <Empty title="No workbook vehicles">Check workbook integrity in System Validation.</Empty>}
  </>
}
