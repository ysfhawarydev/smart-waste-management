from contextlib import contextmanager
from csv import DictReader, DictWriter
from dataclasses import asdict, replace
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from math import inf
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from wasteflow.adapters import ARTIFACTS
from wasteflow.analytics import (
    AreaScale, FuelFactors, Scenario, TruckChange, benchmark, environmental_comparison, exact_tour, prepare,
    replay_reference, route_km,
)
from wasteflow.ann_analysis import TRAINING_CANDIDATES, ann_explain, evaluate_ann, plan_explain
from wasteflow.experiments import ExperimentSpec, report_csv, report_html, report_json, run_experiment, summarize
from wasteflow.fixture import directed_fixture
from wasteflow.loaders import file_hash
from wasteflow.models import AreaDemand, DirectedMatrix, PlanningDemand, Provenance, Truck, WasteFlowError
from wasteflow.service import WasteFlowService
from wasteflow.settings import ACOSettings, Algorithms, GASettings


class ScienceTests(unittest.TestCase):
    def setUp(self):
        self.service = WasteFlowService()

    def test_asymmetric_oracle_independent_known_result(self):
        source = Provenance("fixture", "Hand-checked abstract route costs")
        matrix = DirectedMatrix(("TRANSFER", "A1", "A2", "A3"),
                                ((0, 1, 2, 10), (10, 0, 100, 1), (10, 1, 0, 1), (1, 10, 10, 0)), source)
        result = benchmark(matrix, ("A3", "A2", "A1"), 42)
        self.assertEqual(result.exact.route, ("TRANSFER", "A2", "A1", "A3", "TRANSFER"))
        self.assertEqual(result.exact.distance_km, 5)
        self.assertEqual(result.nearest_neighbor.distance_km, 22)
        self.assertEqual(result.nearest_neighbor_gap_km, 17)
        self.assertEqual(result.nearest_neighbor_gap_pct, 340)
        self.assertEqual(result.aco.distance_km, route_km(matrix, result.aco.route))
        self.assertTrue(result.aco_convergence_km)
        self.assertEqual(tuple(sorted(result.aco_convergence_km, reverse=True)), result.aco_convergence_km)
        self.assertEqual(result.aco_convergence_km[-1], result.aco.distance_km)

    def test_oracle_empty_single_equal_cost_and_zero_denominator(self):
        matrix = directed_fixture()[2].matrix
        self.assertEqual(exact_tour(matrix, ()).route, ("TRANSFER",))
        self.assertEqual(exact_tour(matrix, ("A1",)).distance_km, 8)
        self.assertEqual(exact_tour(matrix, ("A1", "A2")).distance_km, 9)
        flat = replace(matrix, rows=((0, 1, 1), (1, 0, 1), (1, 1, 0)))
        self.assertEqual(exact_tour(flat, ("A2", "A1")).route, ("TRANSFER", "A1", "A2", "TRANSFER"))
        self.assertIsNone(benchmark(matrix, (), 0).aco_gap_pct)
        with self.assertRaises(WasteFlowError):
            exact_tour(matrix, ("A1", "A1"))

    def test_four_arms_share_demand_policy_and_exact_stop_sets(self):
        spec = ExperimentSpec(seeds=(7, 8))
        first, second = (run_experiment(self.service, spec) for _ in range(2))
        self.assertEqual(first.experiment_id, second.experiment_id)
        self.assertEqual([r.plan_sha256 for r in first.trials], [r.plan_sha256 for r in second.trials])
        self.assertEqual(len({(r.variant, r.seed) for r in first.trials}), 8)
        self.assertTrue(all(r.valid and r.metrics["demand_kg"] == 16 for r in first.trials))
        self.assertTrue(all(r.metrics["distance_km"] == 17 for r in first.trials))
        for route in first.fixed_trip_benchmarks:
            self.assertEqual(set(route.stops), set(route.aco.route) - {"TRANSFER"})
            self.assertEqual(set(route.stops), set(route.nearest_neighbor.route) - {"TRANSFER"})
        self.assertEqual(first.paired_differences_from_baseline["ga+aco"]["distance_km"].mean, 0)

    def test_infeasible_low_distance_does_not_win(self):
        base = prepare(self.service, Scenario())
        fleet = (*base.dataset.fleet, Truck("T2", 10, 2, 0, True, "Active"))
        with patch("wasteflow.experiments.prepare", return_value=replace(base, dataset=replace(base.dataset, fleet=fleet))):
            result = run_experiment(self.service, ExperimentSpec(seeds=(42,)))
        rr = result.aggregates["round_robin+nearest_neighbor"]
        ga = result.aggregates["ga+aco"]
        self.assertEqual((rr["distance_km"].mean, rr["planned_collected_kg"].mean), (16, 12))
        self.assertEqual((ga["distance_km"].mean, ga["planned_collected_kg"].mean), (17, 16))
        self.assertLess(result.ranking.index("ga+aco"), result.ranking.index("round_robin+nearest_neighbor"))

    def test_frozen_reference_replay(self):
        spec = Scenario(demand_multiplier=.5)
        data = prepare(self.service, spec)
        run = data.run(spec.algorithms, 42)
        before = asdict(run.result.plan)
        baseline = prepare(self.service, Scenario()).planning
        realized = replay_reference(run, baseline)
        self.assertEqual((realized.collected_kg, realized.uncollected_kg, realized.coverage_pct), (8, 8, 50))
        self.assertEqual(asdict(run.result.plan), before)
        self.assertEqual(run.result.validation.distance_km, 9)

    def test_scenario_isolation_zero_and_invalid_parameters(self):
        base = prepare(self.service, Scenario())
        saved = asdict(base.run(Algorithms(), 42).result.plan)
        spec = Scenario(areas=(AreaScale("A1", 0),), trucks=(TruckChange("T1", capacity_kg=4, max_range_km=9),))
        changed = prepare(self.service, spec)
        self.assertEqual(changed.planning.by_area(), {"A1": 0, "A2": 4})
        self.assertEqual(changed.run(spec.algorithms, 42).result.validation.distance_km, 9)
        self.assertEqual(asdict(base.run(Algorithms(), 42).result.plan), saved)
        zero = Scenario(demand_multiplier=0)
        self.assertEqual(prepare(self.service, zero).run(zero.algorithms, 42).result.validation.coverage_pct, 100)
        for invalid in (lambda: ACOSettings(n_ants=0), lambda: GASettings(mutation_rate=inf),
                        lambda: Scenario(demand_multiplier=-1), lambda: ExperimentSpec(seeds=(1, 1)),
                        lambda: prepare(self.service, Scenario(trucks=(TruckChange("T9", active=False),)))):
            with self.assertRaises(WasteFlowError):
                invalid()
        with self.assertRaisesRegex(WasteFlowError, "GIS|gis"):
            prepare(WasteFlowService(gis_manifest=Path("/tmp/wasteflow-test-missing-gis-manifest.json")), Scenario("reference"))

    def test_statistical_counts_missing_values_and_zero_variance(self):
        item = summarize([1, 1, 4, None, inf])
        self.assertEqual((item.n, item.unavailable, item.mean, item.median, item.minimum, item.maximum),
                         (3, 2, 2, 1, 1, 4))
        self.assertAlmostEqual(item.sample_std, 3**.5)
        self.assertEqual(summarize([0, 0]).sample_std, 0)
        self.assertIsNone(summarize([0]).sample_std)
        self.assertIsNone(summarize([None]).mean)

    def test_stress_and_sensitivity_report_paired_degradation(self):
        result = run_experiment(self.service, ExperimentSpec(kind="robustness", seeds=(42,)))
        stress = {r.variant: r for r in result.trials}
        self.assertEqual(stress["outage_T1"].metrics["uncollected_kg"], 16)
        self.assertEqual(stress["outage_T1"].metrics["feasible"], 0)
        noisy = stress["forecast_error_uniform"]
        self.assertEqual(sum(r.waste_kg for r in noisy.reference), 16)
        self.assertTrue(all(.8 <= factor <= 1.2 for factor in noisy.simulated_error_multipliers.values()))
        self.assertIsNone(result.ranking)
        sensitivity = run_experiment(self.service, ExperimentSpec(kind="sensitivity", seeds=(42,),
                                                                parameter="aco.n_ants", levels=(2, 16)))
        self.assertEqual([v["algorithms"]["aco"]["n_ants"] for v in sensitivity.manifest["variants"]], [10, 2, 16])

    def test_environmental_cost_and_compatibility(self):
        base = prepare(self.service, Scenario())
        run = base.run(Algorithms(), 42)
        factors = FuelFactors("Illustrative test inputs", 20, 15, 2.5)
        report = environmental_comparison(run, run, factors)
        self.assertEqual(report["estimate"].fuel_liters, 3.4)
        self.assertEqual(report["estimate"].fuel_cost_egp, 51)
        self.assertEqual(report["estimate"].direct_co2_kg, 8.5)
        self.assertEqual(report["comparison"]["fuel_liters"], 0)
        self.assertIsNone(environmental_comparison(run, None, FuelFactors("Unavailable rates"))["estimate"].fuel_liters)
        changed = prepare(self.service, Scenario(demand_multiplier=.5)).run(Algorithms(), 42)
        with self.assertRaises(WasteFlowError):
            environmental_comparison(run, changed, factors)

    def test_reports_agree_with_computed_trials_and_manifest(self):
        report = run_experiment(self.service, ExperimentSpec(seeds=(10,)))
        data = json.loads(report_json(report))
        rows = list(DictReader(StringIO(report_csv(report))))
        self.assertEqual(data["experiment_id"], report.experiment_id)
        self.assertEqual(len(rows), len(data["trials"]))
        for exported, trial in zip(rows, data["trials"], strict=True):
            self.assertEqual(exported["variant"], trial["variant"])
            self.assertEqual(float(exported["distance_km"]), trial["metrics"]["distance_km"])
            self.assertEqual(exported["execution_mode"], "fixture")
        self.assertIn(report.experiment_id, report_html(report))
        self.assertIn("fixed-stop", report_html(report))

    def test_plan_explanation_reports_real_convergence_and_allocation(self):
        route = prepare(self.service, Scenario()).run(Algorithms(), 42)
        report = plan_explain(route)
        self.assertEqual(len(report["ga_convergence"]), 80)
        self.assertEqual(report["assignment_diagnostics"][0]["scheduled_kg"], 16)
        aco = report["trips"][1]["aco"]
        self.assertEqual(len(aco.best_distance_by_iteration_km), aco.iterations_run)
        self.assertGreater(aco.iterations_run, 0)


@contextmanager
def evaluation_fixture():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        with TRAINING_CANDIDATES.open(encoding="utf-8-sig", newline="") as stream:
            reader = DictReader(stream)
            header = reader.fieldnames
            train = [next(reader) for _ in range(16)]
        for name, rows in (("train", train), ("test", [dict(train[0], record_id="TEST-01", date="2030-01-01", waste_kg=100)])):
            with (root / f"{name}.csv").open("w", newline="") as stream:
                writer = DictWriter(stream, header)
                writer.writeheader()
                writer.writerows(rows)
        manifest = root / "manifest.json"
        config = {"source": "Test-only records", "data_status": "synthetic test fixture",
                  "independence_evidence": "Unit-test evidence stand-in", "common_training_attested": True,
                  "model_artifact_sha256": sha256("".join(ARTIFACTS.values()).encode()).hexdigest()}
        for label in ("train", "test"):
            config[f"{label}_csv"] = f"{label}.csv"
            config[f"{label}_sha256"] = file_hash(root / f"{label}.csv")
        manifest.write_text(json.dumps(config))
        yield manifest, config


class ANNAnalysisTests(unittest.TestCase):
    def test_no_valid_documented_split_is_explicit(self):
        with patch.dict("os.environ", {"WASTEFLOW_ANN_EVALUATION": ""}):
            self.assertIsNone(evaluate_ann(WasteFlowService())["metrics"])

    def test_attested_split_gates_scores_and_checks_overlap(self):
        service = WasteFlowService()
        model = PlanningDemand("ann", (AreaDemand("A1", 110),), Provenance("ann", "Mock prediction"), "Weekday")
        with evaluation_fixture() as (path, config):
            with patch.object(service.ann, "predict", return_value=model):
                result = evaluate_ann(service, path)
            self.assertEqual(result["metrics"]["ann"], {"mae_kg": 10, "rmse_kg": 10})
            self.assertEqual(set(result["metrics"]), {"ann", "mean", "linear_regression"})
            config.update(test_csv=config["train_csv"], test_sha256=config["train_sha256"])
            path.write_text(json.dumps(config))
            with self.assertRaisesRegex(WasteFlowError, "disjoint"):
                evaluate_ann(service, path)

    def test_actual_ann_perturbation_and_paired_replay_on_labeled_fixture(self):
        service = WasteFlowService()
        explain = ann_explain(service, "A1", "Weekday", "population", (.9, 1, 1.1))
        self.assertEqual(explain["observations"][1]["difference_kg"], 0)
        self.assertEqual([row["units"] for row in explain["architecture"] if "units" in row], [16, 8, 1])
        result = run_experiment(service, ExperimentSpec(Scenario("ann_fixture", "Weekday", date(2025, 9, 1)),
                                                        "prediction", seeds=(42,)))
        self.assertEqual(result.manifest["matrix"]["kind"], "fixture")
        self.assertEqual(result.manifest["model_artifact"]["kind"], "ann")
        self.assertEqual(result.trials[0].reference, result.trials[1].reference)
        self.assertNotEqual(result.trials[0].planning, result.trials[1].planning)
        self.assertTrue(all(r.valid for r in result.trials))
