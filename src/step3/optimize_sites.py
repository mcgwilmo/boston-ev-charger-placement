"""Choose EV charger sites with a mixed-integer linear program.

Run from the repository root:
    python3 src/step3/optimize_sites.py

The model uses SciPy's MILP interface, which calls the open-source HiGHS
solver. Assumptions are set below. Outputs are written to data/final/.
"""
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

REPO = Path(__file__).resolve().parents[2]
FINAL = REPO / "data" / "final"

# First-run assumptions confirmed for the prototype.
BUDGET_DOLLARS = 150_000
COST_PER_PORT = {"surface_lot": 3_500, "garage": 3_500, "curb": 3_500}
SITE_TIERS = {1, 2, 3, 4}
WALK_LIMIT_M = 400
DEMAND_CASE = "base"
MAX_SOLVE_SECONDS = 300
MAX_MIP_REL_GAP = 0.0001

OUTPUT_SELECTED = FINAL / "step3_selected_sites.csv"
OUTPUT_BLOCK_GROUPS = FINAL / "step3_unmet_demand_bg.csv"
OUTPUT_MAP = FINAL / "step3_optimization_map.png"


def load_inputs():
    demand = pd.read_csv(FINAL / "step2_demand_bg.csv", dtype={"GEOID": str})
    demand["model_block_group"] = demand["model_block_group"].astype("boolean").fillna(False)
    demand["ej_income"] = demand["ej_income"].astype("boolean").fillna(False)
    demand = demand.loc[demand["model_block_group"]].copy()
    demand_column = {"base": "ports_needed", "low": "ports_needed_low",
                     "high": "ports_needed_high"}[DEMAND_CASE]
    demand = demand.dropna(subset=[demand_column, "demand_lon", "demand_lat"])
    demand = demand.set_index("GEOID", drop=False)
    if demand.index.has_duplicates:
        raise ValueError("step2_demand_bg.csv contains duplicate modeled GEOIDs")
    demand["demand"] = pd.to_numeric(demand[demand_column], errors="raise")
    if (demand["demand"] < 0).any():
        raise ValueError("Demand must be nonnegative")

    sites = pd.read_csv(FINAL / "candidate_sites.csv", dtype={"site_id": str})
    sites = sites.loc[sites["tier"].isin(SITE_TIERS)].copy()
    sites["max_ports"] = pd.to_numeric(sites["max_ports"], errors="raise").astype(int)
    if sites["site_id"].duplicated().any():
        raise ValueError("candidate_sites.csv contains duplicate site_id values")
    sites = sites.loc[sites["max_ports"] > 0].reset_index(drop=True)
    sites["cost_per_port"] = sites["cost_class"].map(COST_PER_PORT)
    if sites["cost_per_port"].isna().any():
        classes = sorted(sites.loc[sites["cost_per_port"].isna(), "cost_class"].unique())
        raise ValueError(f"No per-port cost configured for cost classes: {classes}")

    bg_ids = set(demand.index)
    site_ids = set(sites["site_id"])
    site_pairs = pd.read_csv(
        FINAL / "distances_bg_site.csv", dtype={"GEOID": str, "site_id": str}
    )
    site_pairs = site_pairs.loc[
        site_pairs["GEOID"].isin(bg_ids)
        & site_pairs["site_id"].isin(site_ids)
        & (site_pairs["walk_m_est"] <= WALK_LIMIT_M),
        ["GEOID", "site_id"],
    ].drop_duplicates()

    stations = pd.read_csv(FINAL / "distances_bg_station.csv", dtype={"GEOID": str})
    stations["open_to_all"] = stations["open_to_all"].astype("boolean").fillna(False)
    stations = stations.loc[
        stations["GEOID"].isin(bg_ids)
        & stations["open_to_all"]
        & (stations["walk_m_est"] <= WALK_LIMIT_M)
        & (stations["ports_open_to_all"] > 0)
    ].copy()
    stations["station_site_id"] = stations["station_site_id"].astype(str)
    cap_counts = stations.groupby("station_site_id")["ports_open_to_all"].nunique()
    if (cap_counts > 1).any():
        raise ValueError("Existing station capacity differs between distance rows")
    station_pairs = stations[["GEOID", "station_site_id"]].drop_duplicates()
    station_capacity = (
        stations[["station_site_id", "ports_open_to_all"]]
        .drop_duplicates("station_site_id")
        .set_index("station_site_id")["ports_open_to_all"]
    )

    parameters = json.loads((FINAL / "step2_parameters.json").read_text())
    credit = parameters["assumptions"]["existing_port_credit"]["base"]
    return demand, sites, site_pairs, station_pairs, station_capacity, float(credit)


def solve(demand, sites, site_pairs, station_pairs, station_capacity, existing_credit):
    bg_ids = demand.index.to_list()
    site_ids = sites["site_id"].to_list()
    station_ids = station_capacity.index.to_list()
    bg_index = {geo_id: i for i, geo_id in enumerate(bg_ids)}
    site_index = {site_id: i for i, site_id in enumerate(site_ids)}
    station_index = {station_id: i for i, station_id in enumerate(station_ids)}

    site_edges = [
        (bg_index[row.GEOID], site_index[row.site_id])
        for row in site_pairs.itertuples(index=False)
    ]
    station_edges = [
        (bg_index[row.GEOID], station_index[row.station_site_id])
        for row in station_pairs.itertuples(index=False)
    ]

    n_bg, n_sites, n_stations = len(bg_ids), len(site_ids), len(station_ids)
    site_y_start = n_sites
    station_y_start = site_y_start + len(site_edges)
    unmet_start = station_y_start + len(station_edges)
    n_vars = unmet_start + n_bg
    n_rows = n_bg + n_sites + n_stations + 1

    row_indices = []
    col_indices = []
    values = []

    def add(row, col, value):
        row_indices.append(row)
        col_indices.append(col)
        values.append(value)

    # Demand balance: new service + existing service + unmet demand = demand.
    for edge_i, (bg_i, _) in enumerate(site_edges):
        add(bg_i, site_y_start + edge_i, 1.0)
    for edge_i, (bg_i, _) in enumerate(station_edges):
        add(bg_i, station_y_start + edge_i, 1.0)
    for bg_i in range(n_bg):
        add(bg_i, unmet_start + bg_i, 1.0)

    # Site capacity: assigned service cannot exceed installed ports.
    site_capacity_row = n_bg
    for edge_i, (_, site_i) in enumerate(site_edges):
        add(site_capacity_row + site_i, site_y_start + edge_i, 1.0)
    for site_i in range(n_sites):
        add(site_capacity_row + site_i, site_i, -1.0)

    # Existing station capacity is shared across all reachable block groups.
    station_capacity_row = n_bg + n_sites
    for edge_i, (_, station_i) in enumerate(station_edges):
        add(station_capacity_row + station_i, station_y_start + edge_i, 1.0)

    # Budget row.
    budget_row = n_rows - 1
    for site_i, cost in enumerate(sites["cost_per_port"].to_numpy(dtype=float)):
        add(budget_row, site_i, cost)

    matrix = coo_matrix(
        (values, (row_indices, col_indices)), shape=(n_rows, n_vars)
    ).tocsr()

    demand_values = demand["demand"].to_numpy(dtype=float)
    lower = np.full(n_rows, -np.inf)
    upper = np.zeros(n_rows)
    lower[:n_bg] = demand_values
    upper[:n_bg] = demand_values
    upper[station_capacity_row:station_capacity_row + n_stations] = (
        station_capacity.reindex(station_ids).to_numpy(dtype=float) * existing_credit
    )
    upper[budget_row] = BUDGET_DOLLARS

    max_ports = sites["max_ports"].to_numpy(dtype=float)
    upper_bounds = np.full(n_vars, np.inf)
    upper_bounds[:n_sites] = max_ports
    upper_bounds[unmet_start:] = demand_values
    integrality = np.zeros(n_vars, dtype=np.uint8)
    integrality[:n_sites] = 1
    objective = np.zeros(n_vars, dtype=float)
    objective[unmet_start:] = 1.0

    result = milp(
        c=objective,
        integrality=integrality,
        bounds=Bounds(np.zeros(n_vars), upper_bounds),
        constraints=LinearConstraint(matrix, lower, upper),
        options={"disp": False, "time_limit": MAX_SOLVE_SECONDS,
                 "mip_rel_gap": MAX_MIP_REL_GAP},
    )
    gap = getattr(result, "mip_gap", None)
    if result.x is None or not (
        result.status == 0
        or (result.status == 1 and gap is not None and gap <= MAX_MIP_REL_GAP)
    ):
        raise RuntimeError(
            "Optimization did not reach optimality or the configured relative gap "
            f"({MAX_MIP_REL_GAP:.1%}). Solver status={result.status}; "
            f"message={result.message}; gap={gap}."
        )

    ports = np.rint(result.x[:n_sites]).astype(int)
    site_service = np.zeros(n_sites, dtype=float)
    for edge_i, (_, site_i) in enumerate(site_edges):
        site_service[site_i] += result.x[site_y_start + edge_i]
    existing_service = np.zeros(n_bg, dtype=float)
    new_service = np.zeros(n_bg, dtype=float)
    station_service = np.zeros(n_stations, dtype=float)
    for edge_i, (bg_i, _) in enumerate(site_edges):
        new_service[bg_i] += result.x[site_y_start + edge_i]
    for edge_i, (bg_i, station_i) in enumerate(station_edges):
        assigned = result.x[station_y_start + edge_i]
        existing_service[bg_i] += assigned
        station_service[station_i] += assigned

    spent = float(np.dot(ports, sites["cost_per_port"].to_numpy(dtype=float)))
    station_limits = (
        station_capacity.reindex(station_ids).to_numpy(dtype=float) * existing_credit
    )
    if spent > BUDGET_DOLLARS + 1e-6:
        raise RuntimeError("The solution exceeds the installation budget")
    if (ports > sites["max_ports"].to_numpy(dtype=int)).any():
        raise RuntimeError("The solution exceeds a candidate site's port limit")
    if (site_service > ports + 1e-6).any():
        raise RuntimeError("Assigned service exceeds a candidate site's capacity")
    if (station_service > station_limits + 1e-6).any():
        raise RuntimeError("Assigned service exceeds an existing station's capacity")

    bg_results = demand[[
        "GEOID", "demand_lon", "demand_lat", "demand", "ej_income"
    ]].copy()
    bg_results["existing_service"] = existing_service
    bg_results["new_service"] = new_service
    bg_results["unmet_demand"] = np.maximum(
        bg_results["demand"].to_numpy() - existing_service - new_service, 0
    )
    if not np.allclose(
        bg_results["existing_service"] + bg_results["new_service"]
        + bg_results["unmet_demand"],
        bg_results["demand"],
        atol=1e-6,
    ):
        raise RuntimeError("The solution does not balance block-group demand")

    selected = sites.loc[ports > 0].copy()
    selected["ports_added"] = ports[ports > 0]
    selected["site_service_assigned"] = site_service[ports > 0]
    selected["installation_cost"] = (
        selected["ports_added"] * selected["cost_per_port"]
    )
    summary = {
        "solver_status": result.message,
        "relative_gap": gap,
        "budget_dollars": BUDGET_DOLLARS,
        "spend_dollars": int(spent),
        "ports_added": int(selected["ports_added"].sum()),
        "demand_total": float(bg_results["demand"].sum()),
        "demand_met": float(
            bg_results["existing_service"].sum() + bg_results["new_service"].sum()
        ),
        "unmet_demand": float(bg_results["unmet_demand"].sum()),
        "ej_income_share_of_new_service": (
            float(bg_results.loc[bg_results["ej_income"], "new_service"].sum()
                  / bg_results["new_service"].sum())
            if bg_results["new_service"].sum() > 0 else 0.0
        ),
    }
    return selected, bg_results, summary


def save_map(demand, sites, selected, summary):
    fig, ax = plt.subplots(figsize=(10, 9), constrained_layout=True)
    demand_scatter = ax.scatter(
        demand["demand_lon"], demand["demand_lat"],
        c=demand["demand"], s=14, cmap="YlOrRd", alpha=0.65,
        edgecolors="none", label="Modeled block-group demand", zorder=1,
    )
    ax.scatter(
        sites["lon"], sites["lat"], s=10, marker=".", color="#526575",
        alpha=0.35, label="Candidate site", zorder=2,
    )
    if not selected.empty:
        ax.scatter(
            selected["lon"], selected["lat"],
            s=90 + 14 * selected["ports_added"], marker="*",
            color="#176b55", edgecolors="white", linewidths=0.7,
            label="Selected site (marker scales with ports)", zorder=4,
        )
    colorbar = fig.colorbar(demand_scatter, ax=ax, shrink=0.75)
    colorbar.set_label("Base demand (port-equivalents)")
    ax.set_title(
        f"Boston EV charger placement — {summary['ports_added']} new ports "
        f"(${summary['spend_dollars']:,} / ${BUDGET_DOLLARS:,} budget)"
    )
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(color="#b9c9c6", linewidth=0.5, alpha=0.45)
    ax.legend(loc="best", frameon=True)
    fig.savefig(OUTPUT_MAP, dpi=200)
    plt.close(fig)


def main():
    demand, sites, site_pairs, station_pairs, station_capacity, existing_credit = load_inputs()
    selected, bg_results, summary = solve(
        demand, sites, site_pairs, station_pairs, station_capacity, existing_credit
    )
    selected.to_csv(OUTPUT_SELECTED, index=False, float_format="%.4f")
    bg_results.to_csv(OUTPUT_BLOCK_GROUPS, index=False, float_format="%.4f")
    save_map(demand, sites, selected, summary)

    total = summary["demand_total"]
    covered_percent = 100 * summary["demand_met"] / total if total else 0
    print(f"Solver: {summary['solver_status']}")
    print(f"Relative MIP gap: {summary['relative_gap']}")
    print(f"Ports added: {summary['ports_added']}")
    print(f"Budget spent: ${summary['spend_dollars']:,} / ${BUDGET_DOLLARS:,}")
    print(f"Demand met (including existing stations): {covered_percent:.1f}%")
    print(f"Unmet demand: {summary['unmet_demand']:.2f} port-equivalents")
    print(
        "Share of new service allocated to ej_income block groups: "
        f"{summary['ej_income_share_of_new_service']:.1%}"
    )
    print(f"Selected sites: {OUTPUT_SELECTED.relative_to(REPO)}")
    print(f"Block-group results: {OUTPUT_BLOCK_GROUPS.relative_to(REPO)}")
    print(f"Map: {OUTPUT_MAP.relative_to(REPO)}")


if __name__ == "__main__":
    main()
