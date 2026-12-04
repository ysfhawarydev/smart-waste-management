# WasteFlow

WasteFlow is a university prototype for planning municipal waste collection in Ibrahimia, Alexandria. It runs the supplied ANN, assigns collection areas with a genetic algorithm, packs explicit depot trips, orders each trip with ant colony optimization, and independently replays the resulting schedule. FastAPI serves a local React dashboard and scientific reports. The default demonstration uses the actual ANN and workbook fleet on a labeled synthetic directed road ring.

## Install and run

Use CPython 3.12 and Node.js 22.12 or later with npm. Use the repository root for the commands below. The locked Python versions were verified on Linux x86-64.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux-x86_64.lock.txt
npm ci --prefix frontend
./scripts/start-local.sh
```

Open [the dashboard](http://127.0.0.1:4173/) and select **Run weekday scenario**. [OpenAPI](http://127.0.0.1:8000/docs) is available while the application is running. Ctrl+C stops both processes. If the standard ports are in use, run `WASTEFLOW_API_PORT=8186 WASTEFLOW_UI_PORT=5186 ./scripts/start-local.sh` and open `http://127.0.0.1:5186/`. The synthetic demo works offline after installation and uses no map tile service.

### Manual start

Run the API in one terminal and the dashboard in a second terminal. On Linux, use the Python interpreter from the project venv.

```sh
.venv/bin/python -m uvicorn wasteflow.api:create_app --factory --host 127.0.0.1 --port 8000
```

```sh
npm run build --prefix frontend
npm run preview --prefix frontend
```

For frontend development, use `npm run dev --prefix frontend` and open `http://127.0.0.1:5173/`. Both Vite modes proxy `/api/v1` to the local API. To change the API port manually, set `WASTEFLOW_API_PORT` in the dashboard terminal and use the same port in Uvicorn.

On Windows PowerShell with 64-bit CPython 3.12 and Node.js, use the following in the API terminal. Run the same npm commands shown above in a second terminal after installation. These Windows commands are supplied for convenience and were unexecuted in the Linux verification environment. Python wheel availability and the CPU runtime must be checked on the target host.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ann.txt
npm.cmd ci --prefix frontend
.\.venv\Scripts\python.exe -m uvicorn wasteflow.api:create_app --factory --host 127.0.0.1 --port 8000
```

Use `npm.cmd run build --prefix frontend` and `npm.cmd run preview --prefix frontend` in PowerShell if script execution policy blocks the npm wrapper. WSL on x86-64 can use the Linux installation steps if native wheels are unavailable.

## Evidence and handover

| Read | Contents |
| --- | --- |
| [Academic report](output/pdf/WasteFlow_Task_6_Report.pdf) | Task 6, integration, measured results, comparison figure, and limitations |
| [System and API](docs/SYSTEM_AND_API.md) | Architecture, inputs, endpoint contracts, provenance, and GIS and ANN handoffs |
| [Experiment methodology](docs/EXPERIMENT_METHODOLOGY.md) | Paired trials, frozen replay, exact benchmark scope, reports, and reproduction |
| [Final verification](docs/FINAL_VERIFICATION.md) | Test outcomes, browser evidence, known issues, and source milestones |
| [Demo and handover](docs/DEMO_AND_HANDOVER.md) | Professor-facing walkthrough, presentation talking points, and submission checklist |
| [Experiment artifacts](results/phase3) | Five reproducible studies with JSON, CSV, and printable HTML |

The verified Person 2 GIS bundle and owner-attested independent ANN evaluation split remain pending. Simulated demand and distances support the local prototype. Operational conclusions for Ibrahimia and independent ANN MAE and RMSE require their respective handoffs. Verify the 24 original files with `sha256sum -c docs/ORIGINAL_SHA256SUMS.txt`.
