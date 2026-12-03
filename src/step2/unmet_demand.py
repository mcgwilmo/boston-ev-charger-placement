"""Step 2: public charging ports needed per block group, and the gap after existing ports.

    python src/step2/unmet_demand.py        (run from the repo root; about a second)

Chain for each block group (all values per week):
    EVs (step 1 forecast)
    -> battery-EV equivalents      EVs x (share BEV + share PHEV x PHEV relative need)
    -> public charging energy      x public share (by housing type) x miles/day x kWh/mile x 7
    -> public sessions             / kWh per session
    -> ports needed                / sessions one port handles per week
    -> gap                         ports needed - existing ports within a walk x resident credit (>= 0)

Outputs in data/final/:
    step2_demand_bg.csv           one row per block group (581): base case, low/high bounds, 2025 check
    step2_scenario_summary.csv    citywide totals for every scenario and one-at-a-time sensitivity
    step2_parameters.json         the exact values used

For step 3, use `ports_needed` (total demand) and give existing stations
`ports_open_to_all x existing_port_credit` capacity. The `gap_*` columns double count
stations shared by neighbours: use them for maps and ranking only.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assumptions as A  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FINAL = REPO / "data" / "final"
TOP_N = 50  # size of the "worst gaps" list compared across scenarios


def load_inputs():
    bg = pd.read_csv(FINAL / "block_groups.csv", dtype={"GEOID": str})
    panel = pd.read_csv(FINAL / "panel_bg_quarter.csv", dtype={"GEOID": str},
                        usecols=["GEOID", "year", "ev_daily_miles_obs", "ev_count_obs",
                                 "geocode_stable", "model_block_group"])
    forecasts = {}
    for horizon, fn in A.FORECAST_FILES.items():
        f = pd.read_csv(FINAL / fn, dtype={"GEOID": str})
        forecasts[horizon] = f.set_index("GEOID")[A.FORECAST_COLUMN]
    return bg, panel, forecasts


def miles_per_ev_day(panel):
    """Citywide miles per EV per day, from the state's per-vehicle mileage estimates."""
    p = panel[(panel["year"] == A.MILES_YEAR) & panel["geocode_stable"].astype(bool)
              & panel["model_block_group"].astype(bool)]
    return float(p["ev_daily_miles_obs"].sum() / p["ev_count_obs"].sum())


def public_share(bg, v):
    """Share of charging energy from public chargers, weighted by the housing mix."""
    shares = bg[["single_unit_share", "small_multiunit_share", "large_multiunit_share"]]
    total = shares.sum(axis=1)
    w = shares.div(total.where(total > 0), axis=0)  # renormalize (drops mobile homes etc.)
    s = (w["single_unit_share"] * v["public_share_single_unit"]
         + w["small_multiunit_share"] * v["public_share_small_multi"]
         + w["large_multiunit_share"] * v["public_share_large_multi"])
    # Block groups with no homes on record: use the median of the others.
    return s.fillna(s.median())


def ports_needed(bg, ev, miles, v):
    """Returns a DataFrame of the intermediate quantities and ports needed."""
    bev_equiv = ev * ((1 - A.PHEV_SHARE) + A.PHEV_SHARE * v["phev_relative_need"])
    share = public_share(bg, v)
    kwh_week = bev_equiv * share * miles * v["kwh_per_mile"] * 7
    sessions_week = kwh_week / A.KWH_PER_SESSION
    return pd.DataFrame({
        "public_share": share,
        "bev_equivalents": bev_equiv,
        "public_kwh_week": kwh_week,
        "public_sessions_week": sessions_week,
        "ports_needed": sessions_week / v["sessions_per_port_week"],
    })


def gap(bg, needed, credit, walk):
    credited = bg[f"ports_open_to_all_walk_{walk}m"] * credit
    return (needed - credited).clip(lower=0)


def values(case="base", override=None):
    v = {k: d[case] for k, d in A.ASSUMPTIONS.items()}
    if override:
        v.update(override)
    return v


def main():
    bg, panel, forecasts = load_inputs()
    bg = bg.set_index("GEOID")
    modeled = bg["model_block_group"].astype(bool)
    miles = miles_per_ev_day(panel)

    def run(horizon, v):
        ev = forecasts[horizon].reindex(bg.index).where(modeled)
        out = ports_needed(bg, ev, miles, v)
        out["gap"] = gap(bg, out["ports_needed"], v["existing_port_credit"], A.BASE_WALK)
        return ev, out

    base_v = values("base")
    ev, base = run(A.BASE_HORIZON, base_v)
    _, low = run(A.BASE_HORIZON, values("low"))
    _, high = run(A.BASE_HORIZON, values("high"))
    check_h = next(h for h in A.FORECAST_FILES if h != A.BASE_HORIZON)
    ev_check, check = run(check_h, base_v)

    # --- One row per block group --------------------------------------------------
    tag = A.BASE_HORIZON.lower()
    df = pd.DataFrame(index=bg.index)
    for c in ["model_block_group", "model_exclusion_reason", "demand_lon", "demand_lat",
              "population", "single_unit_share", "small_multiunit_share", "large_multiunit_share",
              "is_ej", "ej_income", "ej_minority", "ej_english_isolation", "ej_criteria_count"]:
        df[c] = bg[c]
    df[f"ev_forecast_{tag}"] = ev
    df[f"ev_forecast_{check_h.lower()}"] = ev_check
    for c in ["public_share", "bev_equivalents", "public_kwh_week", "public_sessions_week",
              "ports_needed"]:
        df[c] = base[c]
    df["ports_needed_low"] = low["ports_needed"]
    df["ports_needed_high"] = high["ports_needed"]
    df[f"ports_needed_{check_h.lower()}"] = check["ports_needed"]
    for w in A.WALK_LIMITS:
        df[f"existing_ports_walk_{w}m"] = bg[f"ports_open_to_all_walk_{w}m"]
    df["existing_port_credit"] = base_v["existing_port_credit"]
    for w in A.WALK_LIMITS:
        df[f"gap_walk_{w}m"] = gap(bg, base["ports_needed"], base_v["existing_port_credit"], w)
    df["gap_walk_400m_low"] = low["gap"]
    df["gap_walk_400m_high"] = high["gap"]
    df["gap_rank"] = df["gap_walk_400m"].rank(ascending=False, method="min")
    df["candidate_sites_walk_400m"] = (bg["candidate_lots_walk_400m"]
                                       + bg["candidate_curbs_walk_400m"])
    df["candidate_max_ports_walk_400m"] = bg["candidate_max_ports_walk_400m"]
    # Unscored rows: blank every computed column.
    computed = [c for c in df.columns if c.startswith(("ev_forecast", "public_", "bev_", "ports_needed",
                                                       "gap_"))]
    df.loc[~modeled, computed] = np.nan
    df = df.reset_index()
    df.to_csv(FINAL / "step2_demand_bg.csv", index=False, float_format="%.4f")

    # --- Scenario summary --------------------------------------------------------
    top_base = set(base["gap"].nlargest(TOP_N).index)

    def summarize(name, horizon, v, note):
        e, o = run(horizon, v)
        return {
            "scenario": name, "horizon": horizon, "note": note,
            "evs": e.sum(), "public_sessions_week": o["public_sessions_week"].sum(),
            "ports_needed": o["ports_needed"].sum(),
            "existing_ports_credited_in_boston": None,
            "bg_with_gap": int((o["gap"] > 0.5).sum()),
            "sum_of_gaps_400m": o["gap"].sum(),
            f"top{TOP_N}_overlap_with_base": len(top_base & set(o["gap"].nlargest(TOP_N).index)),
            "rank_corr_with_base": o["gap"].rank().corr(base["gap"].rank()),
            **{f"param_{k}": val for k, val in v.items()},
        }

    rows = [
        summarize("base", A.BASE_HORIZON, base_v, "all base values"),
        summarize("low_bound", A.BASE_HORIZON, values("low"), "every value at the low-demand end"),
        summarize("high_bound", A.BASE_HORIZON, values("high"), "every value at the high-demand end"),
        summarize(f"base_{check_h}", check_h, base_v, "base values, earlier horizon"),
    ]
    for k in A.ASSUMPTIONS:
        for case in ("low", "high"):
            rows.append(summarize(f"{k}={A.ASSUMPTIONS[k][case]}", A.BASE_HORIZON,
                                  values("base", {k: A.ASSUMPTIONS[k][case]}),
                                  f"one at a time: {case}-demand end"))
    summary = pd.DataFrame(rows)
    # Citywide existing supply (stations in Boston, counted once), for the totals comparison.
    st = pd.read_csv(FINAL / "distances_bg_station.csv", dtype={"GEOID": str})
    st = st[st["open_to_all"] & st["in_boston"]].drop_duplicates("station_site_id")
    existing = st["ports_open_to_all"].sum()
    summary["existing_ports_credited_in_boston"] = existing * summary["param_existing_port_credit"]
    summary.to_csv(FINAL / "step2_scenario_summary.csv", index=False, float_format="%.3f")

    params = {"assumptions": A.ASSUMPTIONS, "kwh_per_session": A.KWH_PER_SESSION,
              "phev_share": A.PHEV_SHARE, "miles_per_ev_day": round(miles, 2),
              "miles_year": A.MILES_YEAR, "forecast_column": A.FORECAST_COLUMN,
              "base_horizon": A.BASE_HORIZON, "base_walk_m": A.BASE_WALK,
              "existing_open_to_all_ports_in_boston": int(existing)}
    (FINAL / "step2_parameters.json").write_text(json.dumps(params, indent=2) + "\n")

    # --- Console report -------------------------------------------------------------
    print(f"miles per EV per day ({A.MILES_YEAR}): {miles:.1f}")
    print(summary[["scenario", "evs", "ports_needed", "existing_ports_credited_in_boston",
                   "bg_with_gap", f"top{TOP_N}_overlap_with_base", "rank_corr_with_base"]]
          .round(2).to_string(index=False))


if __name__ == "__main__":
    main()
