from csv import DictReader
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from wasteflow.api import create_app
from wasteflow.service import WasteFlowService


class AnalyticsAPITests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        service = WasteFlowService(gis_manifest=Path(directory) / "missing.json")
        self.client = self.enterContext(TestClient(create_app(service)))
        self.enterContext(patch.dict("os.environ", {"WASTEFLOW_ANN_EVALUATION": ""}))

    def test_experiment_and_all_reports(self):
        response = self.client.post("/api/v1/experiments", json={"seeds": [42]})
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        root = f"/api/v1/experiments/{body['experiment_id']}"
        self.assertEqual(self.client.get(root).json(), body)
        for suffix in ("json", "csv", "html"):
            response = self.client.get(f"{root}/report/{suffix}")
            self.assertEqual(response.status_code, 200)
            self.assertIn(f".{suffix}", response.headers["content-disposition"])
            if suffix == "json":
                self.assertEqual(json.loads(response.content), body)
            elif suffix == "csv":
                self.assertEqual(len(list(DictReader(StringIO(response.text)))), 4)
            else:
                self.assertIn(body["experiment_id"], response.text)

    def test_scenario_explanation_benchmark_and_fuel(self):
        scenario = self.client.post("/api/v1/scenarios", json={"seed": 42, "scenario": {"demand_multiplier": 1}})
        self.assertEqual(scenario.status_code, 201, scenario.text)
        run = scenario.json()["run_id"]
        explanation = self.client.get(f"/api/v1/runs/{run}/explainability").json()
        self.assertEqual(explanation["assignment_diagnostics"][0]["scheduled_kg"], 16)
        self.assertTrue(explanation["trips"][1]["aco"]["best_distance_by_iteration_km"])
        exact = self.client.post("/api/v1/benchmarks/exact", json={"stops": ["A1", "A2"]})
        self.assertEqual(exact.status_code, 200, exact.text)
        self.assertEqual(exact.json()["exact"]["distance_km"], 9)
        report = self.client.post(f"/api/v1/runs/{run}/environmental",
                                  json={"factors": {"liters_per_100_km": 20, "provenance": "Test assumption"}})
        self.assertEqual(report.status_code, 200, report.text)
        self.assertEqual(report.json()["estimate"]["fuel_liters"], 3.4)
        self.assertIsNone(report.json()["estimate"]["direct_co2_kg"])

    def test_api_bounds_missing_gis_and_evaluation_gate(self):
        result = self.client.get("/api/v1/ann/evaluation")
        self.assertEqual(result.json()["state"], "unavailable")
        for url, request, status in (
            ("scenarios", {"scenario": {"mode": "reference"}}, 503),
            ("scenarios", {"scenario": {"demand_multiplier": -1}}, 422),
            ("scenarios", {"scenario": {"areas": [{"area_id": "A2", "multiplier": 0}, {"area_id": "A2", "multiplier": 1}]}}, 422),
            ("experiments", {"seeds": [True]}, 422),
            ("experiments", {"seeds": list(range(13))}, 422),
            ("experiments", {"kind": "sensitivity", "parameter": "ga.generations", "levels": [200]}, 422),
            ("benchmarks/exact", {"stops": ["A1", "A1"]}, 422),
        ):
            with self.subTest(url=url, request=request):
                response = self.client.post(f"/api/v1/{url}", json=request)
                self.assertEqual(response.status_code, status, response.text)
                self.assertIn("error", response.json())

    def test_sensitivity_and_perturbation_endpoints(self):
        response = self.client.post("/api/v1/experiments",
                                    json={"kind": "sensitivity", "seeds": [42], "parameter": "aco.n_ants", "levels": [2]})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(len(response.json()["trials"]), 2)
        response = self.client.post("/api/v1/ann/explainability", json={
            "area_id": "A1", "day_type": "Weekend", "feature": "area_km2", "multipliers": [.9, 1],
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["observations"][-1]["difference_kg"], 0)
