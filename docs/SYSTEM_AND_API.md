# System architecture, data, and API

## Integration and invariants

```text
Workbook fleet and features + day type            Validated directed distances
                  │                                            │
          Person 3 ANN                                         │
                  │ kg/day                                     │
                  ▼                                            ▼
          Person 4 GA assignment ─► Person 6 trip packing ─► Person 5 ACO
                                                                  │
                                              Person 6 independent replay
                                                                  │
                                             FastAPI / React / report files
```

- **ANN.** The fitted preprocessor standardizes population and area size and one-hot encodes day type and area ID. Its 12 inputs feed Dense layers of width 16, 8 and 1. The adapter checks hashes and dependencies before loading, runs on CPU, and applies the fitted inverse target scaling to return kg/day. Density and season appear in source data. The delivered model takes four inputs.
- **Assignment and road direction.** The GA sees `distance[origin][destination]` and a GA-only alias for `TRANSFER`. It assigns each positive-demand area to one active truck. Route solvers and replay use the canonical directed matrix. The GA’s repeated-loop distance and trip-count estimates appear as diagnostics.
- **Scheduling.** Capacity applies to each depot trip. The bounded packing policy attempts forward, reverse and separate-area candidates when the first policy leaves shortfall. Individual areas can span multiple trips on the same truck. ACO or Nearest Neighbor orders the unique stops of each packed trip. Daily range includes all directed outbound, inter-stop and return legs. Selection prefers the mass served, then lower routed distance among the candidates considered. It can leave unmet demand.
- **Replay.** Independent validation recomputes leg distances, ordered payload transitions, unloads, cumulative range, per-area conservation, cost and utilization. `valid` denotes a consistent schedule. `feasible` also requires full coverage within numerical tolerances. Fleet payload utilization is collected kg divided by the total capacity of dispatched trips. Operating cost is the sum of truck km times each workbook EGP/km rate. Fuel and direct CO₂ calculations use separate explicit factors.
- **Transport and presentation.** FastAPI fronts the same engine as the CLI. React preserves an active run snapshot across views. Available geographic layers come from supplied points and oriented lines. The synthetic schematic and its tilted view work without GIS, map tiles or WebGL. Animation advances through event playback with illustrative durations.

## Data provenance and handoff

| Input | Status and interpretation |
| --- | --- |
| Person 1 workbook | Eight area rows, four prototype trucks and 720 synthetic historical targets. Workbook rates and fleet constraints are estimates or assumptions. Population totals of 195,400 and the cited 204,900 have unresolved scope, and the A1 cleaning example of 24,500 kg/day differs from the 21,560 kg/day planning baseline. Retain the workbook values and confirm provenance with Person 1. |
| Person 2 roads | The 9×9 directed matrix, verified points, documented transfer station and oriented leg geometries are missing. The synthetic ring and hand-calculated fixture use illustrative km. |
| Person 3 model | Versioned model, preprocessor, inverse scaler, and candidate CSV are included. Training targets are synthetic. Independent evaluation requires the original train partition and disjoint test evidence. |
| Operating and environmental assumptions | Distance rates use workbook EGP/km. Fuel intensity is L/100 km, fuel price EGP/L and the direct emission factor kg CO₂/L. Travel time, actual fuel use, jobs over multiple days and lifecycle emissions are outside the estimates. |

**GIS intake.** Place the owner’s files together and set `WASTEFLOW_GIS_MANIFEST` to their absolute manifest path, or use `Data/gis/manifest.json`. Required manifest fields are `matrix`, `matrix_format` (`wide` or `long`), `distance_unit: km`, `orientation: origin_rows_destination_columns`, `depot_id: TRANSFER`, `source`, and `network_snapshot`. Use CSV or XLSX with all directed pairs and zero diagonals. Wide format uses a first column of origin IDs. Long format uses `origin,destination,distance_km`. Include the graph or derivation, representative-point selection, depot verification, attribution/license and truck restrictions or assumptions. For maps, `points_geojson` supplies WGS84 Points keyed by `node_id`. `routes_geojson` supplies WGS84 LineStrings keyed by `origin` and `destination`; their first and last vertices must match the corresponding points within 0.0001° per coordinate. A complete matrix with partial geometry can plan. Full geographic playback needs every scheduled oriented leg.

Restart the service, check `GET /api/v1/health`, run the unchanged backend tests and verify directional smoke values with the owner. Then exercise real ANN and reference scenarios, repeat the paired studies with the verified source, and check camera and route animation against supplied lines. Keep separate result folders and retain the synthetic archives.

**ANN intake.** Set `WASTEFLOW_ANN_EVALUATION` to the owner-attested manifest described in the [methodology](EXPERIMENT_METHODOLOGY.md). Obtain the split evidence, training and test CSVs with hashes, combined artifact fingerprint, target provenance, and the confirmation that training and model selection excluded all test dates and records. The evaluation endpoint compares ANN, training mean and linear regression on one held-out set. Report metrics with the data status and coverage, and qualify any synthetic holdout.

## API quick reference

Use `http://127.0.0.1:8000/docs` for request and response schemas and `/openapi.json` for tooling. Endpoint paths in the table start at `/api/v1`.

| Method and path | Use |
| --- | --- |
| GET `/health`, `/dataset`, `/dataset/history?area_id=A1`, `/fleet` | Read readiness, source attributes, dated history and constraints. Dataset and fleet accept the explicit `fixture` metadata mode. |
| POST `/predictions` | Weekday or Weekend predictions against workbook features. |
| POST `/runs`, `/scenarios` | Plan with seed, mode and day or date. Use `/scenarios` for `ann_fixture`, demand and truck overrides, or solver settings. |
| GET `/runs/{id}`, `/assignments`, `/trips`, `/trips/{truck_id}/{trip_index}`, `/geometry`, `/explainability` | Read one run or append the suffix to select details. |
| POST `/runs/{id}/validate`, `/runs/{id}/environmental` | Independently replay the snapshot or estimate operation with sourced factors. |
| POST `/experiments`, GET `/experiments/{id}`, `/experiments/{id}/report/{format}` | Run a paired study, inspect its manifest, or retrieve JSON, CSV or printable HTML. |
| POST `/benchmarks/exact`, `/ann/explainability`, GET `/ann/evaluation` | Compare fixed-stop tours, observe controlled ANN input responses, or check held-out evaluation readiness. |

```sh
curl -s http://127.0.0.1:8000/api/v1/scenarios \
  -H 'Content-Type: application/json' \
  -d '{"scenario":{"mode":"ann_fixture","day_type":"Weekday"},"seed":42}'
```

Errors carry `error.code`, `error.message` and optional `error.fields`. Invalid requests return 422, unavailable configured dependencies return 503, and overlapping planning or analytics jobs can return 409. Missing or evicted IDs return 404. Valid partial or unserved schedules are successful requests with explicit plan state and shortfall. Runs and generated experiments are held in one process, with limits of 16 and four respectively. Export evidence before restarting or eviction.
