from dataclasses import replace
from math import fsum, inf, nextafter
import unittest

from GA.ga_algorithm import _estimate_trip_distance_km

from wasteflow.adapters import ga_matrix
from wasteflow.engine import optimize
from wasteflow.fixture import directed_fixture
from wasteflow.models import AreaDemand, Truck, WasteFlowError
from wasteflow.scheduling import MAX_TRIPS_PER_TRUCK
from wasteflow.validation import validate_plan


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.dataset, self.demand, self.gis = directed_fixture()

    def set_truck(self, **changes):
        self.dataset = replace(self.dataset, fleet=(replace(self.dataset.fleet[0], **changes),))

    def test_hand_calculated_multi_trip(self):
        outcome = optimize(self.dataset, self.demand, self.gis)
        first, second = outcome.plan.trips
        self.assertEqual(outcome.state, "completed")
        self.assertEqual(outcome.plan.assignments[0].area_ids, ("A1", "A2"))
        self.assertEqual((first.index, second.index), (1, 2))
        self.assertEqual(tuple(t.starting_load_kg for t in (first, second)), (0.0, 0.0))
        self.assertEqual(tuple(t.return_depot for t in (first, second)), ("TRANSFER", "TRANSFER"))
        self.assertEqual([(s.area_id, s.pickup_kg, s.load_after_kg) for s in first.stops], [("A1", 10, 10)])
        self.assertEqual([(s.area_id, s.pickup_kg, s.load_after_kg) for s in second.stops],
                         [("A1", 2, 2), ("A2", 4, 6)])
        self.assertEqual(tuple(leg.distance_km for leg in first.legs), (3.0, 5.0))
        self.assertEqual(tuple(leg.distance_km for leg in second.legs), (3.0, 2.0, 4.0))
        self.assertEqual((first.unloaded_kg, second.unloaded_kg), (10.0, 6.0))
        self.assertEqual(outcome.assignment.truck_estimates[0].estimated_distance_km, 18.0)
        self.assertEqual(len(outcome.assignment.convergence_history), 80)
        self.assertGreater(second.aco.iterations_run, 0)
        report = outcome.validation
        self.assertTrue(report.valid and report.feasible)
        self.assertEqual((report.planning_demand_kg, report.predicted_demand_kg), (16, None))
        self.assertEqual((report.planned_collected_kg, report.uncollected_kg, report.coverage_pct), (16, 0, 100))
        self.assertEqual((report.distance_km, report.estimated_cost_egp, report.capacity_utilization_pct), (17, 34, 80))
        self.assertEqual(report.trucks[0].distance_km, 17)

    def test_directed_adapter_reads_origin(self):
        matrix = self.gis.matrix
        self.assertEqual((matrix.distance("A1", "A2"), matrix.distance("A2", "A1")), (2, 6))
        adapter = ga_matrix(matrix)
        self.assertEqual(_estimate_trip_distance_km(["A1", "A2"], adapter), 9)
        self.assertEqual(_estimate_trip_distance_km(["A2", "A1"], adapter), 16)

    def test_range_limits_realized_trips(self):
        self.set_truck(max_range_km=15)
        outcome = optimize(self.dataset, self.demand, self.gis)
        report = outcome.validation
        self.assertEqual(outcome.state, "partial")
        self.assertTrue(report.valid)
        self.assertFalse(report.feasible)
        self.assertEqual((report.trip_count, report.distance_km, report.range_violations), (1, 8, 0))
        self.assertEqual((report.planned_collected_kg, report.uncollected_kg, report.coverage_pct), (10, 6, 62.5))
        self.assertEqual({d.area_id: d.waste_kg for d in outcome.plan.uncollected}, {"A1": 2, "A2": 4})
        self.assertIn("daily_range_limited", {r.code for r in outcome.plan.reasons})

    def test_range_too_short_for_any_trip(self):
        self.set_truck(max_range_km=7)
        outcome = optimize(self.dataset, self.demand, self.gis)
        self.assertEqual((outcome.state, outcome.validation.uncollected_kg), ("unserved", 16))
        self.assertIn("daily_range_limited", {reason.code for reason in outcome.plan.reasons})

    def test_two_trucks_have_independent_daily_range_and_cost(self):
        first = replace(self.dataset.fleet[0], max_range_km=16)
        second = Truck("T2", 4, 2, 9, True, "Active")
        dataset = replace(self.dataset, fleet=(first, second))
        outcome = optimize(dataset, self.demand, self.gis)
        self.assertTrue(outcome.validation.feasible)
        self.assertEqual(outcome.validation.distance_km, 25)
        self.assertEqual(outcome.validation.estimated_cost_egp, 50)
        self.assertEqual([(m.truck_id, m.planned_collected_kg, m.distance_km, m.trip_count)
                          for m in outcome.validation.trucks], [("T1", 12, 16, 2), ("T2", 4, 9, 1)])

    def test_inactive_and_empty_fleet(self):
        for fleet in ((), (replace(self.dataset.fleet[0], active=False, status="Maintenance"),)):
            with self.subTest(fleet=fleet):
                outcome = optimize(replace(self.dataset, fleet=fleet), self.demand, self.gis)
                self.assertEqual(outcome.state, "unserved")
                self.assertEqual(outcome.plan.assignments, ())
                self.assertEqual(outcome.validation.uncollected_kg, 16)
                self.assertIn("no_active_trucks", {reason.code for reason in outcome.plan.reasons})

    def test_zero_demand(self):
        demand = replace(self.demand, values=(AreaDemand("A1", 0), AreaDemand("A2", 0)))
        outcome = optimize(self.dataset, demand, self.gis)
        self.assertEqual(outcome.state, "completed")
        self.assertEqual(outcome.plan.trips, ())
        self.assertEqual(outcome.validation.coverage_pct, 100)
        self.assertIsNone(outcome.validation.capacity_utilization_pct)
        self.assertIsNone(outcome.assignment.ga_estimates)

    def test_tiny_entirely_unserved_quantity_is_incomplete(self):
        self.set_truck(max_range_km=0)
        demand = replace(self.demand, values=(AreaDemand("A1", 1e-10), AreaDemand("A2", 0)))
        outcome = optimize(self.dataset, demand, self.gis)
        self.assertEqual(outcome.state, "unserved")
        self.assertFalse(outcome.validation.feasible)
        self.assertEqual(outcome.validation.uncollected_kg, 1e-10)

    def test_replay_detects_range_when_plan_is_tampered_or_constraints_change(self):
        planned = optimize(self.dataset, self.demand, self.gis)
        self.set_truck(max_range_km=15)
        result = validate_plan(planned.plan, self.demand, self.dataset.fleet, self.gis.matrix)
        self.assertEqual(result.range_violations, 1)
        self.assertEqual(result.trucks[0].range_violation_km, 2)
        self.assertFalse(result.valid or result.feasible)

    def test_replay_checks_claims_instead_of_using_plan_totals(self):
        plan = optimize(self.dataset, self.demand, self.gis).plan
        first, second = plan.trips
        bad_leg = replace(first.legs[0], distance_km=5)
        bad_stop = replace(first.stops[0], pickup_kg=11, load_after_kg=10)
        corrupted = replace(first, starting_load_kg=1, return_depot="A2", distance_km=99,
                            legs=(bad_leg, *first.legs[1:]), stops=(bad_stop,))
        report = validate_plan(replace(plan, trips=(corrupted, second)), self.demand,
                               self.dataset.fleet, self.gis.matrix)
        expected = {"invalid_depot_cycle", "invalid_legs", "invalid_leg_distance", "invalid_trip_distance",
                    "invalid_load_transition", "invalid_unload", "capacity_exceeded", "mass_not_conserved"}
        self.assertTrue(expected <= {issue.code for issue in report.issues})
        self.assertEqual(report.capacity_violations, 1)
        self.assertEqual(report.distance_km, 14)  # broken first route is 3 + 2, then 9
        self.assertFalse(report.feasible)

    def test_replay_rejects_missing_uncollected_and_allocation(self):
        plan = optimize(self.dataset, self.demand, self.gis).plan
        replaced = replace(plan, uncollected=(), assignments=())
        report = validate_plan(replaced, self.demand, self.dataset.fleet, self.gis.matrix)
        self.assertFalse(report.valid)
        self.assertTrue({"invalid_uncollected", "missing_assignment", "invalid_stop"} <= {i.code for i in report.issues})

    def test_seeded_run_reproducible(self):
        first = optimize(self.dataset, self.demand, self.gis, seed=77)
        second = optimize(self.dataset, self.demand, self.gis, seed=77)
        self.assertEqual(replace(first, runtime_seconds=0), replace(second, runtime_seconds=0))

    def test_unknown_cost_is_never_reported_as_egp(self):
        self.set_truck(cost_per_km_egp=None)
        result = optimize(self.dataset, self.demand, self.gis)
        self.assertEqual(result.assignment.ga_objective, "distance_surrogate")
        self.assertNotIn("total_cost_egp", result.assignment.ga_estimates)
        self.assertIsNone(result.validation.estimated_cost_egp)

    def test_fixture_sources_cannot_mix_and_seed_is_bounded(self):
        for seed in (-1, 2**32, True):
            with self.subTest(seed=seed), self.assertRaisesRegex(WasteFlowError, "Seed"):
                optimize(self.dataset, self.demand, self.gis, seed)
        dataset = replace(self.dataset, provenance=replace(self.dataset.provenance, kind="workbook"))
        with self.assertRaisesRegex(WasteFlowError, "Fixture demand"):
            optimize(dataset, self.demand, self.gis)

    def test_trip_search_is_bounded_and_preserves_remainder(self):
        self.set_truck(capacity_kg=1.0, max_range_km=10000)
        demand = replace(self.demand, values=(AreaDemand("A1", 1000), AreaDemand("A2", 0)))
        result = optimize(self.dataset, demand, self.gis)
        self.assertEqual(result.validation.trip_count, MAX_TRIPS_PER_TRUCK)
        self.assertEqual(fsum(t.unloaded_kg for t in result.plan.trips), MAX_TRIPS_PER_TRUCK)
        self.assertEqual(result.validation.uncollected_kg, 1000 - MAX_TRIPS_PER_TRUCK)
        self.assertIn("trip_search_limit", {issue.code for issue in result.plan.reasons})
        self.assertEqual(result.state, "partial")
        self.assertFalse(result.validation.feasible)

    def test_trip_limit_boundary_blocks_even_one_float_step_of_unserved_demand(self):
        self.set_truck(capacity_kg=1.0, max_range_km=10000)
        limit = float(MAX_TRIPS_PER_TRUCK)
        for quantity in (limit, nextafter(limit, inf)):
            with self.subTest(quantity=quantity):
                demand = replace(self.demand, values=(AreaDemand("A1", quantity), AreaDemand("A2", 0)))
                result = optimize(self.dataset, demand, self.gis)
                self.assertTrue(result.validation.valid)
                self.assertEqual(result.validation.trip_count, MAX_TRIPS_PER_TRUCK)
                self.assertEqual(result.validation.uncollected_kg, quantity - limit)
                if quantity == limit:
                    self.assertEqual(result.state, "completed")
                    self.assertTrue(result.validation.feasible)
                else:
                    self.assertEqual(result.state, "partial")
                    self.assertFalse(result.validation.feasible)
                    self.assertIn("trip_search_limit", {issue.code for issue in result.plan.reasons})
                    self.assertIn("uncollected_demand", {issue.code for issue in result.plan.reasons})
                    replay = validate_plan(replace(result.plan, reasons=()), demand, self.dataset.fleet, self.gis.matrix)
                    self.assertFalse(replay.feasible)
