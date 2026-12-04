// Generated from FastAPI OpenAPI by frontend/scripts/generate-contract.py.

export type ACOSettings = { "n_ants"?: number; "n_iterations"?: number; "alpha"?: number; "beta"?: number; "rho"?: number; "patience"?: number; "q"?: number; "elitist_weight"?: number }
export type ACOTrace = { "seed": number; "iterations_run": number; "stopped_early": boolean; "parameters": Record<string, number>; "best_distance_by_iteration_km": Array<number> }
export type Algorithms = { "assignment"?: "ga" | "round_robin"; "routing"?: "aco" | "nearest_neighbor"; "ga"?: GASettings; "aco"?: ACOSettings }
export type AnnExplainRequest = { "area_id": string; "day_type": "Weekday" | "Weekend"; "feature": "population" | "area_km2"; "multipliers": Array<number> }
export type Area = { "area_id": string; "name": string; "population": number; "area_km2": number; "reference_kg_per_day": number; "data_status": string; "source_reference": string }
export type AreaDemand = { "area_id": string; "waste_kg": number }
export type AreaScale = { "area_id": string; "multiplier": number }
export type AssignmentResult = { "assignments": Array<TruckAssignment>; "ga_estimates": Record<string, number | boolean> | null; "convergence_history": Array<number>; "ga_objective": "egp" | "distance_surrogate" | null; "truck_estimates": Array<GATruckEstimate> }
export type BenchmarkRequest = { "mode"?: "fixture" | "ann_fixture" | "reference"; "stops": Array<string>; "seed"?: number; "aco"?: ACOSettings }
export type CollectionEvent = { "area_id": string; "pickup_kg": number; "load_after_kg": number }
export type DataStatus = { "ready": boolean; "code": string; "message": string }
export type DatasetMetadata = { "provenance": Provenance; "areas": Array<Area>; "historical_records": number; "first_date": string | null; "last_date": string | null; "historical_data_statuses": Array<string>; "issues": Array<SourceIssue> }
export type EnvironmentRequest = { "factors": FuelFactors_Input; "baseline_run_id"?: string | null }
export type EnvironmentResponse = { "estimate": FuelEstimate; "baseline": FuelEstimate | null; "comparison": Record<string, number | null> | null }
export type ErrorDetail = { "code": string; "message": string; "fields": Array<ErrorField> }
export type ErrorField = { "location": Array<string | number>; "message": string }
export type ErrorResponse = { "error": ErrorDetail }
export type Experiment = { "experiment_id": string; "state": "completed" | "completed_with_invalid_trials"; "manifest": Record<string, unknown>; "trials": Array<Trial>; "aggregates": Record<string, Record<string, Summary>>; "paired_differences_from_baseline": Record<string, Record<string, Summary>>; "ranking": Array<string> | null; "fixed_trip_benchmarks": Array<RouteBenchmark> }
export type ExperimentRequest = { "scenario"?: Scenario; "kind"?: "baselines" | "prediction" | "robustness" | "sensitivity"; "seeds"?: Array<number>; "parameter"?: string | null; "levels"?: Array<number> }
export type FleetMetadata = { "provenance": Provenance; "trucks": Array<Truck> }
export type FuelEstimate = { "distance_km": number; "fuel_liters": number | null; "fuel_cost_egp": number | null; "direct_co2_kg": number | null; "factors": FuelFactors_Output; "scope": string }
export type FuelFactors_Input = { "provenance": string; "liters_per_100_km"?: number | null; "egp_per_liter"?: number | null; "kg_co2_per_liter"?: number | null }
export type FuelFactors_Output = { "provenance": string; "liters_per_100_km": number | null; "egp_per_liter": number | null; "kg_co2_per_liter": number | null }
export type GASettings = { "pop_size"?: number; "generations"?: number; "crossover_rate"?: number; "mutation_rate"?: number }
export type GATruckEstimate = { "truck_id": string; "assigned_demand_kg": number; "estimated_trips": number; "estimated_distance_km": number; "estimated_cost_egp": number | null }
export type GISPoint = { "node_id": string; "longitude": number; "latitude": number }
export type GeometryLeg = { "leg": Leg; "coordinates": Array<[number, number]> | null }
export type Health = { "state": "ready" | "degraded"; "ann_run_ready": boolean; "reference_run_ready": boolean; "fixture_run_ready": boolean; "dataset": DataStatus; "ann": DataStatus; "gis": DataStatus; "geometry": DataStatus; "ann_model_loaded": boolean }
export type HistoricalDemand = { "record_id": string; "area_id": string; "date": string; "day_type": "Weekday" | "Weekend"; "season": string; "waste_kg": number; "data_status": string }
export type Leg = { "origin": string; "destination": string; "distance_km": number }
export type OptimizationResult = { "state": "completed" | "partial" | "unserved" | "invalid"; "seed": number; "demand": PlanningDemand; "fleet_provenance": Provenance; "matrix_provenance": Provenance; "assignment": AssignmentResult; "plan": Plan; "validation": ValidationReport; "runtime_seconds": number; "source_issues": Array<SourceIssue> }
export type Plan = { "assignments": Array<TruckAssignment>; "trips": Array<Trip>; "uncollected": Array<AreaDemand>; "reasons": Array<PlanIssue> }
export type PlanIssue = { "code": string; "message": string; "truck_id": string | null; "trip_index": number | null }
export type PlanningDemand = { "mode": "ann" | "reference" | "fixture"; "values": Array<AreaDemand>; "provenance": Provenance; "day_type": "Weekday" | "Weekend" | null; "reference_date": string | null }
export type PredictionRequest = { "day_type": "Weekday" | "Weekend" }
export type Provenance = { "kind": "workbook" | "ann" | "gis" | "fixture"; "source": string; "detail": string; "sha256": string | null }
export type RouteBenchmark = { "stops": Array<string>; "seed": number; "exact": Tour; "aco": Tour; "nearest_neighbor": Tour; "aco_gap_km": number; "aco_gap_pct": number | null; "nearest_neighbor_gap_km": number; "nearest_neighbor_gap_pct": number | null; "aco_convergence_km": Array<number>; "matrix_provenance": Provenance; "scope": string }
export type RunGeometry = { "state": "available" | "partial" | "unavailable"; "points": Array<GISPoint>; "points_provenance": Provenance | null; "roads_provenance": Provenance | null; "trips": Array<TripGeometry> }
export type RunRequest = { "mode"?: "ann" | "reference" | "fixture"; "seed"?: number; "day_type"?: "Weekday" | "Weekend" | null; "reference_date"?: string | null }
export type RunResponse = { "run_id": string; "result": OptimizationResult }
export type Scenario = { "mode"?: "fixture" | "reference" | "ann" | "ann_fixture"; "day_type"?: "Weekday" | "Weekend" | null; "reference_date"?: string | null; "demand_multiplier"?: number; "areas"?: Array<AreaScale>; "trucks"?: Array<TruckChange>; "algorithms"?: Algorithms }
export type ScenarioRequest = { "scenario"?: Scenario; "seed"?: number }
export type SourceIssue = { "code": string; "message": string }
export type Summary = { "n": number; "unavailable": number; "mean": number | null; "sample_std": number | null; "median": number | null; "minimum": number | null; "maximum": number | null }
export type Tour = { "route": Array<string>; "distance_km": number; "runtime_seconds": number }
export type Trial = { "variant": string; "seed": number; "state": string; "valid": boolean; "plan_sha256": string; "planning": Array<AreaDemand>; "reference": Array<AreaDemand> | null; "metrics": Record<string, number | null>; "reason_codes": Array<string>; "simulated_error_multipliers": Record<string, number> }
export type Trip = { "truck_id": string; "index": number; "departure_depot": string; "return_depot": string; "starting_load_kg": number; "stops": Array<CollectionEvent>; "legs": Array<Leg>; "unloaded_kg": number; "distance_km": number; "aco": ACOTrace | null }
export type TripGeometry = { "truck_id": string; "trip_index": number; "legs": Array<GeometryLeg> }
export type Truck = { "truck_id": string; "capacity_kg": number; "cost_per_km_egp": number | null; "max_range_km": number; "active": boolean; "status": string }
export type TruckAssignment = { "truck_id": string; "area_ids": Array<string> }
export type TruckChange = { "truck_id": string; "active"?: boolean | null; "capacity_kg"?: number | null; "max_range_km"?: number | null }
export type TruckMetrics = { "truck_id": string; "planned_collected_kg": number; "distance_km": number; "estimated_cost_egp": number | null; "capacity_utilization_pct": number | null; "trip_count": number; "capacity_violations": number; "range_violation_km": number }
export type ValidationReport = { "valid": boolean; "feasible": boolean; "issues": Array<PlanIssue>; "planning_demand_kg": number; "predicted_demand_kg": number | null; "planned_collected_kg": number; "uncollected_kg": number; "coverage_pct": number; "distance_km": number; "estimated_cost_egp": number | null; "capacity_utilization_pct": number | null; "trip_count": number; "capacity_violations": number; "range_violations": number; "trucks": Array<TruckMetrics> }

export interface Routes {
  "GET /health": { response: Health; body: never }
  "GET /dataset": { response: DatasetMetadata; body: never }
  "GET /dataset/history": { response: Array<HistoricalDemand>; body: never }
  "GET /fleet": { response: FleetMetadata; body: never }
  "POST /predictions": { response: PlanningDemand; body: PredictionRequest }
  "POST /runs": { response: RunResponse; body: RunRequest }
  "GET /runs/{run_id}": { response: RunResponse; body: never }
  "GET /runs/{run_id}/assignments": { response: AssignmentResult; body: never }
  "GET /runs/{run_id}/trips": { response: Array<Trip>; body: never }
  "GET /runs/{run_id}/trips/{truck_id}/{trip_index}": { response: Trip; body: never }
  "GET /runs/{run_id}/geometry": { response: RunGeometry; body: never }
  "POST /runs/{run_id}/validate": { response: ValidationReport; body: never }
  "POST /scenarios": { response: RunResponse; body: ScenarioRequest }
  "POST /experiments": { response: Experiment; body: ExperimentRequest }
  "GET /experiments/{experiment_id}": { response: Experiment; body: never }
  "GET /experiments/{experiment_id}/report/{format}": { response: unknown; body: never }
  "POST /benchmarks/exact": { response: RouteBenchmark; body: BenchmarkRequest }
  "POST /ann/explainability": { response: unknown; body: AnnExplainRequest }
  "GET /ann/evaluation": { response: unknown; body: never }
  "GET /runs/{run_id}/explainability": { response: unknown; body: never }
  "POST /runs/{run_id}/environmental": { response: EnvironmentResponse; body: EnvironmentRequest }
}
