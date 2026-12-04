# Demonstration and handover

## Professor-facing walkthrough

1. Launch from the repository root with `./scripts/start-local.sh` and open `http://127.0.0.1:4173/`. In System Validation, show ANN readiness and the pending GIS and independent evaluation gates.
2. In Operations Overview, select **Run weekday scenario**. The default seed 42 plans 180.13 t, 30 trips, and 207.75 synthetic km. Track the run ID as you move through the views.
3. In Waste Intelligence, compare Weekday and Weekend predictions, then open recorded solver evidence. Explain fitted preprocessing and synthetic training targets. In Fleet Management, expand a vehicle’s depot trips and open one in Route Atlas.
4. Select a truck, area and trip in Atlas. Toggle demand height and the tilted schematic. Start schedule playback and scrub over a pickup and an unload. Explain why a large area can be served on several trips. Use System Validation to repeat the independent replay.
5. In Simulation Lab, pin the active run, choose **Surge ×1.25**, execute, and show both coverage and distance. For a simple adverse case, choose **Directed test fixture**, reset demand to **Nominal ×1**, set T1’s daily range to 15 km in **Vehicle payload and range**, and execute. The result has 10 of 16 kg collected, 8 km, and 6 kg uncollected.
6. In Experiment Laboratory, show four paired arms, the forecast/reference replay, exact trip comparisons, robustness and sensitivity. In Reports, open the printable HTML and demonstrate JSON and CSV exports. For an environmental example on the nominal run, enter 25 L/100 km, 15 EGP/L and 2.68 kg CO₂/L with an illustrative assumption label.
7. Return to Operations Overview and open **Presentation** for the eleven-slide sequence. Use the slide selector or arrow keys. Use **Fullscreen** and **Leave fullscreen**, then **Exit presentation** or Escape.

## Presentation talking points

- Task 6 connects the original ANN, GA and ACO using consistent identifiers, units and directed distance contracts. The scheduler and independent replay make the outputs operationally interpretable.
- For the eight-area synthetic workload, GA + NN reduces mean distance by 78.17 km versus RR + NN. Switching GA + NN to GA + ACO reduces it by another 0.83 km. Assignment and trip structure explain most of the reduction in this comparison path.
- Exact routing evaluates visit order for a fixed stop set. ACO is stochastic and can miss the optimum. The asymmetric test demonstrated a 17 km gap for both heuristics.
- The forecast plan traveled 1 km less on average and simultaneously left 2,881.20 kg of the synthetic reference demand unserved. A −20% forecast bias widened the shortfall to 37,435.03 kg in the stress trials.
- The missing matrix and split govern the remaining real-road and accuracy claims. Published collection, fuel, or carbon improvements for Ibrahimia require additional evidence.

## Person 6 contribution

Shared input contracts, protected model loading, directed algorithm adapters, capacity-aware multi-trip scheduling, independent replay, FastAPI and the eight dashboard workspaces, map and playback interactions, report and presentation workflows, paired experiments, exact benchmarks, local packaging, and final verification. Persons 1, 3, 4 and 5 supplied the workbook and algorithm artifacts. Person 2 owns the verified GIS handoff.

## Submission checklist

- Check all 24 team hashes with `sha256sum -c docs/ORIGINAL_SHA256SUMS.txt` from the source root.
- Start the local demo and verify the default run, range-limited control, and independent replay. Retain the original study artifacts for the presentation.
- Include the report, original PDFs, model artifacts, source data, algorithm implementations, npm lockfile, Python requirements and lock, application source, tests, and verification files.
- Record the source commit from the archive top-level directory and use the accompanying archive SHA-256. The archive is generated from tracked files of the final local commit.
- Keep the pending GIS, ANN evaluation, and workbook provenance actions visible. Use the [handoff contracts](SYSTEM_AND_API.md) and the [verification record](FINAL_VERIFICATION.md) when new evidence arrives.
