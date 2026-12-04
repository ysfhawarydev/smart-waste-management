"""Paired trials, reproducible manifests, and download formats."""
from dataclasses import asdict, dataclass, field, replace
from html import escape
from importlib.metadata import PackageNotFoundError, version
from io import StringIO
from csv import DictWriter
import json
from math import isfinite
from random import Random
from statistics import mean, median, stdev
from typing import Literal

from .analytics import Prepared, RouteBenchmark, Scenario, _scaled, benchmark, digest, prepare, replay_reference
from .loaders import ROOT, file_hash
from .models import MAX_SEED, MAX_TRIPS_PER_TRUCK, AreaDemand, WasteFlowError, unique
from .service import WasteFlowService
from .settings import Algorithms, bounded

MAX_PLANS = 48
MAX_BENCHMARKS = 24
METHODS = (("round_robin", "nearest_neighbor"), ("ga", "nearest_neighbor"), ("round_robin", "aco"), ("ga", "aco"))
SENSITIVITY = {"ga": {"pop_size", "generations", "crossover_rate", "mutation_rate"},
               "aco": {"n_ants", "n_iterations", "alpha", "beta", "rho", "patience", "q", "elitist_weight"}}
METRICS = {
    "demand_kg": "Demand available to the planner in kg/day.",
    "planned_collected_kg": "Scheduled pickups in kg.",
    "uncollected_kg": "Planning demand left after scheduled pickups in kg.",
    "coverage_pct": "Planned collected divided by planning demand, with 100% for zero demand.",
    "distance_km": "Validated directed leg sum in km.",
    "estimated_cost_egp": "Distance times declared truck rates in EGP, null if unsupported.",
    "capacity_utilization_pct": "Planned kg divided by total dispatched payload, null for no dispatch.",
    "trip_count": "Number of dispatched closed trips.",
    "range_violations": "Count of trucks exceeding daily range during independent replay.",
    "capacity_violations": "Count of overloaded trips during independent replay.",
    "feasible": "Valid schedule with complete planning-demand coverage, encoded as 0 or 1.",
    "runtime_seconds": "Planning and independent validation duration. Demand preparation and benchmark time are separate.",
    "realized_collected_kg": "Simulated pickups against fixed reference demand in kg.",
    "realized_uncollected_kg": "Reference demand left unserved in kg.",
    "realized_coverage_pct": "Simulated served reference percentage, with 100% for zero demand.",
    "realized_utilization_pct": "Simulated collection divided by total dispatched payload, null for no dispatch.",
    "realized_fully_served": "Valid schedule serves all reference demand in frozen replay, encoded as 0 or 1.",
}


@dataclass(frozen=True, slots=True)
class ExperimentSpec:
    scenario: Scenario = field(default_factory=Scenario)
    kind: Literal["baselines", "prediction", "robustness", "sensitivity"] = "baselines"
    seeds: tuple[int, ...] = (42, 43, 44)
    parameter: str | None = None
    levels: tuple[int | float, ...] = ()

    def __post_init__(self):
        if not isinstance(self.seeds, tuple) or not 1 <= len(self.seeds) <= 12:
            raise WasteFlowError("invalid_experiment", "Use between one and twelve paired seeds.")
        unique(self.seeds, "seed values")
        for seed in self.seeds:
            bounded(seed, 0, MAX_SEED, "seed", integer=True)
        if self.kind == "sensitivity":
            algorithm, _, key = (self.parameter or "").partition(".")
            if key not in SENSITIVITY.get(algorithm, ()) or not isinstance(self.levels, tuple) or not 1 <= len(self.levels) <= 5:
                raise WasteFlowError("invalid_parameter", "Choose a supported GA or ACO parameter and one to five levels.")
            unique(self.levels, "sensitivity levels")
            for value in self.levels:
                replace(getattr(self.scenario.algorithms, algorithm), **{key: value})
            if (algorithm == "ga" and self.scenario.algorithms.assignment != "ga"
                    or algorithm == "aco" and self.scenario.algorithms.routing != "aco"):
                raise WasteFlowError("invalid_parameter", "The scenario must use the algorithm under study.")
        elif self.parameter is not None or self.levels:
            raise WasteFlowError("invalid_experiment", "Parameter levels are only available for sensitivity.")
        if self.kind not in ("baselines", "prediction", "robustness", "sensitivity"):
            raise WasteFlowError("invalid_experiment", "Unknown experiment kind.")


@dataclass(frozen=True, slots=True)
class Summary:
    n: int
    unavailable: int
    mean: float | None
    sample_std: float | None
    median: float | None
    minimum: float | None
    maximum: float | None


def summarize(values) -> Summary:
    values = list(values)
    finite = [v for v in values if v is not None and isfinite(v)]
    n = len(finite)
    return Summary(n, len(values) - n, mean(finite) if n else None,
                   stdev(finite) if n > 1 else None, median(finite) if n else None,
                   min(finite, default=None), max(finite, default=None))


@dataclass(frozen=True, slots=True)
class Variant:
    name: str
    inputs: Prepared
    algorithms: Algorithms
    error: Literal["none", "low", "high", "uniform"] = "none"


@dataclass(frozen=True, slots=True)
class Trial:
    variant: str
    seed: int
    state: str
    valid: bool
    plan_sha256: str
    planning: tuple[AreaDemand, ...]
    reference: tuple[AreaDemand, ...] | None
    metrics: dict[str, float | int | None]
    reason_codes: tuple[str, ...]
    simulated_error_multipliers: dict[str, float]


@dataclass(frozen=True, slots=True)
class Experiment:
    experiment_id: str
    state: Literal["completed", "completed_with_invalid_trials"]
    manifest: dict
    trials: tuple[Trial, ...]
    aggregates: dict[str, dict[str, Summary]]
    paired_differences_from_baseline: dict[str, dict[str, Summary]]
    ranking: tuple[str, ...] | None
    fixed_trip_benchmarks: tuple[RouteBenchmark, ...]


def _variants(spec: ExperimentSpec, base: Prepared) -> list[Variant]:
    algorithms = spec.scenario.algorithms
    if spec.kind == "baselines":
        return [Variant(f"{a}+{r}", base, replace(algorithms, assignment=a, routing=r)) for a, r in METHODS]
    if spec.kind == "prediction":
        if base.planning.mode != "ann" or base.reference is None:
            raise WasteFlowError("reference_required", "Compare a dated reference with an ANN scenario of the same day type.")
        tuned = replace(algorithms, assignment="ga", routing="aco")
        return [Variant("reference_ga_aco", replace(base, planning=base.reference), tuned),
                Variant("ann_ga_aco", base, tuned)]
    baseline = [Variant("baseline", base, algorithms)]
    if spec.kind == "sensitivity":
        algorithm, key = spec.parameter.split(".")
        return baseline + [Variant(f"{spec.parameter}={v}", base, replace(algorithms, **{
            algorithm: replace(getattr(algorithms, algorithm), **{key: v}),
        })) for v in spec.levels]
    if base.reference is None:
        raise WasteFlowError("reference_required", "Robustness scenarios need reference demand to replay prediction errors.")
    for label, factor in (("demand_spike", 1.25), ("demand_decrease", .8)):
        baseline.append(Variant(label, replace(base, planning=_scaled(base.planning, factor, {}),
                                                reference=_scaled(base.reference, factor, {})), algorithms))

    def fleet_variant(label, changed):
        baseline.append(Variant(label, replace(base, dataset=replace(base.dataset, fleet=changed)), algorithms))

    for truck in base.dataset.fleet:
        if truck.active:
            fleet_variant(f"outage_{truck.truck_id}", tuple(replace(t, active=False) if t == truck else t for t in base.dataset.fleet))
    fleet_variant("payload_minus_20pct", tuple(replace(t, capacity_kg=max(1e-6, t.capacity_kg * .8)) for t in base.dataset.fleet))
    fleet_variant("payload_plus_20pct", tuple(replace(t, capacity_kg=t.capacity_kg * 1.2) for t in base.dataset.fleet))
    fleet_variant("range_minus_30pct", tuple(replace(t, max_range_km=t.max_range_km * .7) for t in base.dataset.fleet))
    return baseline + [Variant(f"forecast_error_{error}", base, algorithms, error) for error in ("low", "high", "uniform")]


def _trial(variant: Variant, seed: int) -> tuple[Trial, set[tuple[str, ...]]]:
    base = variant.inputs
    errors = {}
    if variant.error != "none":
        rng = Random(seed)
        for area in sorted(base.planning.by_area()):
            errors[area] = rng.uniform(.8, 1.2) if variant.error == "uniform" else (.8 if variant.error == "low" else 1.2)
        base = replace(base, planning=_scaled(base.planning, 1, errors))
    run = base.run(variant.algorithms, seed, observe=False)
    result = run.result
    report = result.validation
    metrics = {key: getattr(report, key) for key in METRICS if hasattr(report, key)}
    metrics.update(demand_kg=report.planning_demand_kg, feasible=int(report.feasible), runtime_seconds=result.runtime_seconds)
    if report.valid and base.reference is not None:
        realized = replay_reference(run, base.reference)
        metrics.update(realized_collected_kg=realized.collected_kg, realized_uncollected_kg=realized.uncollected_kg,
                       realized_coverage_pct=realized.coverage_pct, realized_utilization_pct=realized.payload_utilization_pct,
                       realized_fully_served=int(realized.fully_served))
    reasons = tuple(sorted({item.code for item in (*result.plan.reasons, *report.issues)}))
    stops = {tuple(sorted(s.area_id for s in t.stops)) for t in result.plan.trips} if report.valid else set()
    return Trial(variant.name, seed, result.state, report.valid, digest(asdict(result.plan)), base.planning.values,
                 base.reference.values if base.reference is not None else None, metrics, reasons, errors), stops


def run_experiment(service: WasteFlowService, spec: ExperimentSpec) -> Experiment:
    base = prepare(service, spec.scenario)
    variants = _variants(spec, base)
    if len(variants) * len(spec.seeds) > MAX_PLANS:
        raise WasteFlowError("experiment_budget", f"At most {MAX_PLANS} validated schedules per experiment.")
    rows = []
    stop_sets = set()
    for case in variants:
        for seed in spec.seeds:
            trial, stops = _trial(case, seed)
            rows.append(trial)
            stop_sets.update(stops)
    fixed = sorted(stop_sets, key=lambda stops: (-len(stops), stops))[:MAX_BENCHMARKS // len(spec.seeds)]
    route_checks = tuple(benchmark(base.gis.matrix, stops, seed, spec.scenario.algorithms.aco)
                         for stops in fixed for seed in spec.seeds) if spec.kind == "baselines" else ()
    aggregates = {}
    differences = {}
    paired = {row.seed: row for row in rows if row.variant == variants[0].name}
    for variant in variants:
        group = [row for row in rows if row.variant == variant.name]
        aggregates[variant.name] = {key: summarize(row.metrics.get(key) if row.valid else None for row in group)
                                    for key in METRICS}
        if variant != variants[0]:
            differences[variant.name] = {key: summarize(_difference(row, paired[row.seed], key) for row in group)
                                         for key in METRICS}
    ranks = None
    if spec.kind != "robustness":
        replay = spec.kind == "prediction"
        feasibility = "realized_fully_served" if replay else "feasible"
        collection = "realized_collected_kg" if replay else "planned_collected_kg"
        comparable = [name for name, metrics in aggregates.items() if metrics[feasibility].n == len(spec.seeds)]
        ranks = tuple(sorted(comparable, key=lambda name: (-aggregates[name][feasibility].mean,
                                                            -aggregates[name][collection].mean,
                                                            aggregates[name]["distance_km"].mean, name)))
    packages = {name: version(name) for name in ("numpy", "pandas")}
    if base.planning.mode == "ann":
        packages["ann_inference_backend"] = "numpy-dense-v1"
        for name in ("keras", "scikit-learn", "joblib", "tensorflow-cpu", "tensorflow"):
            try:
                packages[name] = version(name)
            except PackageNotFoundError:
                continue
    manifest = {
        "protocol_version": "wasteflow-phase3-v1",
        "execution_mode": spec.scenario.mode,
        "spec": asdict(spec),
        "dataset": asdict(base.dataset.provenance),
        "matrix": asdict(base.gis.matrix.provenance),
        "directed_matrix_sha256": digest([base.gis.matrix.nodes, base.gis.matrix.rows]),
        "model_artifact": asdict(base.planning.provenance) if base.planning.mode == "ann" else None,
        "planning_demand_source": asdict(base.planning.provenance),
        "reference_demand_source": asdict(base.reference.provenance) if base.reference is not None else None,
        "packages": packages,
        "team_algorithm_hashes": {file: file_hash(ROOT / file) for file in (
            "GA/ga_algorithm.py", "ACO/src/aco/aco_algorithm.py", "ACO/src/aco/nearest_neighbor.py")},
        "scenario_fingerprint": digest([asdict(base.planning), asdict(base.reference) if base.reference else None,
                                        [asdict(truck) for truck in base.dataset.fleet]]),
        "variants": [{"id": v.name, "algorithms": asdict(v.algorithms), "fleet": [asdict(t) for t in v.inputs.dataset.fleet],
                      "forecast_error": v.error} for v in variants],
        "constraints": {"packing": "FillCapacity forward, reverse and separate-area packing", "depot": base.gis.matrix.depot_id,
                        "max_trip_candidates_per_truck_per_packing": MAX_TRIPS_PER_TRUCK,
                        "exact_max_stops": 8, "exact_max_comparisons": MAX_BENCHMARKS},
        "paired_baseline": variants[0].name,
        "metric_definitions": METRICS,
        "fixed_stop_sampling": {"eligible_unique": len(stop_sets), "selected": fixed if route_checks else [],
                                "rule": "Unique valid end-to-end stop sets, largest first, then lexical. Same stops and seed for all solvers."},
        "assumptions": ["Planned pickups cap simulated realized pickups. Routes, assignments, distance and costs remain frozen.",
                        "Stress variants are deterministic except forecast_error_uniform, which draws independent area multipliers U[0.8,1.2] with each trial seed.",
                        "Ranking prioritizes feasible fraction, then collected mass, then distance. Invalid trials are excluded from aggregates and ranking.",
                        "Exact results apply to fixed stop sets only. Fixture results use synthetic road distances."
                        if base.gis.matrix.provenance.kind == "fixture" else "Exact results apply to fixed stop sets only."],
    }
    invalid = any(not row.valid for row in rows)
    return Experiment(digest(manifest)[:20], "completed_with_invalid_trials" if invalid else "completed",
                      manifest, tuple(rows), aggregates, differences, ranks, route_checks)


def _difference(row: Trial, base: Trial, key: str) -> float | None:
    a, b = row.metrics.get(key), base.metrics.get(key)
    return a - b if a is not None and b is not None and row.valid and base.valid else None


def report_json(result: Experiment) -> str:
    from datetime import date
    return json.dumps(asdict(result), default=date.isoformat, indent=2, allow_nan=False) + "\n"


def report_csv(result: Experiment) -> str:
    stream = StringIO(newline="")
    writer = DictWriter(stream, ["experiment_id", "execution_mode", "variant", "seed", "state", "valid",
                                 "plan_sha256", "reason_codes", *METRICS], lineterminator="\n")
    writer.writeheader()
    for row in result.trials:
        writer.writerow(dict(experiment_id=result.experiment_id, execution_mode=result.manifest["execution_mode"],
                             variant=row.variant, seed=row.seed, state=row.state, valid=row.valid,
                             plan_sha256=row.plan_sha256, reason_codes="|".join(row.reason_codes), **row.metrics))
    return stream.getvalue()


def report_html(result: Experiment) -> str:
    metrics = ("feasible", "planned_collected_kg", "uncollected_kg", "distance_km", "estimated_cost_egp",
               "trip_count", "realized_collected_kg", "realized_uncollected_kg")
    header = "".join(f"<th scope='col'>{escape(metric)}</th>" for metric in metrics)
    data = []
    for variant, sums in result.aggregates.items():
        cells = "".join(f"<td>{sums[m].mean:.3f}</td>" if sums[m].mean is not None else "<td>Unavailable</td>" for m in metrics)
        data.append(f"<tr><th scope='row'>{escape(variant)}</th>{cells}</tr>")
    restrictions = "".join(f"<li>{escape(text)}</li>" for text in result.manifest["assumptions"])
    checks = result.fixed_trip_benchmarks
    exact = (f"<p>{len(checks)} fixed-stop trials. Maximum gaps were "
             f"{max(row.aco_gap_km for row in checks):.3f} km for ACO and "
             f"{max(row.nearest_neighbor_gap_km for row in checks):.3f} km for Nearest Neighbor.</p>"
             if checks else "")
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>WasteFlow experiment</title>"
        "<style>body{font:14px system-ui;margin:2rem;color:#17251c}table{border-collapse:collapse;width:100%}"
        "td,th{border-bottom:1px solid #bbb;padding:.4rem;text-align:left;overflow-wrap:anywhere}</style>"
        f"<h1>WasteFlow experiment {result.experiment_id}</h1><p>Mode {escape(result.manifest['execution_mode'])}. "
        f"Distance source {escape(result.manifest['matrix']['source'])}. {len(result.trials)} trials.</p>"
        "<h2>Trial means</h2>"
        f"<table><thead><tr><th scope='col'>Variant</th>{header}</tr></thead><tbody>{''.join(data)}</tbody></table>"
        f"{exact}"
        f"<h2>Assumptions</h2><ul>{restrictions}</ul></html>\n"
    )
