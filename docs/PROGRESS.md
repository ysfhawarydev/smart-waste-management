# WasteFlow progress

## 2026-12-01 · Phase 6 final verification and academic submission

- Resumed from `ae664aa` and verified all 24 original files against `6fdd16b` by SHA-256. Finalized the [startup README](../README.md), [system and API guide](SYSTEM_AND_API.md), [demo and handover](DEMO_AND_HANDOVER.md), [Task 6 report](../output/pdf/WasteFlow_Task_6_Report.pdf), and [verification record](FINAL_VERIFICATION.md).
- Backend run discovered 56 tests with 54 passed, two GIS-dependent skips and zero failures. The original ACO suite had 14 passing standalone cases and one collection error for the two real-matrix cases. The frontend passed all 19 tests, strict TypeScript, ESLint and the production build. Live Chrome confirmed the eight workspaces at five widths, six exports, interactive playback, and valid partial-plan handling.
- Reproduced five archives, 62 trial rows and 30 fixed-stop checks. The default eight-area run validated 180,132.92 kg over 207.75 synthetic km in 30 trips. Frozen replay left 2,881.20 kg of the dated synthetic reference unserved. Real GIS execution and independent ANN MAE/RMSE remain blocked.
- From the project root use `./scripts/start-local.sh` after installing dependencies and open `http://127.0.0.1:4173/`. The local submission archive and checksum are generated under `submission/` from the committed source.

## 2026-12-01 · Phase 5 advanced interactive experience

- Continued from `74c2353`. Route Atlas adds vehicle, area and trip inspection, fit and reset, route visibility, and demand-height glyphs sized from each run’s kg/day values. Expanded mode retains the current selection and playback position. Supplied GIS points and directed lines support a pitched MapLibre camera. The non-geographic tilted schematic and its separate control rail are available without GIS or WebGL. Partial geographic layers omit missing lines, and playback switches to the schematic when the selected schedule lacks a complete set of directed geometries.
- Playback follows validated trips one vehicle at a time. It reads pickup amounts, post-collection payloads, depot returns and unloads directly from the schedule. Play, pause, repeatable backward and forward scrubbing, restart and speed controls use illustrative durations. It displays capacity and completion for the current selection, reports idle and incomplete plans, and never estimates physical travel or service time. The renderer updates its marker on animation frames while the controls publish at a lower rate and at event boundaries.
- Waste Intelligence and Experiment Laboratory share the conceptual pipeline, the inspected ANN architecture and controlled input responses, GA convergence and assignment estimates alongside independently replayed metrics, and recorded ACO trip traces. An explicit comparison action runs the existing fixed-stop oracle, Nearest Neighbor and ACO on the run’s matrix source. The visiting order, observed gaps and API failures remain visible. The eleven-slide presentation reuses the same evidence, allows a validated synthetic demo or a previously selected run, and includes keyboard navigation, slide selection, optional auto-advance with pause, fullscreen, and exit with focus restoration.
- Strict TypeScript, ESLint, all 19 frontend tests and the production build passed. The Python suite ran 56 tests with 54 passed and two GIS-dependent skips using the existing event-loop heartbeat workaround. All 14 standalone original ACO tests passed. The legacy real-matrix tests still require the missing matrix and `run_pipeline` harness. The backend, archived experiments and all 24 original team deliverables are byte-identical to their tracked baselines.
- Headless Chrome exercised the production preview against live FastAPI. The synthetic weekday demo at seed 42 gave approximately 180.13 t planned collection, 100% coverage, 30 trips and 207.75 synthetic km. Playback end-state pickup totals and trip counts matched the API for each vehicle. Desktop and mobile checks covered fullscreen, exit, scrub and pause, expanded Atlas, A2 touch hit-testing with zoom and reset at 320, 360, 390 and 1440 px, light and dark layouts, live ANN and solver evidence, environmental factors, pinned what-if comparison, robustness and sensitivity archives, report download, and independent replay. The browser also generated an ANN robustness study with a required same-day-type workbook reference date and selected the resulting evidence in the presentation. WebGL failure recovery passed a frontend regression test with a forced initialization error.
- Charts load when needed, paired scatter has its own 6.42 kB chunk, and the chart runtime and shared renderer build to approximately 336 and 178 kB minified. MapLibre remains a lazy 1,058 kB minified chunk (287 kB gzip) and produces the sole Vite size warning. Synthetic views avoid loading it.
- Final-phase gates are unchanged. Obtain the verified Ibrahimia directed matrix, representative points and matched road geometries, then verify the real map camera, leg animation and end-to-end schedule. Obtain an owner-attested independent ANN evaluation split before making accuracy claims. Reconcile the outstanding workbook provenance discrepancies and resolve the original real-matrix test harness.

## 2026-12-01 · Phase 4.3 narrow-mobile schematic correction

- Continued from `7cac35a`. The host review of that baseline confirmed 180.13 t planned collection, 100% coverage, 30 trips and 207.75 km for the default ANN synthetic-road weekday scenario with seed 42. It also found that at 320 px the overlaid Fit schematic control intercepted a tap on A2.
- The schematic now gives the SVG and its controls separate CSS grid areas. The toolbar occupies its own row with 44 px targets at narrow widths and a dedicated upper-right rail on desktop. The provenance label cannot intercept pointer input. Selection, zoom, fit and keyboard controls use the existing handlers.
- The regression tests check the layout rules at 320, 360, 390 and 1440 px, confirm A2 selection while zoomed and verify that Fit resets the view independently. TypeScript, ESLint, all 11 frontend tests and the production build passed. The build retained the existing visualization chunk-size warning.
- The browser tool remains disabled in Work settings. The width checks evaluate CSS rules and the interaction checks use the DOM. Live browser hit-testing at the four widths remains pending.

## 2026-12-01 · Phase 4.2 interface redesign

- Started from `cf5a674`. Reworked all eight views around their main workflows. Overview shows live workbook statistics and a one-click ANN weekday run on the labeled synthetic road ring. Atlas opens with an interactive study schematic, then inspects vehicles, areas and ordered stops from an active run. Fleet profiles show source constraints before execution and utilization, assignments and trip schedules afterward.
- Simulation groups demand presets, precise overrides, vehicle switches and seed controls with a run summary and pinned comparison. Waste Intelligence connects chart and keyboard area selection, forecast comparison, history windows and the serialized ANN layer sequence. The experiment workspace leads with mean and paired-trial charts, sampled exact gaps and explicit shortfalls. Reports adds an archive picker, manifest summaries, HTML preview and existing exports. Validation distinguishes the FastAPI response, ANN preflight, missing GIS, workbook issues and plan feasibility. Hashes and raw tables remain in expandable details.
- The layout uses a charcoal navigation and schematic, warm neutral content surfaces, jade interaction accents, theme-aware charts and a persistent theme switch. The initial theme follows the system preference until the user chooses a theme. Existing backend endpoints, calculations, report files and team deliverables were preserved. Vite permits the checked-in docs directory so the methodology asset resolves during development and test imports.
- Strict TypeScript, ESLint, six Vitest tests and the production build passed with the host-installed packages. The DOM integration test exercised pre-execution and populated states, cross-view scenario identity, chart SVG rendering, theme storage, replay, report selection and generated JSON export with mocked API responses. The build emits the 15 archived report formats and methodology asset. Vite reported size warnings for the lazy-loaded ECharts and MapLibre chunks.
- A separate in-process FastAPI smoke test returned eight actual ANN predictions per day type and 90 synthetic A1 records. The synthetic-road ANN run replayed 30 trips over 207.75 km. The range-limited fixture left 6 kg uncollected. The GIS handoff and independent evaluation split remain unavailable.
- The local browser tool is disabled in Work settings. Desktop and mobile layout, live proxy and real GIS rendering remain outside the direct verification evidence for this redesign. To preview on the host, keep the API running on port 8000 and use `npm run dev` in `frontend/` at port 5173, or `npm run build && npm run preview` at port 4173. The exact API launch command is below. The redesign is ready for visual review.

## 2026-12-01 · Phase 4 operations dashboard

- Resumed from `622fa02`. Added the eight local views in [frontend/src/views](../frontend/src/views). Operations Overview surfaces active run metrics, the collection schematic or GIS and the latest experiment. Waste Intelligence adds both actual ANN forecasts, workbook history, controlled model response and the independent evaluation gate. Fleet Management and Route Atlas share the active run and expose assignments, depot trips, stop order, payload and range. Simulation Lab submits scenario overrides and compares independently valid results against an explicitly pinned run. Experiment Laboratory exposes the four arms, frozen replay, trial distributions, exact checks, convergence, robustness, sensitivity and fuel and CO₂ estimates. Reports exports checked-in and generated manifests, CSV and printable HTML. System Validation shows input readiness, issues, replay and test evidence.
- The map-first workspace uses a charcoal navigation and diagram, warm neutral analytical surfaces, jade status accents, keyed vehicle colors, tabular figures and a local Geist font. Shared panels, tables, inputs, provenance labels and report controls use Tailwind tokens, customized shadcn-style primitives and Lucide. The desktop navigation becomes a labeled selector on small screens. Tables and chart values remain keyboard accessible. Motion respects reduced-motion preferences. Charts and MapLibre load only where needed. The geographic renderer consumes supplied points and directed leg geometry and can fall back to a labeled schematic.
- TanStack Query keys metadata by input mode and geometry and diagnostics by run ID. An executed snapshot keeps its original mode, seed, request and effective fleet, even when the form changes. The frontend displays validated API metrics and archived experiment outputs and labels synthetic sources explicitly. The one new FastAPI read route, `GET /api/v1/dataset/history?area_id=A1`, exposes the existing workbook history for a selected area. Typed contracts are generated from the local OpenAPI schema with `PYTHONPATH=. .venv/bin/python frontend/scripts/generate-contract.py`. The narrow handwritten response types cover the existing endpoints that publish untyped dictionaries.
- Phase 3 artifacts are served from their checked-in files. Generated experiments are available through the local API for the current process session. They can be downloaded before the API evicts them. The original team files and experiment outputs were preserved.

### Local startup and preview

From the repository root in a regular VS Code terminal, start the existing API with the provisioned Python environment.

```sh
.venv/bin/python -m uvicorn wasteflow.api:create_app --factory --host 127.0.0.1 --port 8000
```

In a second terminal from the repository root, use Node 22.12 or later and run the development UI.

```sh
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. For a production preview, stop the development server and run the following in `frontend/`, keeping the API running.

```sh
npm run build
npm run preview
```

Open `http://127.0.0.1:4173`. Both Vite servers bind to loopback and proxy `/api/v1` to `http://127.0.0.1:8000`.

### Verification and remaining blockers

- The Python suite ran 56 cases with 54 passed, two GIS-dependent skips and zero failures using the existing sandbox timer workaround. ASGI smoke coverage included eight actual predictions per day type, 90 synthetic A1 history records, one independently validated eight-area ANN/synthetic-road schedule with 30 trips and 207.75 km, and a range-limited fixture leaving 6 kg uncollected. Real routing returned `gis_manifest_missing`. Independent ANN evaluation returned unavailable.
- Vitest passed five targeted tests across three files using cached dependencies. ESLint passed. npm validated the lockfile in a dry run. A Vite bundle check with ECharts imports externalized emitted all 15 archive files and the methodology asset. Strict TypeScript and the production build could not finish because the Apache ECharts dependency was missing from the sandbox cache and npm registry DNS was unavailable. The full install and build require the host terminal.
- Uvicorn completed startup and the sandbox rejected its loopback bind. The connected browser reported that local browser use was disabled, so desktop and mobile screens were not visually verified. Live proxy, WebGL and browser export checks remain pending. The Person 2 GIS bundle and the owner-attested independent ANN evaluation split remain unavailable. 3D transitions, playback and guided presentation remain Phase 5 work.

## 2026-12-01 · Phase 3 scientific evaluation milestone

- Resumed from `e194208`. Added paired algorithm experiments, frozen reference replay, the bounded fixed-trip exact oracle, immutable scenario overrides, stress and sensitivity analysis, measured ANN/GA/ACO diagnostics, environmental estimates, and JSON/CSV/HTML reporting. The [methodology](EXPERIMENT_METHODOLOGY.md) has commands, limits, API contracts and results.
- Generated five experiment manifests with 62 trial rows and 30 fixed-trip comparisons in [results/phase3](../results/phase3). All five reproduced on rerun apart from durations. The synthetic-road ANN replay averaged 209 km with 2,881.20 kg of reference demand unserved. The paired reference plan averaged 210 km with full simulated coverage. No real routing result or independent ANN accuracy score was produced.
- The project suite discovered 55 cases. 53 passed, two GIS-dependent cases skipped, and zero failed using the sandbox event-loop timer from Phase 2.2. The original suite again ran 14 standalone cases successfully and retained its real-matrix collection error for the missing legacy `run_pipeline`. No original test or team deliverable changed.
- Next, obtain the verified Person 2 GIS bundle and owner-attested ANN evaluation evidence, then rerun the corresponding real-data gates. Live HTTP still requires an environment that permits socket binding.

## 2026-12-01 · Phase 2.2 runtime verification

- Resumed from `f260ec2` in the host-provisioned CPython 3.12.14 venv. `uv pip check` passed for 60 packages. Imports passed for TensorFlow CPU 2.22.0, Keras 3.15.1, scikit-learn 1.9.1, NumPy 2.3.5, SciPy 1.18.1, joblib 1.6.0, Pydantic 2.14.3, FastAPI 0.165.0, Uvicorn 0.55.0, HTTPX 0.29.0, and pytest 9.2.0. No packages were installed in this phase.
- `.venv/bin/python -m wasteflow predict --day-type Weekday` and `--day-type Weekend` loaded the audited ANN artifacts and returned the predictions below. The model's training targets were synthetic.
- Uvicorn completed application startup. The sandbox denied both loopback TCP and Unix socket binding, so live HTTP remains unverified. HTTPX ASGI transport exercised all 11 API routes in-process across 17 requests including OpenAPI. Both day-type prediction responses agreed with the CLI to within 0.01 kg/day. Fixture optimization returned 201 and independently replayed 16 kg over two trips and 17 km. Real run requests returned 503 with `gis_manifest_missing`, and an invalid seed returned 422.
- The new unittest suite ran 37 cases with 35 passed, two skipped for missing GIS, and zero failed. A temporary periodic event-loop timer allowed worker callbacks to progress despite the sandbox's socket wakeup restriction. No application or test code was changed for this workaround. The full original pytest run reported the missing `run_pipeline` import. With `--continue-on-collection-errors`, all 14 standalone cases passed. The two real-matrix cases remain blocked by that legacy harness and the missing GIS bundle.
- All 24 original files remain byte-identical to `6fdd16b`. The remaining verification is a live HTTP smoke test from an environment that permits a loopback bind, followed by a real GIS run once the required bundle and legacy test harness are available.

| Area | Weekday (kg/day) | Weekend (kg/day) |
| --- | ---: | ---: |
| A1 | 22,226.50 | 25,588.76 |
| A2 | 27,126.27 | 30,950.18 |
| A3 | 24,103.88 | 27,345.20 |
| A4 | 23,448.38 | 19,617.95 |
| A5 | 32,319.71 | 37,028.70 |
| A6 | 17,596.02 | 20,153.51 |
| A7 | 16,893.82 | 19,353.64 |
| A8 | 16,418.34 | 13,819.42 |

## 2026-12-01 · Phase 2.1 dependency recovery and trip-limit verification

- Started from `0a84025` with the existing CPython 3.12.14 `.venv`. The host operator verified PyPI connectivity. The execution sandbox still failed to resolve PyPI, and the approval policy rejected the request to install with host network access. All 12 installed packages passed `uv pip check`. FastAPI, Uvicorn, HTTPX, pytest, and the ANN runtime remain absent.
- All three ANN files match the audited hashes. The model metadata records Keras 3.15.1, and both fitted joblib artifacts record scikit-learn 1.9.1. The manifest pins both. Published TensorFlow CPU 2.22.0 metadata accepts the existing NumPy 2.3.5 and pinned Keras versions, and lists a CPython 3.12 Linux x86-64 wheel. Runtime compatibility still needs actual loading. [TensorFlow CPU release metadata](https://pypi.org/project/tensorflow-cpu/2.22.0/).
- A boundary regression reproduced false completion with 128 one-kilogram trips and a positive remainder of one floating-point step (about 2.84e-14 kg). A search cut now prevents completion even below the mass tolerance. Independent replay also rejects completion when the recomputed shortfall is positive on a truck with 128 accepted trips, even with the cutoff note removed. Exactly 128 fully served trips still complete. The larger truncation case retains all unserved demand and reports a partial plan.
- New suite via `.venv/bin/python -m unittest discover -s tests -q` discovered 37 tests. 31 passed, six skipped, and zero failed. Both ANN day-type commands returned `ann_dependency_missing`. Uvicorn stopped before startup, so zero HTTP endpoints ran. The full original suite invocation stopped before collection because pytest was unavailable, so zero original cases ran. The configured or default GIS manifest remains absent, so the real pipeline was not run.

From the repository root in an ordinary VS Code terminal with working host networking, install into the existing venv:

```sh
uv pip install --python .venv/bin/python -r requirements-ann.txt
```

Next, verify predictions for all eight areas on both day types, start the API locally, and rerun both suites. The two original real-matrix tests still need the GIS handoff and legacy harness identified in Phase 1. Keep Phase 3 gated on runtime and real GIS verification.

## 2026-12-01 · Phase 2 core integration milestone

- `wasteflow/` contains typed contracts, workbook and GIS loaders, an ANN artifact adapter, the original GA and ACO adapters, capacity-aware scheduling, an independent validator, and a shared service for CLI and FastAPI. The original 24 team files are byte-identical to baseline `6fdd16b`. Phase 2 starts from `c8bc5c8`. Use `git --git-dir=.wasteflow-git --work-tree=.` for local Git commands.
- Workbook loading keeps the supplied A1 value and area populations, emits both audited discrepancy codes, and verifies the cached kg/tonne and daily demand formulas. Each run records demand, workbook and matrix provenance. The loader requires the configured GIS file to cover the scenario's complete directed area/depot set.
- GA receives the same directed matrix in an origin-keyed form with a depot alias and retains its fitness, estimated trips and distance, and convergence history. ACO receives the canonical matrix and one trip at a time, with seeds, iterations, and search parameters retained. The ANN adapter checks all three artifact hashes and the Keras and scikit-learn versions, then lazily loads the original fitted transformation, network and target scaler for CPU inference.
- The initial scheduler keeps each area on its GA-assigned truck. It fills available payload and, if the first packing leaves demand, tries reversed and separate-area packing. It examines at most 128 trips per truck per packing and retains trips within the cumulative daily range. These are heuristic plans. `unserved` records a planner outcome without claiming mathematical infeasibility. Validation recomputes route and load claims with absolute comparison tolerances of `1e-8` kg and `1e-9` km. An entirely unserved positive area demand always makes the plan incomplete.
- The directed fixture collected 16 kg over two depot trips of 8 km and 9 km. Trips unloaded 10 kg and 6 kg, with an A1 pickup on both trips. The validated totals were 17 km, 34 EGP, 80% utilization and 100% coverage. At 15 km/day, the planner retained one 8 km trip, leaving 6 kg uncollected. Replaying the full plan under that tighter limit independently detected 2 km of excess distance. These are synthetic verification results.

### Commands and current evidence

Run from the repository root with the existing CPython 3.12.14 venv. `requirements.txt` covers the API and tests. `requirements-ann.txt` also includes the proposed CPU ANN stack.

```sh
.venv/bin/python -m wasteflow health
.venv/bin/python -m wasteflow run --mode fixture --seed 42
.venv/bin/python -m wasteflow predict --day-type Weekday
.venv/bin/python -m wasteflow run --mode ann --day-type Weekday --seed 42
.venv/bin/python -m wasteflow run --mode reference --reference-date 2025-09-05
.venv/bin/python -m unittest discover -s tests -v
UV_CACHE_DIR=/tmp/wasteflow-phase2-uv uv pip install --python .venv/bin/python -r requirements-ann.txt
.venv/bin/python -m uvicorn wasteflow.api:create_app --factory --host 127.0.0.1 --port 8000
```

- Workspace DNS and the single bounded PyPI install attempt failed. Pydantic 2.14.3 and its local bundled dependencies were copied into the existing venv. `uv pip check` passed for 12 packages. System Python and network configuration were left untouched. FastAPI, Uvicorn, HTTPX, pytest and the ANN dependencies remain unavailable.
- The new suite discovered 36 tests. 30 passed, zero failed, and six skipped (three HTTP tests, one actual CPU ANN test, two real-GIS tests). The Pydantic request and result serialization test passed. Another 60 seeded synthetic cases passed independent mass, payload and range checks. CLI fixture planning and structured ANN/GIS readiness errors were verified. The CLI uses exit codes 0 for completed, 2 for request or dependency errors, 3 for incomplete plans, and 4 for invalid plans.
- Original tests were attempted via `PYTHONPATH=ACO/src:ACO .venv/bin/python -m pytest -p no:cacheprovider -q ACO/tests/aco`. Pytest was absent and zero original cases ran. Once available, append `--ignore=ACO/tests/aco/test_real_matrix.py` for the 14 standalone cases. The two original real cases also depend on the unavailable matrix and legacy harness. Uvicorn startup likewise stopped at a missing package. Actual HTTP and CPU inference execution remain unverified.

### API contract

All routes below use the `/api/v1` prefix. The CLI and API share the same service and typed result contracts.

| Method and path | Contract |
| --- | --- |
| `GET /health` | Dataset, ANN preflight, GIS and geometry readiness. A separate flag records whether the ANN has loaded. Missing dependencies mark readiness degraded. |
| `GET /dataset`, `GET /fleet` | Workbook metadata, area/fleet records, history coverage and audited data discrepancies. `?mode=fixture` selects labeled fixture metadata. |
| `POST /predictions` | Takes `{"day_type":"Weekday"}` and returns actual ANN kg/day predictions when ready. |
| `POST /runs` | Takes `mode`, integer `seed` (0–4,294,967,295), `day_type` for ANN, or an optional ISO `reference_date` for reference demand. Returns 201 with UUID, explicit state and validated metrics. |
| `GET /runs/{id}` | Stored result. States are `completed`, `partial`, `unserved`, and `invalid`. |
| `GET /runs/{id}/assignments`, `GET /runs/{id}/trips`, `GET /runs/{id}/trips/{truck_id}/{trip_index}` | GA assignments with estimates, and realized trips with load/unload events and directed legs. |
| `GET /runs/{id}/geometry` | Directed coordinates for available legs. Missing legs have null coordinates. Geometry state is available, partial, or unavailable. |
| `POST /runs/{id}/validate` | Replays the stored plan independently against its original snapshot. |

Runs execute synchronously. One optimization at a time is accepted, and the process retains the latest 16 runs in memory. Errors use `{"error":{"code":"…","message":"…","fields":[]}}`. A missing required dependency returns HTTP 503. Planning metrics are for the selected demand source. The `predicted_demand_kg` field is populated only in ANN mode.

### GIS handoff and next action

- Set `WASTEFLOW_GIS_MANIFEST` to the operator-provided manifest path (default `Data/gis/manifest.json`). Required keys are `matrix`, `matrix_format` (`wide` or `long`), `distance_unit` (`km`), `orientation` (`origin_rows_destination_columns`), `depot_id` (`TRANSFER`), `source`, and `network_snapshot`. Relative file paths resolve next to the manifest. The matrix may be CSV or XLSX. Wide input places origin IDs in the first column. Long input uses `origin,destination,distance_km`. Both include all directed pairs and diagonal zeros.
- Optional `points_geojson` requires WGS84 Point features with `node_id` for every node. Optional `routes_geojson` requires points and directed LineString features with `origin` and `destination`. Vertices must start and end within 0.0001° per coordinate of their corresponding points. Real road distances and geometry still require Person 2's provenance.
- `WASTEFLOW_WORKBOOK` and `WASTEFLOW_ANN_DIR` can override local paths. Keep fixture mode explicit. Reference mode uses the workbook baseline or a selected historical date and still requires real GIS. Obtain the Person 2 GIS bundle and compatible package wheels, run the skipped runtime checks, and verify a real ANN → GA → ACO plan before Phase 3 benchmarks.

## 2026-12-01 · Phase 1 complete

Inspected both specifications, the ANN and ACO handoff PDFs, and all 24 original files. Created local baseline `6fdd16bef77dcc99ff6ecba14091e665e0cb2fff`. The sandbox mounts `.git` read-only. Standard `git init` failed, so baseline metadata lives in `.wasteflow-git/` with no remote. Use this command prefix from the repository root.

```sh
git --git-dir=.wasteflow-git --work-tree=. status --short --branch
```

## Environment and actual verification

- Arch Linux x86_64. Local `.venv` uses CPython 3.12.14. System Python 3.14.10 was left untouched. Installed NumPy 2.3.5, pandas 2.2.3, openpyxl 3.1.5, and their bundled dependencies from local package files. `uv pip check --python .venv/bin/python` passed for seven packages with a writable `UV_CACHE_DIR`. Node and npm are available. Frontend dependencies are deferred.
- CPU TensorFlow, Keras, scikit-learn, SciPy, joblib and pytest are unavailable in the audit venv. A package install attempt failed resolving `pypi.org`. The proposed Python 3.12 stack is `tensorflow-cpu==2.22.0`, `keras==3.15.1`, and `scikit-learn==1.9.1` with joblib/SciPy and their compatible dependencies. Validate against the owner's versions before pinning the complete runtime. [TensorFlow CPU wheel metadata](https://pypi.org/project/tensorflow-cpu/2.22.0/#files).
- Original suite command `PYTHONPATH=ACO/src:ACO .venv/bin/python -m pytest -p no:cacheprovider -q ACO/tests/aco` failed before collection with `No module named pytest`. Zero original pytest cases executed. Once pytest is available, append `--ignore=ACO/tests/aco/test_real_matrix.py` to run the 14 standalone cases while the two real cases await their matrix and `run_pipeline.py`.
- Ten targeted Python assertion groups passed. They covered syntax compilation of 14 original Python files, workbook normalization/reconciliation, matching synthetic targets, ANN file/dependency preflight, GA directed lookup and fallback, the synthetic GA–ACO handoff, deterministic GA/round-robin with workbook inputs, ACO/exact/Nearest Neighbor on the supplied fixture, ACO edge/validation cases, and real-test prerequisites plus the long-matrix duplicate behavior.
- The supplied test fixture gave 5 km exact and 22 km Nearest Neighbor. Ten seeded ACO runs on that fixture reached 5 km at best. A second test-only directed matrix with labels `[TRANSFER,A1,A2]` used rows `[0,3,5]`, `[5,0,2]`, `[4,6,0]`. It reproduced 7.2 km fallback, 16 km transposed, and 9 km correctly indexed. Using 12 kg and 4 kg demand, one 10 kg truck and a 15 km/day limit, GA estimated 2 trips and 18 km while the legacy bridge returned one 9 km tour. The GA and round-robin workbook smoke ran using assumed fallback distances.
- Keras ZIP metadata and HDF5 shapes and joblib serialized features/versions were inspected without running artifact loaders. ANN inference and any real GIS or capacity-aware end-to-end results remain unverified. The supplied guide's prediction and historical test statements were treated as handoff notes.

## Blockers by milestone

| Gate | Required input or correction |
| --- | --- |
| Actual ANN inference | Trusted artifact provenance and an installable compatible CPU package set or local wheelhouse. Obtain original training environment versions and reproduce an inference smoke. |
| Real routing and end-to-end | Person 2's directed 9×9 km matrix, canonical ID mapping, OSM snapshot/methodology, and verified representative points and depot. Load via explicit paths. The adapter must prevent GA fallback and transpose. |
| GIS map and animation | Obtain matched directed graph or per-leg geometries, point and depot coordinates, license/attribution and map or mapping method. Document assumed truck restrictions. |
| Scientific evaluation | Request split manifest, generator/training code and ANN metrics from Person 3, GA benchmark and methodology from Person 4, and ACO comparison/parameter outputs from Person 5. Obtain measured or independently held-out demand for corresponding accuracy claims. Reconcile Person 1's population and A1 provenance. |
| Test suite and schedule validation | Install pytest and restore or adapt the real-test harness with correctly resolved paths. Implement trip packing and independent validation before claiming daily capacity or range feasibility. |

## Next action

Obtain the Person 2 GIS bundle and original ANN package versions or matching wheels. Start the Phase 2 input adapters and independent trip validator using labeled fixtures. Gate the real end-to-end run on the GIS and ANN checks above. See the [implementation plan](IMPLEMENTATION_PLAN.md) for acceptance criteria.
