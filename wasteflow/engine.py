"""Reusable planning entry point. Transport and input loading live outside the engine."""
from time import perf_counter

from .adapters import assign
from .models import (
    MAX_SEED, Dataset, GISData, OptimizationResult, PlanningDemand, RunState, WasteFlowError,
)
from .scheduling import FillCapacity, TripPackingPolicy, build_plan
from .settings import Algorithms
from .validation import validate_plan


def optimize(dataset: Dataset, demand: PlanningDemand, gis: GISData, seed: int = 42,
             policy: TripPackingPolicy | None = None, *, settings: Algorithms = Algorithms(),
             observe=False, allow_ann_fixture=False) -> OptimizationResult:
    started = perf_counter()
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise WasteFlowError("invalid_seed", f"Seed must be an integer between 0 and {MAX_SEED}.")
    is_fixture = demand.mode == "fixture" or (demand.mode == "ann" and allow_ann_fixture)
    if any((source.kind == "fixture") != is_fixture for source in (dataset.provenance, gis.matrix.provenance)):
        raise WasteFlowError("mixed_scenario_sources", "Fixture demand, fleet and matrix must be used together.")
    if (set(demand.by_area()) != {area.area_id for area in dataset.areas}
            or set(demand.by_area()) != set(gis.matrix.nodes) - {gis.matrix.depot_id}):
        raise WasteFlowError("scenario_area_mismatch", "Demand, dataset and directed matrix must use the same areas.")

    amounts = demand.by_area()
    assignment = assign(amounts, dataset.fleet, gis.matrix, seed, settings)
    plan = build_plan(amounts, dataset.fleet, gis.matrix, assignment, seed,
                      policy if policy is not None else FillCapacity(), settings, observe=observe)
    validation = validate_plan(plan, demand, dataset.fleet, gis.matrix)
    state: RunState
    if not validation.valid:
        state = "invalid"
    elif validation.feasible:
        state = "completed"
    else:
        state = "partial" if validation.planned_collected_kg > 0 else "unserved"
    return OptimizationResult(state, seed, demand, dataset.provenance, gis.matrix.provenance,
                              assignment, plan, validation, perf_counter() - started, dataset.issues)
