# WasteFlow Phase 3 experiment methodology

## Inputs and reproducibility

- `fixture` uses the hand-calculated two-area directed matrix and synthetic demand. `ann_fixture` uses actual predictions from the audited ANN, workbook fleet and area features, and synthetic directed shortest paths on a ring. It contains no representative coordinates or real Ibrahimia distances. The dated reference on 2025-09-01 is synthetic workbook demand. `ann` and `reference` require the configured Person 2 GIS bundle.
- Manifests record the scenario, seed list, model and team algorithm hashes, package versions, matrix hash, input provenance, per-arm fleet and parameters, limits, metric definitions, and trial results. The experiment ID is a hash of the manifest. Plan hashes and non-timing outputs reproduced on a second run. Durations are wall-clock observations.
- All four baseline arms share input demand, directed roads, the existing capacity packing policy, range constraints, and independent replay validation. Round Robin uses the team baseline in area-ID and fleet order. Nearest Neighbor and ACO use the existing routing algorithms. GA fitness diagnostics stay separate from scheduled metrics.
- Fixed-trip tests run ACO, Nearest Neighbor, and exhaustive directed permutations on the same stops. End-to-end evaluation uses complete schedules, so trip sets may differ across arms. Benchmark samples are the largest unique stop sets from valid schedules, then lexical order, with at most 24 stop-set/seed pairs. This is a workload sample, not an estimate for all possible stop sets. The oracle enumerates at most 8! visit orders per trip with lexical tie breaking. Percentage gap is unavailable for zero optimal distance. Fleet scheduling optimality is outside this oracle's scope.
- Forecast and reference arms use the same dated reference for frozen replay. At each planned stop, simulated pickup is the lesser of the planned quantity and remaining reference demand. Assignments, visits, legs, distance, and cost stay fixed. Planned feasibility and realized coverage answer different questions.
- Trial summaries give finite sample count, unavailable count, mean, sample standard deviation, median, minimum, and maximum. Standard deviation needs at least two observations. Invalid trials stay visible and are excluded from summaries and ranks. Comparable arms are ordered by feasibility fraction, collected mass, then distance. Exact ties use label order for display. Prediction-arm ranking uses realized results. Stress scenarios report seed-paired deltas from the nominal case without ranking scenarios with different conditions.

## Scenario changes and interpretation

Scenario overrides scale demand globally and per area and can change available trucks, payload, daily range, and bounded GA or ACO settings. Overrides create new records. The demand spike and decrease scale both planning and reference demand by 1.25 and 0.8 respectively. Fleet stress tests apply one-truck outages, payload factors 0.8 and 1.2, and range factor 0.7. Forecast-error arms hold the reference fixed. The low/high bias arms multiply every forecast by 0.8 or 1.2. The probabilistic arm draws independent area multipliers from a uniform [0.8, 1.2] distribution with the trial seed. This distribution is an illustrative stress assumption. Sensitivity changes one requested setting at a time against the unchanged baseline. Safety bounds cap experiments at 12 seeds, 48 schedules, five sensitivity levels, and 24 fixed-trip comparisons.

ANN explainability uses the serialized architecture and fresh model predictions while changing one numeric input. GA shows the recorded convergence series. The ACO adapter observes the unmodified solver's actual best route length passed to its update function per iteration. Scenario runs expose that trace, and fixed-trip tests retain it in their records. Available trip loads, allocation totals, and range headroom describe why stops fit the schedule. The older run endpoint retains the ACO summary fields. These traces support algorithm inspection without attributing causality.

Independent ANN evaluation is unavailable in the supplied material. No MAE or RMSE is published for the possibly seen training CSV. A trusted local `WASTEFLOW_ANN_EVALUATION` manifest can activate evaluation. It requires `source`, `data_status`, owner-supplied `independence_evidence`, `common_training_attested: true`, `model_artifact_sha256` from prediction provenance, and `train_csv`, `test_csv`, and their respective `train_sha256` and `test_sha256`. Paths resolve relative to the manifest. CSVs use `record_id,date,area_id,population,area_km2,day_type,waste_kg`. Training rows must match the audited candidates, and test dates and IDs must be disjoint from all training candidates. Both baselines fit on the declared training partition and all three methods score the same test rows. Independence still relies on the owner's attestation.

Environmental estimates use independently validated scheduled km. Fuel equals distance × rate in L/100 km ÷ 100. Fuel cost uses supplied EGP/L and direct operational CO₂ uses supplied kg CO₂/L. Inputs include source text. Missing factors yield unavailable values. Baseline comparisons require the same roads, fleet, demand and served quantities. These are estimates of direct operation.

## Results and reproduction

- Two-area fixture, 12 trials. All four arms collected 16 kg in two trips over 17 km. Six fixed-stop comparisons had zero gaps.
- The independent three-stop asymmetric oracle check returned 5 km. ACO at seed 42 and Nearest Neighbor each returned 22 km on that case, so the oracle detected a 17 km gap for both.
- Eight-area synthetic roads, 12 baseline trials. All arms planned 180,132.92 kg and passed independent plan validation. Mean distance in RR+NN, GA+NN, RR+ACO, GA+ACO order was **288.00, 209.83, 283.75, 209.00 km**. Across 24 sampled fixed-stop comparisons, ACO and Nearest Neighbor mean gaps were 0.25 and 1.0625 km.
- Six paired forecast/reference trials. Reference GA+ACO averaged **210.00 km** and served **181,541.37 kg** in frozen replay. ANN GA+ACO averaged **209.00 km**, served **178,660.17 kg** and left **2,881.20 kg** of that same reference unserved. An apparent distance reduction accompanies lower collection.
- In 26 stress trials, the 25% demand spike averaged 262.00 km versus 209.63 km nominal. Forecast bias of −20% left 37,435.03 kg of reference demand unserved. Across six sensitivity trials, 3, 10 and 15 ACO ants tied on mean scheduled distance at 209.63 km for the two sampled seeds.

Each output directory contains a JSON manifest, CSV trial rows, and printable HTML. Run from the project root with the existing venv.

```sh
.venv/bin/python -m wasteflow experiment --output results/phase3/fixture
.venv/bin/python -m wasteflow experiment --mode ann_fixture --day-type Weekday --reference-date 2025-09-01 --output results/phase3/ann_fixture
.venv/bin/python -m wasteflow experiment --kind prediction --mode ann_fixture --day-type Weekday --reference-date 2025-09-01 --output results/phase3/ann_fixture
.venv/bin/python -m wasteflow experiment --kind robustness --mode ann_fixture --day-type Weekday --reference-date 2025-09-01 --seed 42 --seed 43 --output results/phase3/ann_fixture
.venv/bin/python -m wasteflow experiment --kind sensitivity --mode ann_fixture --day-type Weekday --reference-date 2025-09-01 --parameter aco.n_ants --level 3 --level 15 --seed 42 --seed 43 --output results/phase3/ann_fixture
.venv/bin/python -m unittest discover -s tests -v
PYTHONPATH=ACO/src:ACO .venv/bin/python -m pytest --continue-on-collection-errors -q ACO/tests/aco
```

## API under `/api/v1`

| Endpoint | Input and output |
| --- | --- |
| `POST /scenarios` | `scenario` with mode, day, date, multipliers, truck overrides and search settings, plus `seed`. Returns a validated stored run. |
| `POST /experiments` | `scenario`, `kind` (baselines, prediction, robustness, sensitivity), `seeds`, and `parameter` and `levels` for sensitivity. Returns a completed result or structured request error. |
| `GET /experiments/{id}` | Manifest, trials, summaries, paired deltas, ranking and fixed-trip trials. |
| `GET /experiments/{id}/report/{format}` | Downloads JSON, CSV or HTML. |
| `POST /benchmarks/exact` | Matrix mode, fixed `stops`, `seed`, and optional ACO settings. Returns routes, distances, timing, gaps and ACO best-distance trace. |
| `POST /ann/explainability`, `GET /ann/evaluation` | Controlled input response and architecture, or provenance-gated evaluation status and scores. |
| `GET /runs/{id}/explainability` | Actual allocation diagnostics, estimates, and available GA/ACO traces. |
| `POST /runs/{id}/environmental` | Explicit `factors` and optional `baseline_run_id`. Returns direct estimates and compatible-plan deltas. |

The API retains four experiments in memory and accepts one active planning or analytics job. Phase 6 reproduced all five archives and exercised the API in-process and over loopback. Real-road conclusions require the Person 2 bundle. Independent ANN accuracy claims require the attested split. See [Final verification](FINAL_VERIFICATION.md) for evidence and reproduction checks.
