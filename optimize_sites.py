"""Optimize EV charger locations.

Run from the repository root with: python3 optimize_sites.py
Gurobi and a valid Gurobi license are required.
"""
import json
from pathlib import Path

import gurobipy as gp
import matplotlib.pyplot as plt
import pandas as pd
from gurobipy import GRB

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "final"

# Scenario settings
BUDGET = 150_000
COST_PER_PORT = {"surface_lot": 3_500, "garage": 3_500, "curb": 3_500}
SITE_TIERS = {1, 2, 3, 4}
WALK_LIMIT = 400
DEMAND_COLUMN = "ports_needed"
MAX_GAP = 0.0001


def load_data():
    demand = pd.read_csv(DATA / "step2_demand_bg.csv", dtype={"GEOID": str})
    demand["model_block_group"] = demand["model_block_group"].astype("boolean").fillna(False)
    demand = demand.loc[demand["model_block_group"]].copy()
    demand = demand.dropna(subset=[DEMAND_COLUMN, "demand_lon", "demand_lat"])
    demand = demand.set_index("GEOID", drop=False)
    demand["demand"] = pd.to_numeric(demand[DEMAND_COLUMN], errors="raise")

    sites = pd.read_csv(DATA / "candidate_sites.csv", dtype={"site_id": str})
    sites = sites.loc[sites["tier"].isin(SITE_TIERS)].copy()
    sites["cost"] = sites["cost_class"].map(COST_PER_PORT)
    if sites["cost"].isna().any():
        raise ValueError("A candidate site has no configured cost")

    bg_ids = set(demand.index)
    site_ids = set(sites["site_id"])
    site_pairs = pd.read_csv(
        DATA / "distances_bg_site.csv", dtype={"GEOID": str, "site_id": str}
    )
    site_pairs = site_pairs.loc[
        site_pairs["GEOID"].isin(bg_ids)
        & site_pairs["site_id"].isin(site_ids)
        & (site_pairs["walk_m_est"] <= WALK_LIMIT),
        ["GEOID", "site_id"],
    ].drop_duplicates()

    stations = pd.read_csv(DATA / "distances_bg_station.csv", dtype={"GEOID": str})
    stations["open_to_all"] = stations["open_to_all"].astype("boolean").fillna(False)
    stations = stations.loc[
        stations["GEOID"].isin(bg_ids)
        & stations["open_to_all"]
        & (stations["walk_m_est"] <= WALK_LIMIT)
        & (stations["ports_open_to_all"] > 0)
    ].copy()
    stations["station_site_id"] = stations["station_site_id"].astype(str)
    if stations.groupby("station_site_id")["ports_open_to_all"].nunique().gt(1).any():
        raise ValueError("Existing station capacity is inconsistent across distance rows")

    params = json.loads((DATA / "step2_parameters.json").read_text())
    credit = params["assumptions"]["existing_port_credit"]["base"]
    return demand, sites, site_pairs, stations, float(credit)


def solve(demand, sites, site_pairs, stations, credit):
    bgs = demand.index.to_list()
    site_ids = sites["site_id"].to_list()
    station_caps = (
        stations.drop_duplicates("station_site_id")
        .set_index("station_site_id")["ports_open_to_all"]
        .to_dict()
    )
    station_ids = list(station_caps)
    station_pairs = stations[["GEOID", "station_site_id"]].drop_duplicates()

    sites_for_bg = site_pairs.groupby("GEOID")["site_id"].apply(list).to_dict()
    bgs_for_site = site_pairs.groupby("site_id")["GEOID"].apply(list).to_dict()
    stations_for_bg = station_pairs.groupby("GEOID")["station_site_id"].apply(list).to_dict()
    bgs_for_station = station_pairs.groupby("station_site_id")["GEOID"].apply(list).to_dict()
    site_edges = list(site_pairs[["GEOID", "site_id"]].itertuples(index=False, name=None))
    station_edges = list(station_pairs.itertuples(index=False, name=None))

    model = gp.Model("Boston EV charger placement")
    model.Params.OutputFlag = 0
    model.Params.TimeLimit = 300
    model.Params.MIPGap = MAX_GAP

    max_ports = sites.set_index("site_id")["max_ports"].to_dict()
    costs = sites.set_index("site_id")["cost"].to_dict()
    demand_values = demand["demand"].to_dict()

    x = model.addVars(site_ids, vtype=GRB.INTEGER, lb=0, ub=max_ports, name="ports")
    y_site = model.addVars(site_edges, lb=0, name="site_service")
    y_station = model.addVars(station_edges, lb=0, name="station_service")
    unmet = model.addVars(bgs, lb=0, ub=demand_values, name="unmet")

    model.addConstr(
        gp.quicksum(costs[s] * x[s] for s in site_ids) <= BUDGET, name="budget"
    )
    model.addConstrs(
        (
            gp.quicksum(y_site[b, s] for s in sites_for_bg.get(b, []))
            + gp.quicksum(y_station[b, e] for e in stations_for_bg.get(b, []))
            + unmet[b] == demand_values[b]
            for b in bgs
        ),
        name="demand",
    )
    model.addConstrs(
        (
            gp.quicksum(y_site[b, s] for b in bgs_for_site.get(s, [])) <= x[s]
            for s in site_ids
        ),
        name="site_capacity",
    )
    model.addConstrs(
        (
            gp.quicksum(y_station[b, e] for b in bgs_for_station.get(e, []))
            <= credit * station_caps[e]
            for e in station_ids
        ),
        name="station_capacity",
    )
    model.setObjective(gp.quicksum(unmet[b] for b in bgs), GRB.MINIMIZE)
    model.optimize()

    if model.Status != GRB.OPTIMAL and not (
        model.Status == GRB.TIME_LIMIT
        and model.SolCount > 0
        and model.MIPGap <= MAX_GAP
    ):
        raise RuntimeError(
            f"Gurobi did not solve within the {MAX_GAP:.2%} gap: "
            f"status={model.Status}, solutions={model.SolCount}"
        )

    ports = {s: round(x[s].X) for s in site_ids}
    site_service = {
        s: sum(y_site[b, s].X for b in bgs_for_site.get(s, []))
        for s in site_ids
    }
    new_service = {
        b: sum(y_site[b, s].X for s in sites_for_bg.get(b, []))
        for b in bgs
    }
    existing_service = {
        b: sum(y_station[b, e].X for e in stations_for_bg.get(b, []))
        for b in bgs
    }
    station_service = {
        e: sum(y_station[b, e].X for b in bgs_for_station.get(e, []))
        for e in station_ids
    }

    spent = sum(costs[s] * ports[s] for s in site_ids)
    if spent > BUDGET + 1e-6:
        raise RuntimeError("Solution exceeds the budget")
    if any(ports[s] > max_ports[s] or site_service[s] > ports[s] + 1e-6 for s in site_ids):
        raise RuntimeError("Solution exceeds candidate site capacity")
    if any(station_service[e] > credit * station_caps[e] + 1e-6 for e in station_ids):
        raise RuntimeError("Solution exceeds existing station capacity")
    if any(
        abs(existing_service[b] + new_service[b] + unmet[b].X - demand_values[b]) > 1e-6
        for b in bgs
    ):
        raise RuntimeError("Solution does not balance block-group demand")

    selected = sites.loc[sites["site_id"].map(ports).gt(0)].copy()
    selected["ports_added"] = selected["site_id"].map(ports)
    selected["site_service_assigned"] = selected["site_id"].map(site_service)
    selected["installation_cost"] = selected["site_id"].map(costs) * selected["ports_added"]

    block_results = demand[[
        "GEOID", "demand_lon", "demand_lat", "demand", "ej_income"
    ]].copy()
    block_results["existing_service"] = block_results.index.map(existing_service)
    block_results["new_service"] = block_results.index.map(new_service)
    block_results["unmet_demand"] = block_results.index.map(
        {b: unmet[b].X for b in bgs}
    )
    return model, selected, block_results


def save_map(demand, sites, selected, spend):
    fig, ax = plt.subplots(figsize=(10, 9), constrained_layout=True)
    points = ax.scatter(
        demand["demand_lon"], demand["demand_lat"], c=demand["demand"],
        s=14, cmap="YlOrRd", alpha=0.65, edgecolors="none",
        label="Block-group demand",
    )
    ax.scatter(sites["lon"], sites["lat"], s=10, marker=".", color="#526575",
               alpha=0.35, label="Candidate site")
    if not selected.empty:
        ax.scatter(
            selected["lon"], selected["lat"], s=90 + 14 * selected["ports_added"],
            marker="*", color="#176b55", edgecolors="white", label="Selected site",
        )
    fig.colorbar(points, ax=ax, shrink=0.75, label="Demand (port-equivalents)")
    ax.set_title(f"{selected['ports_added'].sum()} ports | ${spend:,} / ${BUDGET:,} budget")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(alpha=0.4)
    ax.legend()
    fig.savefig(DATA / "step3_optimization_map.png", dpi=200)
    plt.close(fig)


def main():
    demand, sites, site_pairs, stations, credit = load_data()
    model, selected, block_results = solve(
        demand, sites, site_pairs, stations, credit
    )
    selected.to_csv(DATA / "step3_selected_sites.csv", index=False, float_format="%.4f")
    block_results.to_csv(DATA / "step3_unmet_demand_bg.csv", index=False, float_format="%.4f")

    spend = int(selected["installation_cost"].sum())
    save_map(demand, sites, selected, spend)
    new_service = block_results["new_service"].sum()
    ej_share = (
        block_results.loc[block_results["ej_income"], "new_service"].sum() / new_service
        if new_service else 0
    )
    print(f"Status: {model.Status}; MIP gap: {model.MIPGap:.4%}")
    print(f"Ports: {selected['ports_added'].sum()}; spend: ${spend:,} / ${BUDGET:,}")
    print(f"Unmet demand: {block_results['unmet_demand'].sum():.2f}")
    print(f"Share of new service in ej_income areas: {ej_share:.1%}")
    print("Map and CSV results saved in data/final/")


if __name__ == "__main__":
    main()
