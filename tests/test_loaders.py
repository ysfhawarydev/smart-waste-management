from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from openpyxl import load_workbook

from wasteflow.fixture import directed_fixture
from wasteflow.loaders import WORKBOOK, load_dataset, load_gis, load_matrix
from wasteflow.models import AreaDemand, GISPoint, WasteFlowError
from wasteflow.service import RunOptions, WasteFlowService


class LoaderTests(unittest.TestCase):
    def test_normalized_workbook_and_disputed_source_values(self):
        dataset = load_dataset()
        self.assertEqual([a.area_id for a in dataset.areas], [f"A{i}" for i in range(1, 9)])
        self.assertEqual([t.truck_id for t in dataset.fleet], ["T1", "T2", "T3", "T4"])
        self.assertEqual([t.max_range_km for t in dataset.fleet], [150, 150, 180, 120])
        self.assertEqual(len(dataset.historical), 720)
        self.assertEqual(dataset.areas[0].reference_kg_per_day, 21560)
        self.assertEqual(sum(a.population for a in dataset.areas), 195400)
        self.assertEqual({i.code for i in dataset.issues}, {"population_scope_discrepancy", "a1_reference_discrepancy"})

    def test_workbook_rejects_unrecognized_id_duplicate_and_missing_range(self):
        for sheet, cell, value, code in (
            ("Areas Data", "A6", "A9", "unknown_area"),
            ("Trucks Fleet", "A7", "T1", "duplicate_id"),
            ("Trucks Fleet", "H6", None, "invalid_number"),
            ("Daily Waste Demand", "K5", -1, "invalid_number"),
            ("Daily Waste Demand", "K5", 1, "inconsistent_cache"),
        ):
            with self.subTest(code=code), TemporaryDirectory() as directory:
                workbook = load_workbook(WORKBOOK, data_only=True)
                workbook[sheet][cell] = value
                target = Path(directory) / "workbook.xlsx"
                workbook.save(target)
                workbook.close()
                with self.assertRaises(WasteFlowError) as raised:
                    load_dataset(target)
                self.assertEqual(raised.exception.code, code)

    def test_historical_reference_is_explicit(self):
        service = WasteFlowService()
        baseline = service.reference_demand(None)
        self.assertEqual(sum(baseline.by_area().values()), 172692)
        day = date(2025, 9, 5)
        historical = service.reference_demand(day)
        self.assertEqual((historical.reference_date, historical.day_type), (day, "Weekend"))
        self.assertIn("Synthetic", historical.provenance.detail)
        self.assertNotEqual(historical.by_area(), baseline.by_area())
        with self.assertRaisesRegex(WasteFlowError, "every area"):
            service.reference_demand(date(2000, 1, 1))

    def test_invalid_domain_inputs(self):
        _, _, gis = directed_fixture()
        for quantity in (-1, float("inf"), float("nan"), "10", True):
            with self.subTest(quantity=quantity), self.assertRaises(WasteFlowError):
                AreaDemand("A1", quantity)
        with self.assertRaises(WasteFlowError):
            AreaDemand("D1", 4)
        with self.assertRaises(WasteFlowError):
            replace(gis.matrix, distance_unit="m")
        with self.assertRaises(WasteFlowError):
            GISPoint("A1", 30, float("nan"))

    def test_gis_missing_does_not_run_real_scenario(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            service = WasteFlowService(gis_manifest=path / "missing.json", artifact_dir=path)
            status = service.health()
            self.assertTrue(status.dataset.ready and status.fixture_run_ready)
            self.assertFalse(status.ann_run_ready or status.reference_run_ready)
            self.assertEqual(status.gis.code, "gis_manifest_missing")
            for options in (RunOptions("reference"), RunOptions("ann", day_type="Weekday")):
                with self.assertRaises(WasteFlowError) as raised:
                    service.run(options)
                self.assertEqual(raised.exception.code, "gis_manifest_missing")
            with self.assertRaises(WasteFlowError) as raised:
                service.predict("Weekday")
            self.assertEqual(raised.exception.code, "ann_artifact_missing")

    def test_ann_artifact_hash_is_checked_before_dependency_loading(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "ann_model.keras").write_bytes(b"test file")
            with self.assertRaises(WasteFlowError) as raised:
                WasteFlowService(artifact_dir=path).predict("Weekday")
            self.assertEqual(raised.exception.code, "ann_artifact_untrusted")


class GISTests(unittest.TestCase):
    nodes = {"A1", "A2"}
    wide = "origin,A2,TRANSFER,A1\nA2,0,4,6\nTRANSFER,5,0,3\nA1,2,5,0\n"
    metadata = dict(layout="wide", unit="km", orientation="origin_rows_destination_columns",
                    depot="TRANSFER", source="Test-only GIS input", area_ids=nodes)

    def test_wide_keeps_directed_labels_and_order(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "wide.csv"
            file.write_text(self.wide)
            matrix = load_matrix(file, **self.metadata)
            self.assertEqual(matrix.nodes, ("TRANSFER", "A1", "A2"))
            self.assertEqual(matrix.rows, ((0, 3, 5), (5, 0, 2), (4, 6, 0)))

    def test_long_duplicate_or_missing_pairs_fail(self):
        records = [f"{origin},{dest},{int(i != j)}" for i, origin in enumerate(("TRANSFER", "A1", "A2"))
                   for j, dest in enumerate(("TRANSFER", "A1", "A2"))]
        with TemporaryDirectory() as directory:
            file = Path(directory) / "long.csv"
            for body, code in ((records + records[:1], "duplicate_matrix_pair"), (records[:-1], "missing_matrix_pairs")):
                with self.subTest(code=code):
                    file.write_text("origin,destination,distance_km\n" + "\n".join(body))
                    with self.assertRaises(WasteFlowError) as raised:
                        load_matrix(file, **{**self.metadata, "layout": "long"})
                    self.assertEqual(raised.exception.code, code)
            file.write_text("origin,destination,distance_km\n" + "\n".join(records))
            self.assertEqual(load_matrix(file, **{**self.metadata, "layout": "long"}).distance("A1", "A2"), 1)

    def test_gis_wrong_unit_orientation_nonfinite_unknown_and_bad_diagonal(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "matrix.csv"
            for metadata, content in (
                ({"unit": "m"}, self.wide),
                ({"orientation": "destinations_first"}, self.wide),
                ({}, self.wide.replace("A1,2,5,0", "A1,NaN,5,0")),
                ({}, self.wide.replace("A1,2,5,0", "A9,2,5,0")),
                ({}, self.wide.replace("A1,2,5,0", "A1,2,5,1")),
            ):
                with self.subTest(metadata=metadata, content=content):
                    file.write_text(content)
                    with self.assertRaises(WasteFlowError):
                        load_matrix(file, **{**self.metadata, **metadata})

    def test_geometry_preserves_direction_and_rejects_reversed_vertices(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "wide.csv").write_text(self.wide)
            manifest = path / "manifest.json"
            manifest.write_text(json.dumps({
                "matrix": "wide.csv", "matrix_format": "wide", "distance_unit": "km", "depot_id": "TRANSFER",
                "orientation": "origin_rows_destination_columns", "source": "Test fixture", "network_snapshot": "test",
                "points_geojson": "points.geojson", "routes_geojson": "roads.geojson",
            }))

            def write_features(name, kind, entries):
                features = [{"type": "Feature", "properties": props,
                             "geometry": {"type": kind, "coordinates": coords}} for props, coords in entries]
                (path / name).write_text(json.dumps({"type": "FeatureCollection", "features": features}))

            coords = {"TRANSFER": [0, 0], "A1": [1, 0], "A2": [2, 0]}
            write_features("points.geojson", "Point", [({"node_id": k}, v) for k, v in coords.items()])
            fields = {"origin": "A1", "destination": "TRANSFER"}
            write_features("roads.geojson", "LineString", [(fields, [coords["A1"], coords["TRANSFER"]])])
            result = load_gis(manifest, self.nodes)
            self.assertEqual(result.roads[0].coordinates, ((1.0, 0.0), (0.0, 0.0)))
            self.assertEqual(result.roads_provenance.detail, "test")
            write_features("roads.geojson", "LineString", [(fields, [coords["TRANSFER"], coords["A1"]])])
            with self.assertRaisesRegex(WasteFlowError, "endpoint differs"):
                load_gis(manifest, self.nodes)
