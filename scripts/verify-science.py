"""Audit the checked-in reports and live synthetic schedules with independent calculations."""
from argparse import ArgumentParser
from collections import defaultdict
from contextlib import chdir
import csv
from hashlib import sha256
from heapq import heappop, heappush
from itertools import pairwise, permutations
import json
from math import isclose
from pathlib import Path
from statistics import mean, stdev
import sys
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results" / "phase3"
DEPOT = "TRANSFER"
SMALL = dict(zip(
    ((a, b) for a in (DEPOT, "A1", "A2") for b in (DEPOT, "A1", "A2")),
    (0, 3, 5, 5, 0, 2, 4, 6, 0), strict=True,
))
FLEET = dict(zip(("T1", "T2", "T3", "T4"),
                 ((6000, 150, 22.5), (6000, 150, 22.5), (8000, 180, 28), (4000, 120, 18)), strict=True))
STUDIES = ("fixture/baselines", "ann_fixture/baselines", "ann_fixture/prediction",
           "ann_fixture/robustness", "ann_fixture/sensitivity")


def equal(actual, expected, tolerance=1e-8):
    assert isclose(actual, expected, rel_tol=0, abs_tol=tolerance), (actual, expected)


def ring_distances():
    """Solve shortest paths by graph traversal, independently of the production ring formulas."""
    nodes = (DEPOT, *(f"A{i}" for i in range(1, 9)))
    distances = {}
    for i, start in enumerate(nodes):
        queue = [(0, i)]
        seen = set()
        while queue:
            km, j = heappop(queue)
            if j in seen:
                continue
            seen.add(j)
            distances[start, nodes[j]] = km
            heappush(queue, (km + 1 + .25 * (j % 3), (j + 1) % len(nodes)))
            heappush(queue, (km + 1.5 + .25 * (j % 4), (j - 1) % len(nodes)))
    return distances


def route_length(route, matrix):
    return sum(matrix[pair] for pair in pairwise(route))


def audit_plan(result, matrix, fleet):
    required = {row["area_id"]: row["waste_kg"] for row in result["demand"]["values"]}
    owner = {area: row["truck_id"] for row in result["assignment"]["assignments"] for area in row["area_ids"]}
    collected = defaultdict(float)
    distance = defaultdict(float)
    trips = defaultdict(int)
    for t in result["plan"]["trips"]:
        truck = t["truck_id"]
        trips[truck] += 1
        assert t["index"] == trips[truck]
        assert t["departure_depot"] == t["return_depot"] == DEPOT and t["starting_load_kg"] == 0
        route = [DEPOT]
        load = 0
        for stop in t["stops"]:
            area, pickup = stop["area_id"], stop["pickup_kg"]
            assert owner[area] == truck and area not in route and pickup > 0
            route.append(area)
            load += pickup
            collected[area] += pickup
            equal(stop["load_after_kg"], load)
        assert 0 < load <= fleet[truck][0] + 1e-8
        equal(t["unloaded_kg"], load)
        route.append(DEPOT)
        legs = [(leg["origin"], leg["destination"], leg["distance_km"]) for leg in t["legs"]]
        assert legs == [(a, b, matrix[a, b]) for a, b in pairwise(route)]
        km = route_length(route, matrix)
        equal(t["distance_km"], km)
        distance[truck] += km

    for row in result["plan"]["uncollected"]:
        area, remainder = row["area_id"], row["waste_kg"]
        equal(required[area], collected[area] + remainder)
    demand, served = sum(required.values()), sum(collected.values())
    assert all(km <= fleet[truck][1] for truck, km in distance.items())
    report = result["validation"]
    assert report["valid"]
    actual = {
        "distance_km": sum(distance.values()), "trip_count": sum(trips.values()),
        "planning_demand_kg": demand, "planned_collected_kg": served, "uncollected_kg": demand - served,
        "coverage_pct": 100 * served / demand,
        "estimated_cost_egp": sum(km * fleet[truck][2] for truck, km in distance.items()),
        "capacity_utilization_pct": 100 * served / sum(count * fleet[truck][0] for truck, count in trips.items()),
    }
    for key, value in actual.items():
        equal(report[key], value)
    actual["truck_distance_km"] = dict(distance)
    return actual


def without_timings(value):
    if isinstance(value, dict):
        return {k: without_timings(v) for k, v in value.items() if k != "runtime_seconds"}
    if isinstance(value, list):
        return [without_timings(item) for item in value]
    return value


def audit_archives(ring, reproduced):
    results = {}
    for name in STUDIES:
        manifest = json.loads((ARCHIVE / f"{name}.json").read_text())
        if reproduced:
            rerun = json.loads((reproduced / f"{name}.json").read_text())
            assert without_timings(manifest) == without_timings(rerun), name
            assert (ARCHIVE / f"{name}.html").read_bytes() == (reproduced / f"{name}.html").read_bytes()
        with (ARCHIVE / f"{name}.csv").open(newline="") as stream:
            records = list(csv.DictReader(stream))
        if reproduced:
            with (reproduced / f"{name}.csv").open(newline="") as stream:
                assert without_timings(records) == without_timings(list(csv.DictReader(stream)))
        trials = {(row["variant"], row["seed"]): row for row in manifest["trials"]}
        seeds = sorted(manifest["manifest"]["spec"]["seeds"])
        assert len(records) == len(trials)
        for csv_row in records:
            trial = trials[csv_row["variant"], int(csv_row["seed"])]
            assert trial["valid"] and csv_row["plan_sha256"] == trial["plan_sha256"]
            metrics = trial["metrics"]
            equal(metrics["demand_kg"], metrics["planned_collected_kg"] + metrics["uncollected_kg"])
            if trial["reference"] is not None:
                reference = sum(row["waste_kg"] for row in trial["reference"])
                equal(reference, metrics["realized_collected_kg"] + metrics["realized_uncollected_kg"])
            for key, value in metrics.items():
                if value is not None:
                    equal(float(csv_row[key]), value)
        variants = {}
        for variant, aggregates in manifest["aggregates"].items():
            variants[variant] = {}
            for key, summary in aggregates.items():
                values = [trials[variant, seed]["metrics"].get(key) for seed in seeds]
                values = [value for value in values if value is not None]
                assert len(values) == summary["n"]
                if values:
                    equal(summary["mean"], mean(values))
                    if len(values) > 1:
                        equal(summary["sample_std"], stdev(values))
                    if key != "runtime_seconds":
                        variants[variant][key] = summary["mean"]
        baseline = manifest["manifest"]["paired_baseline"]
        for variant, differences in manifest["paired_differences_from_baseline"].items():
            for key, summary in differences.items():
                values = []
                for seed in seeds:
                    alternate = trials[variant, seed]["metrics"].get(key)
                    control = trials[baseline, seed]["metrics"].get(key)
                    if alternate is not None and control is not None:
                        values.append(alternate - control)
                assert summary["n"] == len(values)
                if values:
                    equal(summary["mean"], mean(values))
        matrix = ring if name.startswith("ann_fixture") else SMALL
        checks = manifest["fixed_trip_benchmarks"]
        for check in checks:
            best = min(route_length((DEPOT, *order, DEPOT), matrix) for order in permutations(check["stops"]))
            equal(check["exact"]["distance_km"], best)
            for method in ("aco", "nearest_neighbor"):
                tour = check[method]
                assert sorted(tour["route"][1:-1]) == sorted(check["stops"])
                km = route_length(tour["route"], matrix)
                equal(tour["distance_km"], km)
                equal(check[f"{method}_gap_km"], km - best)
        results[name] = {"id": manifest["experiment_id"], "trials": len(trials), "exact_checks": len(checks),
                         "mean_metrics": variants}
    return results


def request(base, path, payload=None, status=200):
    data = None if payload is None else json.dumps(payload).encode()
    call = Request(base + path, data, {"Content-Type": "application/json"} if data is not None else {})
    started = perf_counter()
    try:
        response = urlopen(call, timeout=60)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == status, (path, response.status, response.read())
        raw = response.read()
        elapsed = perf_counter() - started
        return (json.loads(raw) if response.headers.get_content_type() == "application/json" else raw), elapsed


def audit_live(base, matrix):
    base = base.rstrip("/")
    prefix = base + "/api/v1"

    def call(path, *args, **kwargs):
        return request(prefix, path, *args, **kwargs)[0]

    schema, _ = request(base, "/openapi.json")
    assert len(schema["paths"]) == 21
    health = call("/health")
    assert health["ann"]["ready"] and health["dataset"]["ready"]
    assert health["gis"]["code"] == "gis_manifest_missing"
    assert call("/ann/evaluation")["metrics"] is None
    blocked = call("/scenarios", {"scenario": {"mode": "ann", "day_type": "Weekday"}}, status=503)
    assert blocked["error"]["code"] == "gis_manifest_missing"
    bad = call("/scenarios", {"seed": -1}, status=422)
    assert bad["error"]["fields"][0]["location"] == ["body", "seed"]

    spec = {"mode": "ann_fixture", "day_type": "Weekday"}
    run, elapsed = request(prefix, "/scenarios", {"scenario": spec, "seed": 42}, 201)
    result = run["result"]
    audit = audit_plan(result, matrix, FLEET)
    assert audit["distance_km"] == 207.75 and audit["trip_count"] == 30
    route = "/runs/" + run["run_id"]
    assert call(route + "/validate", {}) == result["validation"]
    assert call(route)["result"] == result
    assert call(route + "/assignments") == result["assignment"]
    assert call(route + "/trips") == result["plan"]["trips"]
    first_trip = result["plan"]["trips"][0]
    assert call(f'{route}/trips/{first_trip["truck_id"]}/1') == first_trip
    assert call(route + "/geometry")["state"] == "unavailable"
    factors = {"provenance": "Illustrative QA arithmetic", "liters_per_100_km": 25, "egp_per_liter": 15, "kg_co2_per_liter": 2.68}
    estimate = call(route + "/environmental", {"factors": factors})["estimate"]
    for key, expected in (("fuel_liters", 51.9375), ("fuel_cost_egp", 779.0625), ("direct_co2_kg", 139.1925)):
        equal(estimate[key], expected)

    # Replay the already frozen plan from raw workbook targets, capping each pickup at demand remaining.
    from openpyxl import load_workbook

    workbook = load_workbook(ROOT / "Data" / "Smart_Municipal_Waste_Collection_Data_ANN_Ready.xlsx",
                             read_only=True, data_only=True)
    try:
        reference = {row[1]: float(row[10]) for row in workbook["Daily Waste Demand"].iter_rows(min_row=5, max_row=12, values_only=True)}
        features = [(row[0], row[2], row[3]) for row in
                    workbook["Areas Data"].iter_rows(min_row=6, max_row=13, values_only=True)]
    finally:
        workbook.close()
    total_reference = sum(reference.values())
    for trip in result["plan"]["trips"]:
        for stop in trip["stops"]:
            area = stop["area_id"]
            reference[area] = max(0, reference[area] - stop["pickup_kg"])
    equal(total_reference, 181541.37, .005)
    equal(sum(reference.values()), 2881.20, .005)

    fixture = call("/scenarios", {"scenario": {"mode": "fixture"}}, status=201)["result"]
    partial = call("/scenarios", {"scenario": {"mode": "fixture", "trucks": [{"truck_id": "T1", "max_range_km": 15}]}},
                   status=201)["result"]
    assert fixture["state"] == "completed" and partial["state"] == "partial"
    fixture_summary = audit_plan(fixture, SMALL, {"T1": (10, 17, 2)})
    partial_summary = audit_plan(partial, SMALL, {"T1": (10, 15, 2)})
    assert fixture_summary["distance_km"] == 17 and fixture_summary["capacity_utilization_pct"] == 80
    assert (partial_summary["planned_collected_kg"], partial_summary["uncollected_kg"]) == (10, 6)

    model = ROOT / "ANN" / "ANN_Deliverables"
    for line in (ROOT / "docs" / "ORIGINAL_SHA256SUMS.txt").read_text().splitlines():
        checksum, path = line.split("  ", 1)
        assert sha256((ROOT / path).read_bytes()).hexdigest() == checksum, path
    sys.path.insert(0, str(model))
    differences = []
    with chdir(model):
        from predict_waste import predict_waste

        for day in ("Weekday", "Weekend"):
            predictions = call("/predictions", {"day_type": day})
            by_area = {row["area_id"]: row["waste_kg"] for row in predictions["values"]}
            for area, population, area_km2 in features:
                original = predict_waste(population, area_km2, day, area)
                gap = abs(original - by_area[area])
                assert gap <= .01, (day, area, gap)
                differences.append(gap)
    return {"default_scenario": audit, "default_request_seconds": elapsed,
            "ann_loaded_before_default": health["ann_model_loaded"],
            "reference_kg": total_reference, "reference_uncollected_kg": sum(reference.values()),
            "fixture": fixture_summary, "partial_fixture": partial_summary, "illustrative_environment": estimate,
            "ann_inputs_checked": len(differences), "ann_max_absolute_difference_kg": max(differences)}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--api", help="Local FastAPI base URL")
    parser.add_argument("--reproduced", type=Path, help="Directory containing rerun reports in archive layout")
    args = parser.parse_args()
    ring = ring_distances()
    evidence = {"archives": audit_archives(ring, args.reproduced)}
    if args.api:
        evidence["live"] = audit_live(args.api, ring)
    print(json.dumps(evidence, indent=2))
