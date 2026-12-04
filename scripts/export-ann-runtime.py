"""Export the audited dense ANN into a small NumPy runtime artifact."""
from __future__ import annotations

from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import h5py
import joblib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wasteflow.adapters import ARTIFACTS, ARTIFACT_DIR


LAYERS = (("dense", "relu"), ("dense_1", "relu"), ("dense_2", "linear"))
OUTPUT = ARTIFACT_DIR / "ann_runtime.json"


def export() -> Path:
    for name, expected in ARTIFACTS.items():
        if name == "ann_runtime.json":
            continue
        digest = sha256((ARTIFACT_DIR / name).read_bytes()).hexdigest()
        if digest != expected:
            raise SystemExit(f"Refusing to export: audited artifact hash mismatch for {name}.")

    preprocessor = joblib.load(ARTIFACT_DIR / "preprocessor.pkl")
    target_scaler = joblib.load(ARTIFACT_DIR / "y_scaler.pkl")
    numeric = preprocessor.named_transformers_["num"]
    categorical = preprocessor.named_transformers_["cat"]
    categories = categorical.categories_
    if tuple(preprocessor.transformers_[0][2]) != ("population", "area_km2"):
        raise SystemExit("Unexpected numeric feature order.")
    if tuple(preprocessor.transformers_[1][2]) != ("day_type", "area_id"):
        raise SystemExit("Unexpected categorical feature order.")
    if tuple(categories[0]) != ("Weekday", "Weekend") or tuple(categories[1]) != tuple(f"A{i}" for i in range(1, 9)):
        raise SystemExit("Unexpected ANN categories.")

    with ZipFile(ARTIFACT_DIR / "ann_model.keras") as archive:
        config = json.loads(archive.read("config.json"))["config"]
        dense = [layer for layer in config["layers"] if layer["class_name"] == "Dense"]
        expected_architecture = [(16, "relu"), (8, "relu"), (1, "linear")]
        actual_architecture = [(layer["config"]["units"], layer["config"]["activation"]) for layer in dense]
        if actual_architecture != expected_architecture:
            raise SystemExit(f"Unexpected ANN architecture: {actual_architecture}.")
        with h5py.File(io.BytesIO(archive.read("model.weights.h5")), "r") as weights_file:
            layers = []
            input_units = 12
            for name, activation in LAYERS:
                kernel = np.asarray(weights_file[f"layers/{name}/vars/0"], dtype=np.float32)
                bias = np.asarray(weights_file[f"layers/{name}/vars/1"], dtype=np.float32)
                if kernel.shape != (input_units, bias.size):
                    raise SystemExit(f"Unexpected dense weight shape for {name}: {kernel.shape}.")
                layers.append({"kernel": kernel.tolist(), "bias": bias.tolist(), "activation": activation})
                input_units = bias.size

    payload = {
        "format": "wasteflow-dense-ann-v1",
        "source_sha256": {name: ARTIFACTS[name] for name in ("ann_model.keras", "preprocessor.pkl", "y_scaler.pkl")},
        "inputs": {
            "numeric_features": ["population", "area_km2"],
            "numeric_mean": np.asarray(numeric.mean_, dtype=np.float64).tolist(),
            "numeric_scale": np.asarray(numeric.scale_, dtype=np.float64).tolist(),
            "day_types": list(categories[0]),
            "area_ids": list(categories[1]),
        },
        "target_mean": np.asarray(target_scaler.mean_, dtype=np.float64).tolist(),
        "target_scale": np.asarray(target_scaler.scale_, dtype=np.float64).tolist(),
        "layers": layers,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes; sha256 {sha256(OUTPUT.read_bytes()).hexdigest()}).")
    return OUTPUT


if __name__ == "__main__":
    export()
