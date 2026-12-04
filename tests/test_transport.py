from dataclasses import replace
from importlib.util import find_spec
import json
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from wasteflow.fixture import directed_fixture
from wasteflow.loaders import ROOT
from wasteflow.models import GISPoint, OptimizationResult, Provenance, RoadGeometry, WasteFlowError
from wasteflow.service import RunOptions, WasteFlowService, run_geometry


class CLITests(unittest.TestCase):
    def command(self, *args):
        return run([sys.executable, "-m", "wasteflow", *args], cwd=ROOT, text=True, capture_output=True)

    def test_fixture_cli(self):
        result = self.command("run", "--mode", "fixture", "--seed", "78")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual((payload["state"], payload["seed"], payload["validation"]["distance_km"]),
                         ("completed", 78, 17))
        self.assertEqual(payload["demand"]["provenance"]["kind"], "fixture")

    def test_cli_errors_are_structured(self):
        for flags, code in (
            (("run", "--mode", "fixture", "--seed", "-1"), "invalid_seed"),
            (("run", "--mode", "fixture", "--day-type", "Weekday"), "unexpected_day_type"),
            (("run", "--mode", "ann"), "day_type_required"),
            (("run", "--bad-flag"), "invalid_arguments"),
        ):
            with self.subTest(flags=flags):
                result = self.command(*flags)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stderr)["error"]["code"], code)

    def test_geometry_outputs_only_matching_direction(self):
        run_result = WasteFlowService().run(RunOptions("fixture"))
        self.assertEqual(run_geometry(run_result).state, "unavailable")
        points = (GISPoint("TRANSFER", 0, 0), GISPoint("A1", 1, 0), GISPoint("A2", 2, 0))
        road = RoadGeometry("A1", "TRANSFER", ((1, 0), (0, 0)))
        gis = replace(run_result.gis, points=points, roads=(road,))
        geometry = run_geometry(replace(run_result, gis=gis))
        self.assertEqual(geometry.state, "partial")
        self.assertIsNone(geometry.trips[0].legs[0].coordinates)
        self.assertEqual(geometry.trips[0].legs[1].coordinates, ((1, 0), (0, 0)))


class ServiceWiringTests(unittest.TestCase):
    def test_ann_planning_uses_provider_output_and_surfaces_provider_failure(self):
        dataset, demand, gis = directed_fixture()
        service = WasteFlowService()
        service.dataset = replace(dataset, provenance=Provenance("workbook", "Synthetic test stand-in"))
        service.gis = replace(gis, matrix=replace(gis.matrix, provenance=Provenance("gis", "Synthetic test stand-in")))
        predictions = replace(demand, mode="ann", provenance=Provenance("ann", "Mocked prediction payload"),
                              day_type="Weekday")
        options = RunOptions("ann", day_type="Weekday")
        with patch.object(service.ann, "predict", return_value=predictions) as predict:
            result = service.run(options).result
            predict.assert_called_once_with(dataset.areas, "Weekday")
        self.assertEqual(result.validation.predicted_demand_kg, 16)
        self.assertEqual(result.validation.distance_km, 17)
        error = WasteFlowError("ann_prediction_failed", "Mock failure.", 503)
        with patch.object(service.ann, "predict", side_effect=error):
            with self.assertRaisesRegex(WasteFlowError, "Mock failure"):
                service.run(options)


@unittest.skipUnless(find_spec("pydantic"), "Pydantic is unavailable")
class SchemaTests(unittest.TestCase):
    def test_payload_contract_and_roundtrip(self):
        from pydantic import TypeAdapter, ValidationError
        from wasteflow.api_schemas import PredictionRequest, RunRequest

        self.assertEqual(PredictionRequest.model_validate({"day_type": "Weekday"}).day_type, "Weekday")
        for data in ({"mode": "auto"}, {"mode": "fixture", "seed": True}, {"seed": -1},
                     {"seed": 2**32}, {"mode": "fixture", "unknown_field": 1}):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                RunRequest.model_validate(data)
        adapter = TypeAdapter(OptimizationResult)
        result = WasteFlowService().run(RunOptions("fixture")).result
        self.assertIn("validation", adapter.json_schema()["properties"])
        self.assertEqual(adapter.validate_json(adapter.dump_json(result)), result)


@unittest.skipUnless(find_spec("fastapi") and find_spec("httpx"), "FastAPI and HTTPX are unavailable")
class APITests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from wasteflow.api import create_app

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.service = WasteFlowService(gis_manifest=Path(directory.name) / "missing.json",
                                        artifact_dir=Path(directory.name))
        self.client = self.enterContext(TestClient(create_app(self.service)))

    def test_readiness_and_metadata(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["ann_run_ready"])
        self.assertTrue(response.json()["fixture_run_ready"])
        self.assertEqual(len(self.client.get("/api/v1/dataset").json()["areas"]), 8)
        self.assertEqual(len(self.client.get("/api/v1/fleet").json()["trucks"]), 4)
        self.assertEqual(self.client.get("/api/v1/dataset?mode=fixture").json()["provenance"]["kind"], "fixture")
        self.assertIn("/api/v1/runs/{run_id}", self.client.get("/openapi.json").json()["paths"])

    def test_history_returns_ordered_workbook_records_for_selected_area(self):
        response = self.client.get("/api/v1/dataset/history", params={"area_id": "A1"})
        self.assertEqual(response.status_code, 200, response.text)
        rows = response.json()
        source = sorted((row for row in self.service.dataset.historical if row.area_id == "A1"),
                        key=lambda row: row.date)
        self.assertTrue(rows)
        self.assertEqual([(row["area_id"], row["date"], row["waste_kg"], row["data_status"]) for row in rows],
                         [(row.area_id, row.date.isoformat(), row.waste_kg, row.data_status) for row in source])
        absent = self.client.get("/api/v1/dataset/history", params={"area_id": "A9"})
        self.assertEqual(absent.status_code, 404)
        self.assertEqual(absent.json()["error"]["code"], "unknown_area")

    def test_create_read_assignments_trips_geometry_and_replay(self):
        response = self.client.post("/api/v1/runs", json={"mode": "fixture", "seed": 42})
        self.assertEqual(response.status_code, 201, response.text)
        created = response.json()
        base = f"/api/v1/runs/{created['run_id']}"
        self.assertEqual(self.client.get(base).json(), created)
        self.assertEqual(created["result"]["state"], "completed")
        self.assertEqual(created["result"]["validation"]["distance_km"], 17)
        self.assertEqual(self.client.get(base + "/assignments").json()["assignments"][0]["area_ids"], ["A1", "A2"])
        self.assertEqual(len(self.client.get(base + "/trips").json()), 2)
        self.assertEqual(self.client.get(base + "/trips/T1/2").json()["unloaded_kg"], 6)
        self.assertEqual(self.client.get(base + "/geometry").json()["state"], "unavailable")
        self.assertEqual(self.client.post(base + "/validate").json(), created["result"]["validation"])

    def test_errors_and_missing_dependencies(self):
        cases = (
            ("post", "/api/v1/runs", {"mode": "fixture", "seed": -1}, 422, "invalid_request"),
            ("post", "/api/v1/runs", {"mode": "ann"}, 422, "day_type_required"),
            ("post", "/api/v1/runs", {"mode": "reference"}, 503, "gis_manifest_missing"),
            ("post", "/api/v1/predictions", {"day_type": "Weekday"}, 503, "ann_artifact_missing"),
            ("get", f"/api/v1/runs/{uuid4()}", None, 404, "run_not_found"),
        )
        for method, url, body, status, code in cases:
            with self.subTest(code=code):
                response = self.client.request(method, url, json=body)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)


class RealIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.service = WasteFlowService.from_env()

    def require_ann(self):
        try:
            self.service.ann.preflight()
        except WasteFlowError as exc:
            if exc.code == "ann_dependency_missing":
                self.skipTest(str(exc))
            raise

    def require_gis(self):
        if not self.service.gis_manifest.is_file():
            self.skipTest("Person 2 GIS manifest is unavailable")

    def test_cpu_ann_inference_from_different_directory(self):
        self.require_ann()
        with TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            for day_type in ("Weekday", "Weekend"):
                result = run([sys.executable, "-m", "wasteflow", "predict", "--day-type", day_type],
                             cwd=directory, env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["mode"], "ann")
                self.assertEqual({item["area_id"] for item in payload["values"]}, {f"A{i}" for i in range(1, 9)})
                self.assertTrue(all(item["waste_kg"] >= 0 for item in payload["values"]))
        for day_type in ("Weekday", "Weekend"):
            self.assertEqual(len(self.service.predict(day_type).values), 8)
        self.assertTrue(self.service.ann.loaded)

    @unittest.skipUnless(find_spec("tensorflow") and find_spec("joblib") and find_spec("h5py"),
                         "Original Keras comparison dependencies are unavailable")
    def test_numpy_ann_runtime_matches_original_keras_on_workbook_inputs(self):
        self.require_ann()
        import joblib
        import numpy as np
        import pandas as pd
        import tensorflow as tf

        from wasteflow.adapters import ARTIFACT_DIR

        areas = self.service.dataset.areas
        maximum_difference = 0.0
        model = tf.keras.models.load_model(ARTIFACT_DIR / "ann_model.keras", compile=False, safe_mode=True)
        preprocessor = joblib.load(ARTIFACT_DIR / "preprocessor.pkl")
        scaler = joblib.load(ARTIFACT_DIR / "y_scaler.pkl")
        for day_type in ("Weekday", "Weekend"):
            features = pd.DataFrame(
                [(area.population, area.area_km2, day_type, area.area_id) for area in areas],
                columns=["population", "area_km2", "day_type", "area_id"],
            )
            transformed = preprocessor.transform(features)
            if hasattr(transformed, "toarray"):
                transformed = transformed.toarray()
            expected = scaler.inverse_transform(model(transformed, training=False).numpy()).ravel()
            actual = np.asarray([item.waste_kg for item in self.service.ann.predict(areas, day_type).values])
            maximum_difference = max(maximum_difference, float(np.max(np.abs(expected - actual))))
        self.assertLessEqual(maximum_difference, 0.004)

    def test_real_gis_and_workbook_reference_run(self):
        self.require_gis()
        result = self.service.run(RunOptions("reference")).result
        self.assertEqual(result.matrix_provenance.kind, "gis")
        self.assertTrue(result.validation.valid)
        self.assertEqual(result.validation.capacity_violations, 0)
        self.assertEqual(result.validation.range_violations, 0)

    def test_real_ann_gis_run(self):
        self.require_gis()
        self.require_ann()
        result = self.service.run(RunOptions("ann", day_type="Weekday")).result
        self.assertEqual(result.demand.mode, "ann")
        self.assertTrue(result.validation.valid)
        self.assertIsNotNone(result.validation.predicted_demand_kg)
