"""Deterministic packing and per-trip routing for a fixed assignment."""
from hashlib import blake2s
from math import fsum
from typing import Iterable, Iterator, Protocol

from .adapters import AcoRouter
from .settings import Algorithms
from .models import (
    DISTANCE_TOL, MASS_TOL, MAX_TRIPS_PER_TRUCK, AreaDemand, AssignmentResult, CollectionEvent, DirectedMatrix,
    Leg, Plan, PlanIssue, Trip, Truck, WasteFlowError,
)

PickupBatch = tuple[tuple[str, float], ...]


class TripPackingPolicy(Protocol):
    def candidates(self, areas: tuple[str, ...], demand: dict[str, float],
                   capacity: float) -> Iterable[Iterator[PickupBatch]]: ...


class FillCapacity:
    """Try forward, reverse, and separate-area packing when range binds."""

    def candidates(self, areas: tuple[str, ...], demand: dict[str, float],
                   capacity: float) -> Iterable[Iterator[PickupBatch]]:
        yield self._pack(areas, demand, capacity)
        if len(areas) > 1:
            yield self._pack(areas[::-1], demand, capacity)
            yield self._pack(areas, demand, capacity, separate=True)

    @staticmethod
    def _pack(areas, demand, capacity, *, separate=False) -> Iterator[PickupBatch]:
        batch = []
        space = capacity
        for area in areas:
            remaining = demand[area]
            while remaining > 0:
                take = min(space, remaining)
                if take > 0:
                    batch.append((area, take))
                if take == space:
                    yield tuple(batch)
                    batch = []
                    space = capacity
                else:
                    space -= take
                remaining -= take
            if separate and batch:
                yield tuple(batch)
                batch = []
                space = capacity
        if batch:
            yield tuple(batch)


def _trip_seed(seed: int, truck: str, stop_ids: tuple[str, ...]) -> int:
    key = "|".join((str(seed), truck, *stop_ids)).encode()
    return int.from_bytes(blake2s(key, digest_size=4).digest(), "big")


def _candidate(truck: Truck, batches: Iterator[PickupBatch], matrix: DirectedMatrix,
               route_for) -> tuple[list[Trip], list[PlanIssue]]:
    accepted = []
    notes = []
    distances = []
    rejected = 0
    depot = matrix.depot_id
    for attempted, batch in enumerate(batches, 1):
        if attempted > MAX_TRIPS_PER_TRUCK:
            notes.append(PlanIssue("trip_search_limit", "Candidate packing reached the trip search limit.", truck.truck_id))
            break
        pickups = dict(batch)
        areas = tuple(sorted(pickups))
        if not areas or len(areas) != len(batch) or any(kg <= 0 for kg in pickups.values()):
            raise WasteFlowError("invalid_packing", "Trip packing emitted invalid pickups.", 500)
        load = fsum(pickups.values())
        if load > truck.capacity_kg + MASS_TOL:
            raise WasteFlowError("invalid_packing", "Trip packing exceeded payload capacity.", 500)

        route, trace = route_for(areas)
        if (route[:1] != (depot,) or route[-1:] != (depot,)
                or tuple(sorted(route[1:-1])) != areas):
            raise WasteFlowError("invalid_solver_route", "Route did not cover all trip stops.", 500)
        legs = tuple(Leg(origin, dest, matrix.distance(origin, dest)) for origin, dest in zip(route, route[1:]))
        trip_km = fsum(leg.distance_km for leg in legs)
        if fsum((*distances, trip_km)) > truck.max_range_km + DISTANCE_TOL:
            rejected += 1
            continue
        stops = []
        onboard = []
        for area in route[1:-1]:
            onboard.append(pickups[area])
            stops.append(CollectionEvent(area, pickups[area], fsum(onboard)))
        accepted.append(Trip(truck.truck_id, len(accepted) + 1, depot, depot, 0.0,
                             tuple(stops), legs, load, trip_km, trace))
        distances.append(trip_km)
    if rejected:
        notes.append(PlanIssue("daily_range_limited", f"{rejected} candidate trips exceeded remaining daily range.",
                               truck.truck_id))
    return accepted, notes


def build_plan(demand: dict[str, float], fleet: tuple[Truck, ...], matrix: DirectedMatrix,
               assignment: AssignmentResult, seed: int, policy: TripPackingPolicy,
               settings: Algorithms = Algorithms(), *, observe=False) -> Plan:
    router = AcoRouter(matrix, settings, observe=observe)
    trucks = {truck.truck_id: truck for truck in fleet}
    kept_trips = []
    notes = []
    all_collected = {area: [] for area in demand}
    if not any(truck.active for truck in fleet) and any(demand.values()):
        notes.append(PlanIssue("no_active_trucks", "No active truck is available for collection."))

    for assigned in assignment.assignments:
        truck = trucks[assigned.truck_id]
        areas = assigned.area_ids
        if not areas:
            continue
        routes = {}

        def route_for(stops):
            if stops not in routes:
                routes[stops] = router.route(stops, _trip_seed(seed, truck.truck_id, stops))
            return routes[stops]

        best_score = (0.0, 0.0)
        best_trips, best_notes = [], []
        target = fsum(demand[area] for area in areas)
        for batches in policy.candidates(areas, demand, truck.capacity_kg):
            candidate, candidate_notes = _candidate(truck, batches, matrix, route_for)
            distance = fsum(t.distance_km for t in candidate)
            collected = fsum(t.unloaded_kg for t in candidate)
            score = collected, -distance
            if score > best_score or (score == best_score and not best_notes):
                best_trips, best_notes, best_score = candidate, candidate_notes, score
            if not best_notes and target - best_score[0] <= MASS_TOL:
                break
        kept_trips.extend(best_trips)
        notes.extend(best_notes)
        for trip in best_trips:
            for stop in trip.stops:
                all_collected[stop.area_id].append(stop.pickup_kg)

    remaining = tuple(AreaDemand(area, max(0.0, quantity - fsum(all_collected[area])))
                      for area, quantity in sorted(demand.items()))
    search_limited = any(note.code == "trip_search_limit" for note in notes)
    if any(item.waste_kg > MASS_TOL or (item.waste_kg > 0 and (search_limited or not all_collected[item.area_id]))
           for item in remaining):
        notes.append(PlanIssue("uncollected_demand", "The scheduling policy left positive demand unserved."))
    return Plan(assignment.assignments, tuple(kept_trips), remaining, tuple(notes))
