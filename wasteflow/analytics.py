"""Immutable what-if scenarios and independent analytical calculations."""
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from hashlib import sha256
from itertools import permutations
import json
from math import fsum
from time import perf_counter
from typing import Literal

from .adapters import AcoRouter
from .engine import optimize
from .fixture import directed_fixture
from .models import (
    DEPOT, DISTANCE_TOL, MASS_TOL, MAX_SEED, AreaDemand, Dataset, DayType, DirectedMatrix, GISData,
    PlanningDemand, Provenance, WasteFlowError, unique,
)
from .service import ScenarioRun, WasteFlowService
from .settings import ACOSettings, Algorithms, bounded
from .validation import validate_plan

ScenarioMode = Literal["fixture", "reference", "ann", "ann_fixture"]
MAX_EXACT_STOPS = 8


def digest(value) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), default=date.isoformat, allow_nan=False)
    return sha256(raw.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class AreaScale:
    area_id: str
    multiplier: float

    def __post_init__(self):
        bounded(self.multiplier, 0, 5, "area demand multiplier")


@dataclass(frozen=True, slots=True)
class TruckChange:
    truck_id: str
    active: bool | None = None
    capacity_kg: float | None = None
    max_range_km: float | None = None

    def __post_init__(self):
        if self.active is not None and type(self.active) is not bool:
            raise WasteFlowError("invalid_parameter", "Truck availability must be Boolean.")
        if self.capacity_kg is not None:
            bounded(self.capacity_kg, 1e-6, 1e7, "payload capacity in kg")
        if self.max_range_km is not None:
            bounded(self.max_range_km, 0, 1e5, "daily range in km")


@dataclass(frozen=True, slots=True)
class Scenario:
    mode: ScenarioMode = "fixture"
    day_type: DayType | None = None
    reference_date: date | None = None
    demand_multiplier: float = 1.0
    areas: tuple[AreaScale, ...] = ()
    trucks: tuple[TruckChange, ...] = ()
    algorithms: Algorithms = field(default_factory=Algorithms)

    def __post_init__(self):
        if self.mode not in ("fixture", "reference", "ann", "ann_fixture"):
            raise WasteFlowError("invalid_scenario", "Unknown scenario mode.")
        if self.mode in ("ann", "ann_fixture"):
            if self.day_type not in ("Weekday", "Weekend"):
                raise WasteFlowError("invalid_scenario", "ANN scenarios require Weekday or Weekend.")
        elif self.day_type is not None:
            raise WasteFlowError("invalid_scenario", "Day type is set by dated reference demand or the ANN request.")
        if self.mode == "fixture" and self.reference_date is not None:
            raise WasteFlowError("invalid_scenario", "The hand-calculated fixture has no reference dates.")
        bounded(self.demand_multiplier, 0, 5, "global demand multiplier")
        if (not isinstance(self.areas, tuple) or not isinstance(self.trucks, tuple)
                or len(self.areas) > 8 or len(self.trucks) > 32):
            raise WasteFlowError("invalid_scenario", "Use at most eight area and 32 truck overrides.")
        unique((a.area_id for a in self.areas), "area overrides")
        unique((t.truck_id for t in self.trucks), "truck overrides")


@dataclass(frozen=True, slots=True)
class Prepared:
    dataset: Dataset
    planning: PlanningDemand
    reference: PlanningDemand | None
    gis: GISData

    def run(self, algorithms: Algorithms, seed: int, *, observe=True) -> ScenarioRun:
        result = optimize(self.dataset, self.planning, self.gis, seed, settings=algorithms, observe=observe,
                          allow_ann_fixture=self.gis.matrix.provenance.kind == "fixture")
        return ScenarioRun(result, self.dataset.fleet, self.gis)


def workbook_fixture(area_ids: tuple[str, ...]) -> GISData:
    """Synthetic directed ring for eight-area workload tests. No geographic coordinates."""
    nodes = (DEPOT, *sorted(area_ids))
    count = len(nodes)
    forward = tuple(1.0 + .25 * (i % 3) for i in range(count))
    backward = tuple(1.5 + .25 * (i % 4) for i in range(count))
    rows = tuple(tuple(
        min(fsum(forward[(i+k) % count] for k in range((j-i) % count)),
            fsum(backward[(i-k) % count] for k in range((i-j) % count)))
        for j in range(count)) for i in range(count))
    provenance = Provenance("fixture", "Synthetic directed ring v1", "Shortest directed ring paths in illustrative km",
                            digest([nodes, rows]))
    return GISData(DirectedMatrix(nodes, rows, provenance))


def _scaled(demand: PlanningDemand, multiplier: float, areas: dict[str, float]) -> PlanningDemand:
    if multiplier == 1 and not areas:
        return demand
    return replace(demand, values=tuple(AreaDemand(item.area_id, item.waste_kg * multiplier * areas.get(item.area_id, 1.0))
                                        for item in demand.values))


def prepare(service: WasteFlowService, spec: Scenario) -> Prepared:
    if spec.mode == "fixture":
        dataset, planning, gis = directed_fixture()
        reference = planning
    else:
        dataset = service.dataset
        gis = workbook_fixture(tuple(a.area_id for a in dataset.areas)) if spec.mode == "ann_fixture" else service.gis
        reference = service.reference_demand(spec.reference_date) if spec.reference_date or spec.mode == "reference" else None
        if spec.mode == "reference":
            planning = reference
        else:
            if reference is not None and reference.day_type != spec.day_type:
                raise WasteFlowError("day_type_mismatch", "Use the same day type for the prediction and reference date.")
            planning = service.predict(spec.day_type)
        if spec.mode == "ann_fixture":
            dataset = replace(dataset, provenance=replace(dataset.provenance, kind="fixture",
                                                          detail="Workbook fleet and features with synthetic road distances"))
            if reference is not None:
                reference = replace(reference, mode="fixture", provenance=replace(
                    reference.provenance, kind="fixture", detail=reference.provenance.detail + " with fixture distances"))

    areas = {a.area_id: a.multiplier for a in spec.areas}
    changes = {t.truck_id: t for t in spec.trucks}
    if areas.keys() - {a.area_id for a in dataset.areas} or changes.keys() - {t.truck_id for t in dataset.fleet}:
        raise WasteFlowError("unknown_override", "Area and truck overrides must match the scenario.")
    fleet = []
    for truck in dataset.fleet:
        change = changes.get(truck.truck_id)
        if change is not None:
            overrides = {k: v for k, v in asdict(change).items() if k != "truck_id" and v is not None}
            truck = replace(truck, **overrides)
        fleet.append(truck)
    return Prepared(replace(dataset, fleet=tuple(fleet)), _scaled(planning, spec.demand_multiplier, areas),
                    _scaled(reference, spec.demand_multiplier, areas) if reference is not None else None, gis)


@dataclass(frozen=True, slots=True)
class RealizedCollection:
    reference_demand_kg: float
    collected_kg: float
    uncollected_kg: float
    coverage_pct: float
    unused_payload_kg: float
    payload_utilization_pct: float | None
    fully_served: bool
    collected_by_area: tuple[AreaDemand, ...]


def replay_reference(run: ScenarioRun, reference: PlanningDemand) -> RealizedCollection:
    result = run.result
    if set(reference.by_area()) != set(result.demand.by_area()):
        raise WasteFlowError("scenario_area_mismatch", "Reference demand must cover the same areas.")
    if not validate_plan(result.plan, result.demand, run.fleet, run.gis.matrix).valid:
        raise WasteFlowError("invalid_plan", "Replay requires a validated schedule.")
    required = reference.by_area()
    remaining = required.copy()
    capacities = {t.truck_id: t.capacity_kg for t in run.fleet}
    payload = fsum(capacities[trip.truck_id] for trip in result.plan.trips)
    for trip in result.plan.trips:
        for stop in trip.stops:
            remaining[stop.area_id] -= min(remaining[stop.area_id], stop.pickup_kg)
    served = tuple(AreaDemand(area, kg - remaining[area]) for area, kg in sorted(required.items()))
    target, collected, unmet = fsum(required.values()), fsum(s.waste_kg for s in served), fsum(remaining.values())
    full = unmet <= MASS_TOL and all(kg == 0 or remaining[area] < kg for area, kg in required.items())
    if unmet > 0 and any(reason.code == "trip_search_limit" for reason in result.plan.reasons):
        full = False
    return RealizedCollection(target, collected, unmet, 100 * collected / target if target else 100.0,
                              max(0.0, payload - collected), 100 * collected / payload if payload else None, full, served)


@dataclass(frozen=True, slots=True)
class Tour:
    route: tuple[str, ...]
    distance_km: float
    runtime_seconds: float


def _stops(matrix: DirectedMatrix, stops: tuple[str, ...]) -> tuple[str, ...]:
    if len(stops) > MAX_EXACT_STOPS or len(stops) != len(set(stops)):
        raise WasteFlowError("invalid_stops", "Use at most eight unique stops for the exact oracle.")
    if not set(stops) <= set(matrix.nodes) - {matrix.depot_id}:
        raise WasteFlowError("invalid_stops", "Stops must be non-depot nodes in the matrix.")
    return tuple(sorted(stops))


def route_km(matrix: DirectedMatrix, route: tuple[str, ...]) -> float:
    return fsum(matrix.distance(origin, dest) for origin, dest in zip(route, route[1:]))


def exact_tour(matrix: DirectedMatrix, stops: tuple[str, ...]) -> Tour:
    started = perf_counter()
    stops = _stops(matrix, stops)
    depot = matrix.depot_id
    if not stops:
        return Tour((depot,), 0.0, perf_counter() - started)
    # Sorted permutations and strict comparisons give deterministic lexical tie breaking.
    best = min(((depot, *order, depot) for order in permutations(stops)), key=lambda r: route_km(matrix, r))
    return Tour(best, route_km(matrix, best), perf_counter() - started)


@dataclass(frozen=True, slots=True)
class RouteBenchmark:
    stops: tuple[str, ...]
    seed: int
    exact: Tour
    aco: Tour
    nearest_neighbor: Tour
    aco_gap_km: float
    aco_gap_pct: float | None
    nearest_neighbor_gap_km: float
    nearest_neighbor_gap_pct: float | None
    aco_convergence_km: tuple[float, ...]
    matrix_provenance: Provenance
    scope: str = "fixed_trip_stop_set"


def benchmark(matrix: DirectedMatrix, stops: tuple[str, ...], seed: int, aco: ACOSettings = ACOSettings()) -> RouteBenchmark:
    bounded(seed, 0, MAX_SEED, "seed", integer=True)
    stops = _stops(matrix, stops)
    optimal = exact_tour(matrix, stops)

    def solve(method):
        started = perf_counter()
        route, trace = AcoRouter(matrix, Algorithms(routing=method, aco=aco), observe=True).route(stops, seed)
        return Tour(route, route_km(matrix, route), perf_counter() - started), trace

    ant, trace = solve("aco")
    neighbor, _ = solve("nearest_neighbor")
    aco_gap = ant.distance_km - optimal.distance_km
    nn_gap = neighbor.distance_km - optimal.distance_km
    if min(aco_gap, nn_gap) < -DISTANCE_TOL:
        raise WasteFlowError("invalid_benchmark", "A heuristic produced a cost below the exact oracle.", 500)
    return RouteBenchmark(stops, seed, optimal, ant, neighbor, aco_gap,
                          100 * aco_gap / optimal.distance_km if optimal.distance_km else None,
                          nn_gap, 100 * nn_gap / optimal.distance_km if optimal.distance_km else None,
                          trace.best_distance_by_iteration_km, matrix.provenance)


@dataclass(frozen=True, slots=True)
class FuelFactors:
    provenance: str
    liters_per_100_km: float | None = None
    egp_per_liter: float | None = None
    kg_co2_per_liter: float | None = None

    def __post_init__(self):
        if not self.provenance.strip() or len(self.provenance) > 400:
            raise WasteFlowError("invalid_factors", "Provide a short source for the factor assumptions.")
        for name in ("liters_per_100_km", "egp_per_liter", "kg_co2_per_liter"):
            value = getattr(self, name)
            if value is not None:
                bounded(value, 0, 1e5, name)


@dataclass(frozen=True, slots=True)
class FuelEstimate:
    distance_km: float
    fuel_liters: float | None
    fuel_cost_egp: float | None
    direct_co2_kg: float | None
    factors: FuelFactors
    scope: str = "estimated_direct_operation"


def environmental(run: ScenarioRun, factors: FuelFactors) -> FuelEstimate:
    report = validate_plan(run.result.plan, run.result.demand, run.fleet, run.gis.matrix)
    if not report.valid:
        raise WasteFlowError("invalid_plan", "Environmental estimates require validated distances.")
    liters = report.distance_km * factors.liters_per_100_km / 100 if factors.liters_per_100_km is not None else None
    cost = liters * factors.egp_per_liter if liters is not None and factors.egp_per_liter is not None else None
    co2 = liters * factors.kg_co2_per_liter if liters is not None and factors.kg_co2_per_liter is not None else None
    return FuelEstimate(report.distance_km, liters, cost, co2, factors)


def environmental_comparison(run: ScenarioRun, baseline: ScenarioRun | None, factors: FuelFactors) -> dict:
    estimate = environmental(run, factors)
    if baseline is None:
        return {"estimate": estimate, "comparison": None}
    first, second = run.result, baseline.result
    if (run.fleet != baseline.fleet or run.gis.matrix != baseline.gis.matrix or first.demand != second.demand
            or first.plan.uncollected != second.plan.uncollected):
        raise WasteFlowError("incompatible_baseline", "Compare the same fleet, roads, demand and served quantities.")
    other = environmental(baseline, factors)
    return {"estimate": estimate, "baseline": other, "comparison": {
        key: getattr(estimate, key) - getattr(other, key) if getattr(estimate, key) is not None else None
        for key in ("distance_km", "fuel_liters", "fuel_cost_egp", "direct_co2_kg")}}
