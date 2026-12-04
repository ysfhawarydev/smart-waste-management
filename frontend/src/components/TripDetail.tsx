import { CircleDot, PackageCheck, Warehouse } from 'lucide-react'
import type { Trip } from '../api/schema.generated'
import { number } from '../format'
import { Disclosure, Table } from './ui'

export function TripDetail({ trip }: { trip: Trip }) {
  return <div className="stack">
    <ol className="stop-sequence" aria-label="Ordered collection stops">
      <li className="depot-stop"><Warehouse size={15} aria-hidden="true" /><div>
        <strong>{trip.departure_depot} · Depart</strong><small>{number(trip.starting_load_kg, 2)} kg initial load</small>
      </div></li>
      {trip.stops.map((stop, index) => <li key={`${stop.area_id}/${index}`}>
        <CircleDot size={15} aria-hidden="true" /><div><strong>{stop.area_id}</strong>
          <small>Stop {index + 1} · {number(stop.load_after_kg, 2)} kg aboard after pickup</small></div>
        <span className="mono">+{number(stop.pickup_kg, 2)} kg</span>
      </li>)}
      <li className="depot-stop"><PackageCheck size={15} aria-hidden="true" /><div>
        <strong>{trip.return_depot} · Unload</strong><small>{number(trip.unloaded_kg, 2)} kg unloaded</small>
      </div></li>
    </ol>
    <Disclosure title={`Directed legs · ${number(trip.distance_km, 2)} km total`}>
      <Table label="Directed trip legs" columns={['Origin', 'Destination', 'Distance km']}
        rows={trip.legs.map((leg) => [leg.origin, leg.destination, number(leg.distance_km, 2)])} />
    </Disclosure>
  </div>
}
