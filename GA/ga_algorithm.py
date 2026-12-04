import math
import random
import pandas as pd


def _parse_predicted_waste(predicted_waste):
    """Normalize predicted_waste into {area_id: waste_kg} dict."""
    if isinstance(predicted_waste, dict):
        return {str(k): float(v) for k, v in predicted_waste.items()}
    if isinstance(predicted_waste, pd.DataFrame):
        id_col = "area_id" if "area_id" in predicted_waste.columns else predicted_waste.columns[0]
        val_col = next(
            (c for c in ["predicted_waste_kg", "waste_kg", "prediction_kg"] if c in predicted_waste.columns),
            predicted_waste.columns[1],
        )
        return dict(zip(predicted_waste[id_col].astype(str), predicted_waste[val_col].astype(float)))
    if isinstance(predicted_waste, list):
        return {
            str(item["area_id"]): float(item.get("predicted_waste_kg", item.get("waste_kg")))
            for item in predicted_waste
        }
    raise ValueError("predicted_waste must be a dict, DataFrame, or list of dicts.")


def _parse_trucks(trucks):
    """Normalize trucks data (from DataFrame or list of dicts) into active truck units."""
    if isinstance(trucks, pd.DataFrame):
        records = trucks.to_dict(orient="records")
    elif isinstance(trucks, list):
        records = [dict(t) for t in trucks]
    else:
        raise ValueError("trucks must be a pandas DataFrame or list of dicts.")

    parsed = []
    for row in records:
        tid = str(row.get("truck_id", "")).strip()
        if not tid or tid.upper().startswith("TOTAL"):
            continue
        status = str(row.get("status", "Active")).lower()
        if "inactive" in status or "maintenance" in status:
            continue

        cap = float(row["capacity_kg"])
        if cap <= 0:
            raise ValueError(f"Truck {tid} capacity_kg must be greater than zero.")

        count = int(row.get("number_of_trucks", 1))
        for idx in range(count):
            unit_id = tid if count == 1 else f"{tid}_{idx + 1}"
            parsed.append({
                "truck_id": unit_id,
                "capacity_kg": cap,
                "cost_per_km_egp": float(row.get("cost_per_km_egp", row.get("cost_per_km", 20.0))),
                "max_range_km": float(row.get("max_range_km", row.get("max_range", 150.0))),
            })
    return parsed


def _estimate_trip_distance_km(assigned_areas, distance_matrix=None):
    """
    Estimate one round-trip distance (km) from Moharam Bek Transfer Station
    through the assigned areas and back.
    """
    if not assigned_areas:
        return 0.0

    # Use Person 2's GIS road distance matrix if provided
    if distance_matrix is not None:
        dm = distance_matrix.to_dict() if isinstance(distance_matrix, pd.DataFrame) else distance_matrix
        depot = next((k for k in ["Transfer_Station", "Moharam_Bek", "TS", "Depot"] if k in dm), None)
        if depot is not None and all(a in dm for a in assigned_areas):
            dist = float(dm[depot][assigned_areas[0]])
            for i in range(len(assigned_areas) - 1):
                dist += float(dm[assigned_areas[i]][assigned_areas[i + 1]])
            dist += float(dm[assigned_areas[-1]][depot])
            return dist

    # Fallback assumption when GIS distance_matrix is not yet connected:
    # 6.0 km round-trip (Moharam Bek <-> Ibrahimia) + 1.2 km per extra area stop
    return 6.0 + 1.2 * (len(assigned_areas) - 1)


def evaluate_chromosome(
    chromosome,
    area_ids,
    waste_map,
    truck_list,
    distance_matrix=None,
    alpha=1.0,
    beta=100.0,
    gamma=500.0,
):
    """
    Compute Fitness Cost = alpha * Operational_Cost_EGP + beta * Uncollected_Waste_kg + gamma * Range_Violation_km.
    Hard single-trip capacity is enforced via multi-trip capacity resets at the transfer station:
    trips = ceil(assigned_waste_kg / capacity_kg), guaranteeing 0 overload per trip.
    """
    num_trucks = len(truck_list)
    truck_areas = {t_idx: [] for t_idx in range(num_trucks)}
    uncollected_waste = 0.0

    for area_idx, t_idx in enumerate(chromosome):
        area_id = area_ids[area_idx]
        if 0 <= t_idx < num_trucks:
            truck_areas[t_idx].append(area_id)
        else:
            uncollected_waste += waste_map[area_id]

    total_distance_km = 0.0
    total_cost_egp = 0.0
    total_trips = 0
    range_violation_km = 0.0

    for t_idx, areas in truck_areas.items():
        if not areas:
            continue
        truck = truck_list[t_idx]
        assigned_waste = sum(waste_map[a] for a in areas)

        # Hard capacity constraint per trip -> multiple trips with capacity reset at Moharam Bek
        trips = math.ceil(assigned_waste / truck["capacity_kg"])
        one_trip_km = _estimate_trip_distance_km(areas, distance_matrix)
        truck_km = trips * one_trip_km
        truck_cost = truck_km * truck["cost_per_km_egp"]

        total_trips += trips
        total_distance_km += truck_km
        total_cost_egp += truck_cost

        if truck_km > truck["max_range_km"]:
            range_violation_km += (truck_km - truck["max_range_km"])

    fitness_cost = (
        alpha * total_cost_egp
        + beta * uncollected_waste
        + gamma * range_violation_km
    )

    return {
        "fitness_cost": round(fitness_cost, 2),
        "total_cost_egp": round(total_cost_egp, 2),
        "total_distance_km": round(total_distance_km, 2),
        "total_trips": total_trips,
        "uncollected_waste_kg": round(uncollected_waste, 2),
        "capacity_violations": 0,
        "range_violation_km": round(range_violation_km, 2),
        "feasible": (uncollected_waste == 0.0 and range_violation_km == 0.0),
    }


def assign_trucks(
    predicted_waste,
    trucks,
    distance_matrix=None,
    pop_size=40,
    generations=80,
    crossover_rate=0.8,
    mutation_rate=0.15,
    seed=42,
):
    """
    Main callable function for Person 4 (Genetic Algorithm).
    Assigns each collection area (A1..A8) to an active truck (T1..T4) to minimize
    total operational cost and trips while enforcing hard per-trip truck capacities.

    Parameters
    ----------
    predicted_waste : dict | pd.DataFrame | list[dict]
        Daily waste demand in kg/day per area_id (from Person 3's predict_waste).
    trucks : pd.DataFrame | list[dict]
        Fleet specifications containing truck_id, capacity_kg, cost_per_km_egp, etc. (from Person 1).
    distance_matrix : pd.DataFrame | dict | None, optional
        Road distance matrix in km (from Person 2). Uses fallback estimate if None.

    Returns
    -------
    dict
        {
            "assignments": {truck_id: [area_id, ...]},  # Direct input for Person 5 (ACO)
            "truck_details": {truck_id: {...}},         # Per-truck load, trips, cost breakdown
            "summary": {...},                           # Total cost, distance, trips, feasibility
            "convergence_history": [float, ...],        # Best fitness cost per generation
        }
    """
    rng = random.Random(seed)
    waste_map = _parse_predicted_waste(predicted_waste)
    truck_list = _parse_trucks(trucks)

    if not waste_map:
        raise ValueError("predicted_waste cannot be empty.")
    if not truck_list:
        raise ValueError("No active trucks available in trucks data.")

    area_ids = sorted(waste_map.keys())
    num_areas = len(area_ids)
    num_trucks = len(truck_list)

    # Step 1: Initialize random population (chromosome[i] = truck index assigned to area i)
    population = [
        [rng.randrange(num_trucks) for _ in range(num_areas)]
        for _ in range(pop_size)
    ]

    best_chrom = None
    best_eval = None
    convergence_history = []

    # Step 2: Evolutionary optimization loop
    for _ in range(generations):
        scored = []
        for chrom in population:
            ev = evaluate_chromosome(chrom, area_ids, waste_map, truck_list, distance_matrix)
            scored.append((ev["fitness_cost"], chrom, ev))

        scored.sort(key=lambda x: x[0])
        if best_eval is None or scored[0][0] < best_eval["fitness_cost"]:
            best_chrom = list(scored[0][1])
            best_eval = scored[0][2]

        convergence_history.append(best_eval["fitness_cost"])

        # Elitism: keep top 2 individuals unchanged
        next_pop = [list(scored[0][1])]
        if pop_size > 1:
            next_pop.append(list(scored[1][1]))

        # Tournament Selection + Single-Point Crossover + Random Reset Mutation
        while len(next_pop) < pop_size:
            p1 = min(rng.sample(scored, k=min(3, pop_size)), key=lambda x: x[0])[1]
            p2 = min(rng.sample(scored, k=min(3, pop_size)), key=lambda x: x[0])[1]

            if rng.random() < crossover_rate and num_areas > 1:
                cut = rng.randint(1, num_areas - 1)
                c1 = p1[:cut] + p2[cut:]
                c2 = p2[:cut] + p1[cut:]
            else:
                c1, c2 = list(p1), list(p2)

            for child in (c1, c2):
                for i in range(num_areas):
                    if rng.random() < mutation_rate:
                        child[i] = rng.randrange(num_trucks)
                if len(next_pop) < pop_size:
                    next_pop.append(child)

        population = next_pop

    # Step 3: Build clean output dictionaries for Person 5 and Person 6
    assignments = {t["truck_id"]: [] for t in truck_list}
    for area_idx, t_idx in enumerate(best_chrom):
        assignments[truck_list[t_idx]["truck_id"]].append(area_ids[area_idx])

    truck_details = {}
    for t in truck_list:
        tid = t["truck_id"]
        areas = assignments[tid]
        w_kg = sum(waste_map[a] for a in areas)
        trips = math.ceil(w_kg / t["capacity_kg"]) if areas else 0
        avg_load = (w_kg / trips) if trips > 0 else 0.0
        util_pct = (avg_load / t["capacity_kg"] * 100.0) if trips > 0 else 0.0
        est_km = trips * _estimate_trip_distance_km(areas, distance_matrix)
        est_cost = est_km * t["cost_per_km_egp"]

        truck_details[tid] = {
            "assigned_areas": areas,
            "total_waste_kg": round(w_kg, 2),
            "capacity_per_trip_kg": t["capacity_kg"],
            "trips_required": trips,
            "avg_load_per_trip_kg": round(avg_load, 2),
            "trip_capacity_utilization_pct": round(util_pct, 1),
            "estimated_distance_km": round(est_km, 2),
            "estimated_cost_egp": round(est_cost, 2),
        }

    return {
        "assignments": assignments,
        "truck_details": truck_details,
        "summary": best_eval,
        "convergence_history": convergence_history,
    }


def baseline_assign_trucks(predicted_waste, trucks, distance_matrix=None):
    """Simple Round-Robin baseline assignment used to benchmark GA performance."""
    waste_map = _parse_predicted_waste(predicted_waste)
    truck_list = _parse_trucks(trucks)
    area_ids = sorted(waste_map.keys())
    num_trucks = len(truck_list)

    chrom = [i % num_trucks for i in range(len(area_ids))]
    ev = evaluate_chromosome(chrom, area_ids, waste_map, truck_list, distance_matrix)

    assignments = {t["truck_id"]: [] for t in truck_list}
    for area_idx, t_idx in enumerate(chrom):
        assignments[truck_list[t_idx]["truck_id"]].append(area_ids[area_idx])

    return {
        "assignments": assignments,
        "summary": ev,
    }


if __name__ == "__main__":
    # Sample test using Person 1's Ibrahimia baseline data
    sample_predicted_waste = {
        "A1": 21560.0,
        "A2": 26520.0,
        "A3": 23288.0,
        "A4": 21390.0,
        "A5": 31320.0,
        "A6": 17238.0,
        "A7": 16380.0,
        "A8": 14996.0,
    }

    sample_trucks = [
        {"truck_id": "T1", "capacity_kg": 6000, "cost_per_km_egp": 22.5, "max_range_km": 150},
        {"truck_id": "T2", "capacity_kg": 6000, "cost_per_km_egp": 22.5, "max_range_km": 150},
        {"truck_id": "T3", "capacity_kg": 8000, "cost_per_km_egp": 28.0, "max_range_km": 180},
        {"truck_id": "T4", "capacity_kg": 4000, "cost_per_km_egp": 18.0, "max_range_km": 120},
    ]

    baseline_res = baseline_assign_trucks(sample_predicted_waste, sample_trucks)
    ga_res = assign_trucks(sample_predicted_waste, sample_trucks)

    print("=== BASELINE (Round-Robin) ===")
    print("Assignments:", baseline_res["assignments"])
    print("Summary:    ", baseline_res["summary"])

    print("\n=== GENETIC ALGORITHM (GA) ===")
    print("Assignments:", ga_res["assignments"])
    print("Summary:    ", ga_res["summary"])
    print("\nPer-Truck Breakdown:")
    for tid, details in ga_res["truck_details"].items():
        print(f"  {tid}: {details}")