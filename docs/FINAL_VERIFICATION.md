# WasteFlow Phase 6 final verification

1 December 2026 · Integration, dashboard and scientific demonstration for the university submission.

Phase 6 resumed from `ae664aacc55ac7b2b4b571f4ead60ebe328736ce`. All 24 supplied files matched the SHA-256 of their blobs in the original local baseline `6fdd16bef77dcc99ff6ecba14091e665e0cb2fff`. The hashes are recorded in [ORIGINAL_SHA256SUMS.txt](ORIGINAL_SHA256SUMS.txt). The final source is the commit containing this record. The submission archive’s top-level directory includes that commit's unique abbreviated ID.

## Deliverable status

The local prototype integrates the original ANN, GA and ACO, independently validates explicit multi-trip schedules, and serves an eight-view dashboard with experimental evidence, what-if runs, local map fallback and presentation mode. Reports cover paired algorithms, exact trip ordering, frozen reference demand, robustness and sensitivity. The verified scope is an actual ANN with a workbook fleet on a synthetic road ring and a separate two-area control. Independent ANN accuracy and verified real-road operations remain pending.

The phase fixed ECharts callbacks that could act on a disposed instance during navigation, corrected stale validation evidence and clarified the GIS badge to describe a loader contract check. The methodology now distinguishes common demand changes from forecast-only bias. The local launcher checks runtime/data readiness, allows isolated loopback ports, builds the frontend, and stops both servers together. A compatible ESLint transitive dependency update moved `cross-spawn` from 7.0.6 to 7.1.2. The scientific archives and original algorithms were preserved.

## Executed tests

| Check | Observed outcome |
| --- | --- |
| `.venv/bin/python -m unittest discover -s tests -v` | 56 discovered, 54 passed, 2 skipped, 0 failed. Includes scientific regressions, loaders, original ANN runtime wiring, CLI and in-process API integration. Full run completed on the host in 14.24 s. Both skips require the Person 2 matrix. |
| `PYTHONPATH=ACO/src:ACO .venv/bin/python -m pytest -p no:cacheprovider --continue-on-collection-errors -q ACO/tests/aco` | 14 original standalone cases passed. One collection error, `ModuleNotFoundError: run_pipeline`, prevented both original real-matrix cases from executing. The suite exited 1. |
| Frontend strict TypeScript, ESLint and Vitest | TypeScript and ESLint passed. 19 tests passed across eight files. Includes forced WebGL startup failure and schematic recovery, playback, reports, comparison and presentation. The route-change integration test checks for disposed-chart warnings. |
| Python quality and dependency consistency | `compileall` ran on application, tests, and scripts. Ruff passed with `--select E9,F63,F7,F82` on the same Python source and the contract generator. `uv pip check` passed for 60 packages. |
| Vite production build and live HTTP | Build passed. FastAPI published 21 OpenAPI paths. Live checks covered readiness and gated ANN/GIS errors, scenario creation and readback, assignments, trip detail, geometry status, replay, predictions and environmental estimates. Browser requests exercised the proxy, explanation, exact benchmark, experiment and report routes. |
| Numerical archive reproduction | Five studies, 62 trial rows and 30 fixed-trip comparisons reproduced. IDs, plan hashes, non-timing JSON and CSV data, and printable HTML agree with the archived versions. All archived trial schedules passed validity checks. |

### Preserved legacy harness

The original ACO real-matrix file imports `project_paths`, `load_areas`, `load_trucks` and `load_waste_fallback` from the absent legacy `run_pipeline.py`. That module is absent locally and from recorded Git history. The legacy harness also resolves a GA path beneath `ACO/`, contains an unused, shape-invalid one-dimensional `DataFrame.where` expression, and expects specific directional distances and ACO to beat or match Nearest Neighbor. The actual dated Person 2 inputs are required to reconcile those expectations with their owners. The original project specification allows the integration entry point and signatures to vary. The supported CLI and API supply the integrated behavior, while a compatibility stub would leave the legacy path, data and assertion problems unresolved. The original tests retain their observed collection error.

### Production browser and reliability

Headless Chrome 157.0.8103.38 with Playwright 1.62.1 tested the built Vite preview and live loopback API. Non-loopback browser requests were blocked throughout. All eight views opened at 320, 390, 768, 1440 and 1920 px without settled document overflow. The same active run appeared in the run-aware views. The browser regression covered the following cases.

- Initial keyboard focus and visible skip link, A2 touch hit testing at each width, truck and trip selection, fit and zoom/reset, route visibility, demand height, and 2D and tilted schematics.
- Presentation and Atlas playback, pickup and depot unload events, end totals for all four trucks, scrubbing, speed, pause, restart, and retained position when closing expanded Atlas.
- Presentation slides, selected evidence, fullscreen entry and exit, Escape, restored launch-button focus, reduced-motion preference, and light/dark themes.
- Pinned 25% demand scenario, invalid multiplier handling, GIS readiness gating, independent replay, and the 15 km range-limited fixture with 6 kg uncollected. A simulated API outage produced the unavailable state.
- Archived robustness and sensitivity views, a fresh one-seed robustness run, exact tour comparisons, ANN and GA/ACO evidence, environmental factors, and six content-checked file downloads covering JSON, CSV and printable HTML.
- Three navigations away from active playback followed by chart mount and unmount. At idle the frame instrumentation and SVG checks showed zero outstanding animation-frame callbacks and no remaining chart SVG. The geographic chunk did not load on synthetic routes. The frontend test forced a WebGL initialization failure using its existing test fixture. Verified geographic camera, leg animation and live map teardown with Person 2 geometry are blocked. Windows, physical touch devices, Safari and Firefox were unexecuted.

Cold page render was 184 ms in the recorded browser run. From a fresh API process, the first ANN scenario including model load took 2.30 s. A separate warm request took 0.11 s. The five CLI studies took about 0.59, 4.00, 3.41, 5.28 and 3.52 s in methodology order, including process startup. These are host observations. The one Vite size warning was the lazy MapLibre chunk, 1,058.42 kB minified and 286.86 kB gzip. Chart runtime and shared renderer were about 336 and 178 kB minified. Code inspection covered explicit map removal, marker unsubscribe, observer disconnection, chart disposal and playback cancellation. [Browser run output](../results/phase6/browser.txt)

### Dependencies

Verified on Linux x86-64 with CPython 3.12.14, Node 24.22.1 and npm 11.19.1. The [Python lock](../requirements-linux-x86_64.lock.txt) records all 60 Python packages, including TensorFlow CPU 2.22.0, Keras 3.15.1, scikit-learn 1.9.1 and FastAPI 0.165.0. The [npm lock](../frontend/package-lock.json) records the frontend dependency tree.

Fresh Linux installs succeeded with pip and npm in disposable directories. The Python lock installed all 60 packages and `npm ci` installed 300 packages. npm flagged the installed ESLint 9 version as unsupported and warned about the esbuild install script under npm 11’s policy. A pinned-list `pip-audit` run checked all 60 Python packages and reported zero known advisories on the verification date.

The final npm audit reported two advisories after updating `cross-spawn`. ECharts currently uses SVG rendering with rich-text tooltips, and the custom local MapLibre view creates DOM markers with text and uses supplied geometry. The reviewed integrations did not show calls into the reported HTML features. This is a static applicability check. The registry recommends major upgrades for both libraries. Record them as dependency follow-up and reassess if HTML tooltips or third-party map content are added. [ECharts advisory](https://github.com/advisories/GHSA-fgmj-fm8m-jvvx) · [MapLibre advisory](https://github.com/maplibre/maplibre-gl-js/security/advisories/GHSA-jrc7-96c5-q579) · [Resolved cross-spawn advisory](https://github.com/advisories/GHSA-ghv9-86vm-4v8m)

## Scientific record

- The original single-row ANN callable and the batch adapter agreed within 0.00390625 kg across all 16 workbook area/day combinations. This compares inference implementations. The verified pipeline uses population, area, day type and area ID with the fitted transformer and inverse target scale. Evaluation metrics remain unavailable.
- Independent schedule arithmetic reconstructed the synthetic ring distances using graph traversal, summed ordered legs, and recalculated loads, unloads, remaining mass, cumulative daily range, utilization, and EGP/km cost. The default weekday at seed 42 served **180,132.92 kg** of planned demand in **30 trips**, with **207.75 synthetic km**, **92.85% payload utilization** and **5,342.625 EGP**. T1–T4 drove 26.25, 30, 135 and 16.5 km. In the two-area control the 10 kg truck collected A1 on both trips, unloaded 10 and 6 kg, and traveled 17 km. The shorter daily range dispatched only the 8 km trip, serving 10 of 16 kg with no range violation. A separate tampering regression rejected invalid capacity, unload, distance and conservation claims.
- All four eight-area arms used identical synthetic distances, demand, fleet, packing rules, validation and three paired seeds. Each of the 12 plans served all planned demand. GA changed assignments and consequent depot trip structure, saving 78.17 km with the visit-order method held at NN. Changing the visit-order method on GA assignments saved another 0.83 km on average. The effect sizes are specific to this workload.

| Eight-area baseline | Mean synthetic km | Sample SD km | Mean workbook-rate EGP | Mean trips |
| --- | ---: | ---: | ---: | ---: |
| Round Robin + NN | 288.00 | 0.00 | 6,418.125 | 34 |
| GA + NN | 209.83 | 1.44 | 5,346.833 | 30 |
| Round Robin + ACO | 283.75 | 0.00 | 6,299.125 | 34 |
| GA + ACO | 209.00 | 2.17 | 5,323.500 | 30 |

- Independent permutation checks reproduced the sampled exact lengths, heuristic distances and gaps. ACO missed the exact result in 2 of 24 eight-area comparisons and NN in 9. The mean gaps were 0.25 and 1.0625 km. The separate asymmetric control yielded 5 km exact and 22 km for both heuristics. Exact optimality applies to the ordering of the stated stops. The fleet schedule is heuristic and bounded.
- Against the same 181,541.37 kg dated synthetic reference, planned reference GA + ACO served 100% at 210 km mean. Frozen ANN GA + ACO served 178,660.17 kg, or 98.41%, at 209 km mean, leaving 2,881.20 kg. The independent seed-42 replay reproduced that shortfall directly from the worksheet. At −20% forecast bias shortfall rose to 37,435.03 kg. The high-bias arm served the reference and averaged 244.75 km. The nominal and 25% common demand-spike cases averaged 209.625 and 262.00 km. The three ACO ant-count levels tied at 209.625 km over two seeds.
- At 25 L/100 km, 15 EGP/L and 2.68 kg direct CO₂/L, the nominal 207.75 km yields **51.9375 L**, **779.0625 EGP** and **139.1925 kg direct CO₂**. The factors illustrate the equations. The workbook-rate cost and fuel cost are reported separately.

Raw comparison reports are in [Phase 3 results](../results/phase3). Independent calculations and timing evidence are in [independent-verification.json](../results/phase6/independent-verification.json). Rerun the five commands in the [methodology](EXPERIMENT_METHODOLOGY.md) with a temporary directory in place of `results/phase3`. Then run `.venv/bin/python scripts/verify-science.py --api http://127.0.0.1:8000 --reproduced /path/to/reproduced-results`.

## Remaining gates

Person 2’s directed matrix, representative points, transfer-station verification, matching directional geometry and road provenance are absent from the local handoff. Real routing returns `gis_manifest_missing` and HTTP 503. Independent evaluation requires Person 3’s attested train and disjoint test partitions, their hashes, model fingerprint and target provenance. The API returns `metrics: null`. Person 1 still needs to resolve the workbook population and A1 provenance differences. Future operational work includes confirming road restrictions, travel and service times, and collecting independent demand and fuel observations. [Input handoff contracts](SYSTEM_AND_API.md)

## Install, demonstrate and package

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux-x86_64.lock.txt
npm ci --prefix frontend
./scripts/start-local.sh
```

Open `http://127.0.0.1:4173/`, run the weekday scenario, and follow the [professor demonstration](DEMO_AND_HANDOVER.md). FastAPI OpenAPI is at `http://127.0.0.1:8000/docs`. The [README](../README.md) includes manual and PowerShell steps.

For the browser regression, provide Playwright 1.62.1 and Chromium or Chrome. Run `WASTEFLOW_PLAYWRIGHT_MODULE=/absolute/path/to/playwright/index.mjs WASTEFLOW_CHROME=/absolute/path/to/chrome node frontend/scripts/verify-browser.mjs http://127.0.0.1:4173/` while the API and rebuilt preview are running. The regression assumes the submission’s GIS-pending configuration.

The three-page [Task 6 report](../output/pdf/WasteFlow_Task_6_Report.pdf) includes the scientific comparison figure and tables. Run `./scripts/package-submission.sh` from the final local Git checkout to generate `submission/WasteFlow-<commit>.tar.gz` and its SHA-256 sidecar. Git archives the tracked tree, with no caches, environments, installed packages, credentials or Git metadata. Verify the extracted originals with `sha256sum -c docs/ORIGINAL_SHA256SUMS.txt`. The workflow uses `.wasteflow-git/` and has no configured remote.
