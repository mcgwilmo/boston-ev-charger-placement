"""Step 9: distances from each Boston block group to every candidate site and every existing charging station.

Each block group is represented by its demand point: the population-weighted center of its 2020 Census
blocks (step 1), so distances are measured from where residents live. Distances are straight lines in meters
in Massachusetts State Plane (EPSG:26986). People walk along streets, which a sample of real OpenStreetMap
walking routes shows to be about WALK_DETOUR_FACTOR (1.30) times the straight line, so every "within a walk of
W meters" count uses a straight-line cutoff of W / WALK_DETOUR_FACTOR, and the tables also carry an estimated
walking distance.

What this step does:
1. Groups existing station records into sites (the sites from step 6) with their ports and power.
2. Builds two complete distance tables: every block group to every candidate site (step 8), and every
   block group to every station site in or within STATION_BUFFER_M of Boston.
3. For each walking distance in WALK_DISTANCES_M (base case WALK_BASE_M = 400 m, Boston's 5-minute-walk goal),
   totals what is within reach of each block group: existing ports open to all, and candidate sites and their
   maximum ports.
4. Checks the detour factor against the walking-route sample (data/raw/osm_walking_route_sample.csv).

Inputs  (data/processed/): bg_boston.gpkg, candidates.gpkg (layer sites), stations_boston.gpkg, acs_bg.parquet,
        stations_bg.parquet; (data/raw/): osm_walking_route_sample.csv (QA only)
Outputs (data/processed/): dist_bg_site.parquet, dist_bg_station.parquet, reach_bg.parquet, qa/09_distances.md
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 9 QA: distances\n"]
F = config.WALK_DETOUR_FACTOR
assert config.WALK_BASE_M in config.WALK_DISTANCES_M
assert max(config.WALK_DISTANCES_M) / F <= config.STATION_BUFFER_M, \
    "step 6 must keep stations at least as far outside Boston as the longest straight-line reach"

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg").sort_values("GEOID").reset_index(drop=True)
bos_ids = bos["GEOID"].to_numpy()
bx, by = bos["demand_x_m"].to_numpy(), bos["demand_y_m"].to_numpy()

cand = gpd.read_file(config.PROCESSED / "candidates.gpkg", layer="sites").to_crs(config.CRS_METRIC)
st = gpd.read_file(config.PROCESSED / "stations_boston.gpkg").to_crs(config.CRS_METRIC)


def distances(x, y):
    """Straight-line distance (m) from every demand point (rows) to every point given (columns)."""
    return np.hypot(bx[:, None] - x[None, :], by[:, None] - y[None, :])


# --- 1. Existing station sites --------------------------------------------------------------------
st["x"], st["y"] = st.geometry.x, st.geometry.y
st["open_ports"] = st["ports_total"].where(st["open_to_all"], 0)
st["open_ports_dc"] = st["ports_dc"].where(st["open_to_all"], 0)
st["open_kw"] = st["power_kw"].where(st["open_to_all"], 0)
sites = st.groupby("site_id").agg(
    x=("x", "mean"), y=("y", "mean"), n_station_records=("id", "size"), in_boston=("in_boston", "any"),
    open_to_all=("open_to_all", "any"), ports_total=("ports_total", "sum"), ports_open_to_all=("open_ports", "sum"),
    ports_dc_open_to_all=("open_ports_dc", "sum"), power_kw_open_to_all=("open_kw", "sum")).reset_index()
sites = sites.rename(columns={"site_id": "station_site_id"})

# --- 2. Distance tables ---------------------------------------------------------------------------
d_site = distances(cand.geometry.x.to_numpy(), cand.geometry.y.to_numpy())
dist_site = pd.DataFrame({
    "GEOID": np.repeat(bos_ids, len(cand)),
    "site_id": np.tile(cand["site_id"].to_numpy(), len(bos)),
    "site_type": np.tile(cand["site_type"].to_numpy(), len(bos)),
    "tier": np.tile(cand["tier"].to_numpy(), len(bos)),
    "dist_m": d_site.ravel().round(0),
})
dist_site["walk_m_est"] = (dist_site["dist_m"] * F).round(0)
dist_site.to_parquet(config.PROCESSED / "dist_bg_site.parquet", index=False)

d_st = distances(sites["x"].to_numpy(), sites["y"].to_numpy())
site_cols = ["station_site_id", "in_boston", "open_to_all", "ports_total", "ports_open_to_all",
             "ports_dc_open_to_all", "power_kw_open_to_all"]
dist_st = pd.DataFrame({"GEOID": np.repeat(bos_ids, len(sites)), "dist_m": d_st.ravel().round(0)})
dist_st["walk_m_est"] = (dist_st["dist_m"] * F).round(0)
for c in site_cols:
    dist_st[c] = np.tile(sites[c].to_numpy(), len(bos))
dist_st = dist_st[["GEOID", "station_site_id", "dist_m", "walk_m_est"] + site_cols[1:]]
dist_st.to_parquet(config.PROCESSED / "dist_bg_station.parquet", index=False)

# --- 3. What is within a walk of each block group -------------------------------------------------
reach = pd.DataFrame({"GEOID": bos_ids})
is_lot = (cand["site_type"] == "lot").to_numpy()
cand_ports = cand["max_ports"].to_numpy()
open_site = sites["open_to_all"].to_numpy()
for w in config.WALK_DISTANCES_M:
    cut = w / F  # straight-line cutoff for a walk of w meters
    near_st = d_st <= cut
    reach[f"ports_open_to_all_walk_{w}m"] = (near_st * sites["ports_open_to_all"].to_numpy()).sum(axis=1)
    reach[f"ports_dc_open_to_all_walk_{w}m"] = (near_st * sites["ports_dc_open_to_all"].to_numpy()).sum(axis=1)
    reach[f"power_kw_open_to_all_walk_{w}m"] = (near_st * sites["power_kw_open_to_all"].to_numpy()).sum(axis=1).round(1)
    reach[f"station_sites_open_to_all_walk_{w}m"] = (near_st & open_site).sum(axis=1)
    near_c = d_site <= cut
    reach[f"candidate_lots_walk_{w}m"] = (near_c & is_lot).sum(axis=1)
    reach[f"candidate_curbs_walk_{w}m"] = (near_c & ~is_lot).sum(axis=1)
    reach[f"candidate_max_ports_walk_{w}m"] = (near_c * cand_ports).sum(axis=1)
reach["dist_nearest_open_station_m"] = np.where(open_site, d_st, np.inf).min(axis=1).round(0)
reach["dist_nearest_candidate_lot_m"] = np.where(is_lot, d_site, np.inf).min(axis=1).round(0)
reach["dist_nearest_candidate_m"] = d_site.min(axis=1).round(0)
for c in ["dist_nearest_open_station_m", "dist_nearest_candidate_lot_m", "dist_nearest_candidate_m"]:
    reach[c.replace("dist_", "walk_").replace("_m", "_m_est")] = (reach[c] * F).round(0)
reach["demand_point_source"] = bos["demand_point_source"].to_numpy()
reach.to_parquet(config.PROCESSED / "reach_bg.parquet", index=False)

# --- QA -------------------------------------------------------------------------------------------
qa.append(f"- Demand points: {len(bos)} block groups ({bos['demand_point_source'].value_counts().to_dict()})")
qa.append(f"- Candidate sites: {len(cand)} ({int(is_lot.sum())} lots, {int((~is_lot).sum())} curb block faces)")
qa.append(f"- Existing station sites: {len(sites)} ({int(sites['in_boston'].sum())} in Boston, "
          f"{int((~sites['in_boston']).sum())} up to {config.STATION_BUFFER_M:,} m outside); "
          f"{int(sites['open_to_all'].sum())} have ports open to all")
qa.append(f"- dist_bg_site: {len(dist_site):,} rows (= {len(bos)} x {len(cand)}); "
          f"dist_bg_station: {len(dist_st):,} rows (= {len(bos)} x {len(sites)})")
assert not dist_site.duplicated(["GEOID", "site_id"]).any() and not dist_st.duplicated(["GEOID", "station_site_id"]).any()
assert dist_site["dist_m"].notna().all() and dist_st["dist_m"].notna().all()
qa.append(f"- Straight-line distances: candidate sites {dist_site['dist_m'].min():,.0f}-{dist_site['dist_m'].max():,.0f} m; "
          f"station sites {dist_st['dist_m'].min():,.0f}-{dist_st['dist_m'].max():,.0f} m")

# Check: step 6's nearest-station distance uses individual station records; here sites (the average
# location of their records), so the two can differ by up to the farthest a record sits from its site's
# center. Sites are chains of records each within 25 m of the next, so a large garage can span 200 m.
s6 = pd.read_parquet(config.PROCESSED / "stations_bg.parquet").set_index("GEOID")["dist_nearest_open_station_m"]
gap = (reach.set_index("GEOID")["dist_nearest_open_station_m"] - s6.reindex(bos_ids).to_numpy()).abs()
center = st[["site_id"]].merge(sites[["station_site_id", "x", "y"]], left_on="site_id", right_on="station_site_id")
spread = np.hypot(st["x"].to_numpy() - center["x"].to_numpy(), st["y"].to_numpy() - center["y"].to_numpy())
assert gap.max() <= spread.max() + 1
qa.append(f"- Check against step 6 (nearest station open to all): largest difference {gap.max():,.0f} m; median "
          f"{gap.median():,.0f} m. Expected: sites are placed at the average location of their records, which can be "
          f"up to {spread.max():,.0f} m from a record (the largest garages)")

# Check the detour factor against real walking routes (OpenStreetMap sample; src/checks/walking_route_sample.py).
qa.append("\n## Straight line versus walking routes")
ws = pd.read_csv(config.RAW / "osm_walking_route_sample.csv", dtype={"GEOID": str, "dest": str})
ws = ws[(ws["straight_m"] >= 50) & ws["walk_m"].notna()]
land = ws[~ws["harbor_pair"]]
ratio = land["walk_m"] / land["straight_m"]
qa.append(f"- Sample: {len(ws):,} block group-to-site pairs from {ws['GEOID'].nunique()} block groups, all within 1,200 m "
          f"in a straight line (pairs under 50 m left out, since the ratio is unstable there)")
qa.append(f"- Walk / straight line: median {ratio.median():.2f}, middle half {ratio.quantile(.25):.2f}-{ratio.quantile(.75):.2f}, "
          f"90th percentile {ratio.quantile(.9):.2f}; configured WALK_DETOUR_FACTOR = {F}")
assert abs(ratio.median() - F) < 0.05, "WALK_DETOUR_FACTOR no longer matches the walking-route sample"
qa.append("\n| walk of | straight-line cutoff | pairs classified the same as by real routes | "
          "pairs that would agree with no correction |\n|---|---|---|---|")
for w in config.WALK_DISTANCES_M:
    within = land["walk_m"] <= w
    qa.append(f"| {w:,} m | {w / F:,.0f} m | {((land['straight_m'] <= w / F) == within).mean():.0%} | "
              f"{((land['straight_m'] <= w) == within).mean():.0%} |")
rank = land.groupby("GEOID").apply(lambda d: d[["straight_m", "walk_m"]].corr(method="spearman").iloc[0, 1]
                                   if len(d) > 3 else np.nan, include_groups=False).dropna()
qa.append(f"- Within a block group, sites ranked by straight line and by walking route agree closely: "
          f"median rank correlation {rank.median():.2f}")
hb = ws[ws["harbor_pair"]]
qa.append(f"- Pairs that cross the inner harbor (East Boston to elsewhere): {len(hb)}; shortest route {hb['walk_m'].min():,.0f} m "
          f"(the router uses ferries; there is no walking link). None is within {max(config.WALK_DISTANCES_M):,} m "
          f"of walking, so no harbor pair is counted as within reach")
assert (hb["straight_m"] > max(config.WALK_DISTANCES_M) / F).all()

pop = pd.read_parquet(config.PROCESSED / "acs_bg.parquet").set_index("GEOID")["population"].reindex(bos_ids).to_numpy()
qa.append(f"\n## Within walking distance of where residents live (base case: {config.WALK_BASE_M} m, Boston's 5-minute-walk goal)\n")
qa.append("| walk | block groups with an open station | residents with an open station | "
          "block groups with a candidate lot | residents with a candidate lot | block groups with any candidate | "
          "residents with any candidate |")
qa.append("|---|---|---|---|---|---|---|")
for w in config.WALK_DISTANCES_M:
    has_st = reach[f"station_sites_open_to_all_walk_{w}m"].to_numpy() > 0
    has_lot = reach[f"candidate_lots_walk_{w}m"].to_numpy() > 0
    has_c = has_lot | (reach[f"candidate_curbs_walk_{w}m"].to_numpy() > 0)
    qa.append(f"| {w:,} m | {has_st.sum()} | {pop[has_st].sum() / pop.sum():.0%} | {has_lot.sum()} | "
              f"{pop[has_lot].sum() / pop.sum():.0%} | {has_c.sum()} | {pop[has_c].sum() / pop.sum():.0%} |")
for col, label in [("walk_nearest_open_station_m_est", "nearest station open to all"),
                   ("walk_nearest_candidate_lot_m_est", "nearest candidate lot"),
                   ("walk_nearest_candidate_m_est", "nearest candidate site (lot or curb)")]:
    v = reach[col]
    qa.append(f"- Estimated walk to the {label}: median {v.median():,.0f} m, 90th percentile {v.quantile(0.9):,.0f} m")

(config.QA / "09_distances.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
