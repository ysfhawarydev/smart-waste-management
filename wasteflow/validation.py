"""Independently replay plan claims against demand, fleet, and directed distances."""
from dataclasses import dataclass
from math import fsum, isclose, isfinite

from .models import (
    DISTANCE_TOL, MASS_TOL, MAX_TRIPS_PER_TRUCK, DirectedMatrix, Plan, PlanIssue, PlanningDemand, Truck,
    TruckMetrics, ValidationReport,
)


def _close(left: float, right: float, tolerance: float = MASS_TOL) -> bool:
    return isclose(left, right, abs_tol=tolerance, rel_tol=0)


@dataclass
class _TruckReplay:
    pickups: list[float]
    distances: list[float]
    trips: int = 0
    overloaded: int = 0


def validate_plan(plan: Plan, demand: PlanningDemand, fleet: tuple[Truck, ...],
                  matrix: DirectedMatrix) -> ValidationReport:
    required = demand.by_area()
    pickup_by_area = {area: [] for area in required}
    truck_by_id = {truck.truck_id: truck for truck in fleet}
    replay = {truck_id: _TruckReplay([], []) for truck_id in truck_by_id}
    node_index = {node: index for index, node in enumerate(matrix.nodes)}
    issues = []
    owner = {}
    assigned_trucks = set()

    if set(required) != set(node_index) - {matrix.depot_id}:
        issues.append(PlanIssue("matrix_coverage", "Demand and distance matrix area IDs differ."))
    for assignment in plan.assignments:
        truck = truck_by_id.get(assignment.truck_id)
        if truck is None or not truck.active or truck.truck_id in assigned_trucks:
            issues.append(PlanIssue("invalid_assignment", "Truck assignment is unknown, inactive or duplicated.",
                                    assignment.truck_id))
        assigned_trucks.add(assignment.truck_id)
        for area in assignment.area_ids:
            if area not in required or area in owner:
                issues.append(PlanIssue("invalid_assignment_area", f"Area {area} is unknown or assigned twice.",
                                        assignment.truck_id))
            owner[area] = assignment.truck_id
    if any(t.active for t in fleet) and any(kg > MASS_TOL and area not in owner for area, kg in required.items()):
        issues.append(PlanIssue("missing_assignment", "Positive demand is missing a truck assignment."))

    total_pickups = []
    for trip in plan.trips:
        truck = truck_by_id.get(trip.truck_id)

        def issue(code: str, message: str) -> None:
            issues.append(PlanIssue(code, message, trip.truck_id, trip.index))

        if truck is None:
            issue("unknown_truck", "Trip references an unknown truck.")
        else:
            state = replay[trip.truck_id]
            state.trips += 1
            if trip.index != state.trips:
                issue("invalid_trip_index", "Trip indices must be consecutive for each truck.")
            if not truck.active:
                issue("inactive_truck", "An inactive truck has a scheduled trip.")
        if (trip.departure_depot != matrix.depot_id or trip.return_depot != matrix.depot_id
                or not _close(trip.starting_load_kg, 0) or not trip.stops):
            issue("invalid_depot_cycle", "A loaded collection trip must start empty and end at the depot.")
        seen = set()
        onboard = []
        for stop in trip.stops:
            area = stop.area_id
            if area not in required or owner.get(area) != trip.truck_id or area in seen:
                issue("invalid_stop", f"Invalid, repeated or unassigned stop {area}.")
            seen.add(area)
            if not isfinite(stop.pickup_kg) or stop.pickup_kg <= 0:
                issue("invalid_pickup", f"Nonpositive or nonfinite pickup at {area}.")
                continue
            onboard.append(stop.pickup_kg)
            if area in pickup_by_area:
                pickup_by_area[area].append(stop.pickup_kg)
            if not _close(fsum(onboard), stop.load_after_kg):
                issue("invalid_load_transition", f"Reported load after {area} differs from pickups.")
        load = fsum(onboard)
        if not _close(load, trip.unloaded_kg):
            issue("invalid_unload", "Reported depot unload differs from pickup mass.")
        total_pickups.append(load)
        if truck is not None:
            state.pickups.append(load)
            if load > truck.capacity_kg + MASS_TOL:
                state.overloaded += 1
                issue("capacity_exceeded", "Trip pickup mass exceeds truck capacity.")

        nodes = (trip.departure_depot, *(stop.area_id for stop in trip.stops), trip.return_depot)
        pairs = tuple(zip(nodes, nodes[1:]))
        if pairs != tuple((leg.origin, leg.destination) for leg in trip.legs):
            issue("invalid_legs", "Reported legs must follow stop order and include both depot legs.")
        if any(node not in node_index for node in nodes):
            issue("unknown_route_node", "Route contains points outside the directed distance matrix.")
            continue
        leg_distances = tuple(matrix.rows[node_index[a]][node_index[b]] for a, b in pairs)
        if any(not _close(leg.distance_km, km, DISTANCE_TOL) for leg, km in zip(trip.legs, leg_distances)):
            issue("invalid_leg_distance", "A leg differs from its directed matrix distance.")
        distance = fsum(leg_distances)
        if not _close(distance, trip.distance_km, DISTANCE_TOL):
            issue("invalid_trip_distance", "Reported trip distance differs from the directed leg sum.")
        if truck is not None:
            state.distances.append(distance)

    reported = {d.area_id: d.waste_kg for d in plan.uncollected}
    if reported.keys() != required.keys() or len(reported) != len(plan.uncollected):
        issues.append(PlanIssue("invalid_uncollected", "Uncollected amounts must cover each demand area exactly once."))
    uncollected = []
    wholly_unserved = False
    search_limited = any(reason.code == "trip_search_limit" for reason in plan.reasons)
    shortfall_at_trip_limit = False
    for area, quantity in required.items():
        collected = fsum(pickup_by_area[area])
        wholly_unserved |= quantity > 0 and collected == 0
        assigned = replay.get(owner.get(area))
        if assigned is not None and assigned.trips >= MAX_TRIPS_PER_TRUCK and collected < quantity:
            shortfall_at_trip_limit = True
        if collected > quantity + MASS_TOL or not _close(collected + reported.get(area, float("nan")), quantity):
            issues.append(PlanIssue("mass_not_conserved", f"Pickups and reported remainder do not match demand at {area}."))
        uncollected.append(max(0.0, quantity - collected))

    metrics = []
    capacity_used = []
    costs_known = True
    for truck in fleet:
        state = replay[truck.truck_id]
        distance = fsum(state.distances)
        range_violation = distance - truck.max_range_km
        if range_violation > DISTANCE_TOL:
            issues.append(PlanIssue("range_exceeded", "Truck exceeded its cumulative daily range.", truck.truck_id))
        mass = fsum(state.pickups)
        cost = distance * truck.cost_per_km_egp if truck.cost_per_km_egp is not None else None
        capacity = truck.capacity_kg * state.trips
        capacity_used.append(capacity)
        costs_known = costs_known and (not state.trips or cost is not None)
        metrics.append(TruckMetrics(truck.truck_id, mass, distance, cost,
                                    100 * mass / capacity if capacity else None, state.trips,
                                    state.overloaded, max(0.0, range_violation) if range_violation > DISTANCE_TOL else 0.0))
    total_demand = fsum(required.values())
    collected = fsum(total_pickups)
    total_capacity = fsum(capacity_used)
    unmet = fsum(uncollected)
    feasible = not issues and not (wholly_unserved or search_limited or shortfall_at_trip_limit) and unmet <= MASS_TOL
    return ValidationReport(
        not issues, feasible, tuple(issues), total_demand,
        total_demand if demand.mode == "ann" else None, collected, unmet,
        100 * collected / total_demand if total_demand else (100.0 if not collected else 0.0),
        fsum(truck.distance_km for truck in metrics),
        fsum(truck.estimated_cost_egp or 0.0 for truck in metrics) if costs_known else None,
        100 * collected / total_capacity if total_capacity else None,
        len(plan.trips), sum(truck.capacity_violations for truck in metrics),
        sum(truck.range_violation_km > 0 for truck in metrics), tuple(metrics),
    )
