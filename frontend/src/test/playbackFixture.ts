import type { Trip } from '../api/schema.generated'

export const trips: Trip[] = [{
  truck_id: 'T1', index: 1, departure_depot: 'TRANSFER', return_depot: 'TRANSFER', starting_load_kg: 0,
  stops: [{ area_id: 'A1', pickup_kg: 8, load_after_kg: 8 }, { area_id: 'A2', pickup_kg: 2, load_after_kg: 10 }],
  legs: [{ origin: 'TRANSFER', destination: 'A1', distance_km: 0 }, { origin: 'A1', destination: 'A2', distance_km: 2 },
    { origin: 'A2', destination: 'TRANSFER', distance_km: 1 }],
  unloaded_kg: 10, distance_km: 3, aco: null,
}, {
  truck_id: 'T1', index: 2, departure_depot: 'TRANSFER', return_depot: 'TRANSFER', starting_load_kg: 0,
  stops: [{ area_id: 'A1', pickup_kg: 4, load_after_kg: 4 }],
  legs: [{ origin: 'TRANSFER', destination: 'A1', distance_km: 0 }, { origin: 'A1', destination: 'TRANSFER', distance_km: 3 }],
  unloaded_kg: 4, distance_km: 3, aco: null,
}]
