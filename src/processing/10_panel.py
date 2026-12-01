"""Step 10: the final tables for modeling and optimization.

Joins every earlier step into one row per Boston block group per quarter (581 x 28 quarters, 2020-Q1 to
2026-Q4), and one row per block group with the things that do not change over time plus the map shapes.

What this step does:
1. Starts from the vehicle census panel (step 2) and adds, for the same block group:
   - things that change every quarter: chargers open at the start of the quarter (step 6) and jobs for the
     same year (step 4; 2025-26 reuse 2024, the latest year published, and are flagged);
   - things measured once: the Census survey (step 3), buildings (step 5), environmental justice (step 7),
     2020 population and land area (step 1).
   Current-day measures (today's stations and what is within a walk, steps 6 and 9) are NOT in the quarterly
   table: putting today's chargers into a 2021 row would hand the model information from the future. They are
   in the per-block-group file for the optimization.
2. Adds past EV counts (1 and 4 quarters before) as features, and future EV counts (TARGET_HORIZONS_Q quarters
   ahead) as targets, with the target quarter and whether that target can be used (block-group
   targets only through 2024-Q4).
3. Flags which block groups the block-group model should use (`model_block_group`) and why the others are left
   out, and which rows can be used (`include_in_model` = model block group and a reliable quarter).
4. Checks: one row per block group and quarter, no block group lost in any join, missing values, rows per
   validation fold, summary statistics and maps.

Inputs  (data/processed/): bg_boston.gpkg, mvc_bg_quarter.parquet, stations_bg_quarter.parquet,
        lodes_bg_year.parquet, acs_bg.parquet, buildings_bg.parquet, ej_bg.parquet, stations_bg.parquet, reach_bg.parquet
        mvc_zip_quarter.parquet, bg_to_zcta.parquet, candidates.gpkg, dist_bg_site.parquet, dist_bg_station.parquet
Outputs: data/final/ (committed to Git, so teammates need not rerun the pipeline), one set of tables per step of
         the proposal: panel_bg_quarter.csv, zip_quarter.csv, bg_to_zip.csv (forecast); block_groups.csv (unmet
         demand); candidate_sites.csv, distances_bg_site.csv, distances_bg_station.csv (optimization; pairs
         within FINAL_MAX_WALK_M); and the column table in docs/reference/columns.md (from panel_columns.py);
         data/processed/: bg_static.gpkg, qa/10_panel.md, qa/10_panel_maps.png
"""
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
import panel_columns

config.ensure_dirs()
qa = ["# Step 10 QA: final tables\n"]
P = config.PROCESSED

bos = gpd.read_file(P / "bg_boston.gpkg").sort_values("GEOID").reset_index(drop=True)
bos_ids = set(bos["GEOID"])
N = len(bos)


def check_ids(df, name, per=1):
    """Every Boston block group must be present exactly `per` times, and nothing else."""
    assert set(df["GEOID"]) == bos_ids, f"{name}: block groups differ from step 1"
    assert len(df) == N * per, f"{name}: expected {N * per} rows, found {len(df)}"
    qa.append(f"- {name}: {len(df):,} rows, all {N} block groups present")


# --- Inputs ------------------------------------------------------------------------------------------
qa.append("## Inputs")
mvc = pd.read_parquet(P / "mvc_bg_quarter.parquet")
quarters = sorted(mvc["quarter"].unique())
check_ids(mvc, "Vehicle census (step 2)", len(quarters))
stq = pd.read_parquet(P / "stations_bg_quarter.parquet")
check_ids(stq, "Chargers by quarter (step 6)", len(quarters))
lodes = pd.read_parquet(P / "lodes_bg_year.parquet")
check_ids(lodes, "Jobs by year (step 4)", lodes["year"].nunique())
acs = pd.read_parquet(P / "acs_bg.parquet")
check_ids(acs, "Census survey (step 3)")
bld = pd.read_parquet(P / "buildings_bg.parquet")
check_ids(bld, "Buildings (step 5)")
ej = pd.read_parquet(P / "ej_bg.parquet")
check_ids(ej, "Environmental justice (step 7)")
st_now = pd.read_parquet(P / "stations_bg.parquet")
check_ids(st_now, "Chargers today (step 6)")
reach = pd.read_parquet(P / "reach_bg.parquet")
check_ids(reach, "Within a walk (step 9)")

# --- Things measured once, per block group ---------------------------------------------------------------
geo = bos[["GEOID", "land_km2", "water_only", "pop2020", "homes2020"]]
acs_cols = ["population", "households", "housing_units", "pop_density_km2", "renter_share", "single_unit_share",
            "small_multiunit_share", "large_multiunit_share", "no_vehicle_share", "median_income", "income_source",
            "income_imputed", "income_topcoded", "income_cv", "zero_population", "group_quarters_only"]
bld_cols = ["n_properties", "n_residential", "n_commercial", "n_industrial", "n_public", "n_public_housing",
            "n_parking_garages", "floor_area_commercial_sqft", "floor_area_office_sqft", "floor_area_retail_food_sqft",
            "floor_area_commercial_sqft_per_km2", "n_commercial_per_km2", "owner_occupied_share"]
ej_cols = ["is_ej", "ej_criteria", "ej_minority", "ej_income", "ej_english_isolation", "ej_criteria_count",
           "ej_too_few_residents"]
jobs_avg_cols = [c for c in lodes.columns if c.endswith("_avg_2020_2024")] + ["job_density_avg_km2"]
bld = bld.copy()
# 19 block groups have no residential property in the 2020 inventory (parks, campuses, and 3 used by the model,
# about 1,400 residents, nearly all renting), so the owner-occupied share is undefined; no property there is
# owner-occupied, so use 0.
no_res = bld["owner_occupied_share"].isna() & (bld["n_residential"] == 0)
bld.loc[no_res, "owner_occupied_share"] = 0.0
static = (geo.merge(acs[["GEOID"] + acs_cols], on="GEOID", validate="1:1")
          .merge(bld[["GEOID"] + bld_cols], on="GEOID", validate="1:1")
          .merge(ej[["GEOID"] + ej_cols], on="GEOID", validate="1:1")
          .merge(lodes.drop_duplicates("GEOID")[["GEOID"] + jobs_avg_cols], on="GEOID", validate="1:1"))

# Which block groups the block-group model should use.
fleet = set(mvc.loc[mvc["fleet_flag"], "GEOID"])
reason = pd.Series("", index=static.index)
few = static["pop2020"] < config.MODEL_MIN_POPULATION
reason[few] = f"fewer than {config.MODEL_MIN_POPULATION} residents"
if config.MODEL_EXCLUDE_NO_HOUSEHOLDS:
    nohh = (static["households"] == 0) & (reason == "")
    reason[nohh] = "no households (dorms or other group housing)"
if config.MODEL_EXCLUDE_FLEET:
    fl = static["GEOID"].isin(fleet) & (reason == "")
    reason[fl] = "fleet vehicles registered here"
# Rental or business fleets with few EVs: far more vehicles than households in a reliable quarter.
vph = mvc[mvc["geocode_stable"]].merge(acs[["GEOID", "households"]], on="GEOID")
vph = (vph["total_vehicles_obs"] / vph["households"].where(vph["households"] > 0)).groupby(vph["GEOID"]).max()
static["max_vehicles_per_household"] = static["GEOID"].map(vph).round(2)
many = (static["max_vehicles_per_household"] > config.MODEL_MAX_VEHICLES_PER_HOUSEHOLD) & (reason == "")
reason[many] = f"more than {config.MODEL_MAX_VEHICLES_PER_HOUSEHOLD} vehicles per household (rental or business fleet)"
static["model_exclusion_reason"] = reason
static["model_block_group"] = reason == ""
check_ids(static, "Per-block-group features (joined)")

# --- Quarterly table -------------------------------------------------------------------------------------
mvc_cols = ["GEOID", "quarter", "date", "ev_count_adj", "ev_count_obs", "ev_count_adj_city", "total_vehicles_adj",
            "total_vehicles_obs", "ev_share_adj", "ev_share", "ev_imputed_share", "ev_daily_miles_obs",
            "geocode_stable", "fleet_flag"]
panel = mvc[mvc_cols].rename(columns={"date": "quarter_start"})
panel["year"] = panel["quarter_start"].dt.year
qidx = {q: i for i, q in enumerate(quarters)}
panel["quarter_index"] = panel["quarter"].map(qidx)

stq_cols = ["n_sites", "ports_total", "ports_open_to_all", "ports_dc_open_to_all", "power_kw_open_to_all",
            "before_main_listing_batch"]
panel = panel.merge(stq[["GEOID", "quarter"] + stq_cols].rename(
    columns={c: f"stn_{c}" for c in stq_cols if c != "before_main_listing_batch"}),
    on=["GEOID", "quarter"], how="left", validate="1:1")

latest_jobs = int(lodes["year"].max())
panel["jobs_year"] = panel["year"].clip(upper=latest_jobs)
panel["jobs_carried_forward"] = panel["year"] > latest_jobs
jobs_cols = ["jobs_total", "jobs_retail", "jobs_food_lodging", "jobs_office", "jobs_health", "jobs_education",
             "job_density_km2", "jobs_reporting_shift"]
panel = panel.merge(lodes[["GEOID", "year"] + jobs_cols].rename(columns={"year": "jobs_year"}),
                    on=["GEOID", "jobs_year"], how="left", validate="m:1")
panel = panel.merge(static, on="GEOID", how="left", validate="m:1")
panel = panel.sort_values(["GEOID", "quarter_index"]).reset_index(drop=True)
check_ids(panel, "Quarterly table (joined)", len(quarters))
assert not panel.duplicated(["GEOID", "quarter"]).any()

# Past EV counts (features) and future EV counts (targets). Shifts are within each block group.
g = panel.groupby("GEOID")
for k in (1, 4):
    panel[f"ev_count_adj_lag{k}q"] = g["ev_count_adj"].shift(k)
panel["ev_share_adj_lag4q"] = g["ev_share_adj"].shift(4)
stable_last = qidx[max(q for q in quarters if pd.Period(q).start_time <= pd.Timestamp(config.MVC_GEOCODE_STABLE_THROUGH))]
for h in config.TARGET_HORIZONS_Q:
    panel[f"target_ev_count_next{h}q"] = g["ev_count_adj"].shift(-h)
    panel[f"target_quarter_next{h}q"] = g["quarter"].shift(-h)
    panel[f"target_ev_change_next{h}q"] = panel[f"target_ev_count_next{h}q"] - panel["ev_count_adj"]
    panel[f"target_usable_next{h}q"] = (panel["quarter_index"] + h) <= stable_last
panel["include_in_model"] = panel["model_block_group"] & panel["geocode_stable"]
# The shared tables are saved as CSV in data/final/ so they can be committed and opened in Excel. CSV does not
# store column types: read the ID columns as text (pd.read_csv(..., dtype={"GEOID": str})) or leading zeros
# are lost.
TEXT_IDS = {"GEOID": str, "ZCTA5": str, "zip": str, "parcels": str}


def write_final(df, name):
    """Write a table to data/final/ and check that it reads back identical."""
    path = config.FINAL / name
    df.to_csv(path, index=False, float_format="%.10g")
    back = pd.read_csv(path, dtype={c: t for c, t in TEXT_IDS.items() if c in df.columns})
    assert back.shape == df.shape and list(back.columns) == list(df.columns), name
    for c in TEXT_IDS:
        if c in df.columns:
            a, b = back[c].fillna(""), df[c].fillna("").astype(str)
            assert a.equals(b), f"{name}: {c} changed when read back"
    num = df.select_dtypes("number").columns
    assert np.allclose(back[num].to_numpy(float), df[num].to_numpy(float), rtol=1e-9, equal_nan=True), name
    return path


csv_path = write_final(panel, "panel_bg_quarter.csv")


def write_doc_table(doc, rows):
    """Replace the generated column table between the markers in a doc, keeping the file's line endings (Git
    on Windows checks files out with Windows line endings; rewriting them would show a change after every run)."""
    raw = doc.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    start, end = "<!-- columns:start -->", "<!-- columns:end -->"
    assert start in text and end in text, f"{doc} lost its column-table markers"
    text = text[:text.index(start) + len(start)] + "\n" + "\n".join(rows) + "\n" + text[text.index(end):]
    doc.write_bytes(text.replace("\n", nl).encode("utf-8"))


# Column table in docs/reference/columns.md, written from panel_columns.py so the documentation matches the file.
defs = {c[0]: c for c in panel_columns.COLUMNS}
missing_defs = [c for c in panel.columns if c not in defs]
stale_defs = [c for c in defs if c not in panel.columns]
assert not missing_defs and not stale_defs, (
    f"update src/processing/panel_columns.py: no definition for {missing_defs}; no such column {stale_defs}")
assert len(defs) == len(panel_columns.COLUMNS), "a column is defined twice in panel_columns.py"
in_model = panel[panel["include_in_model"]]
rows = ["| column | meaning | units | from step | changes | role | blank in model rows |",
        "|---|---|---|---|---|---|---|"]
for name, meaning, units, step, changes, role in panel_columns.COLUMNS:
    col = in_model[name]
    text = not (pd.api.types.is_numeric_dtype(col) or pd.api.types.is_bool_dtype(col))
    blank = int(col.isna().sum() + (col.eq("").sum() if text else 0))  # empty text is a blank cell in the CSV
    rows.append(f"| `{name}` | {meaning} | {units} | {step} | {changes} | {role} | {blank:,} |")
write_doc_table(config.REPO_ROOT / "docs" / "reference" / "columns.md", rows)

# --- Per-block-group file for maps and the optimization ----------------------------------------------------
now_cols = ["ports_open_to_all", "ports_dc_open_to_all", "power_kw_open_to_all", "n_sites",
            "ports_open_to_all_within_1000m", "dist_nearest_open_station_m"]
last_q = quarters[-1]
ev_now = mvc[mvc["quarter"] == last_q][["GEOID", "ev_count_adj", "ev_share_adj"]].rename(
    columns={"ev_count_adj": f"ev_count_adj_{last_q}", "ev_share_adj": f"ev_share_adj_{last_q}"})
stable_q = quarters[stable_last]
ev_stable = mvc[mvc["quarter"] == stable_q][["GEOID", "ev_count_adj"]].rename(
    columns={"ev_count_adj": f"ev_count_adj_{stable_q}"})
bg_static = (bos[["GEOID", "demand_x_m", "demand_y_m", "demand_lon", "demand_lat", "demand_point_source", "geometry"]]
             .merge(static, on="GEOID", validate="1:1")
             .merge(st_now[["GEOID"] + now_cols].rename(columns={c: f"stn_now_{c}" for c in now_cols}), on="GEOID", validate="1:1")
             .merge(reach.drop(columns=["dist_nearest_open_station_m", "demand_point_source"]), on="GEOID", validate="1:1")
             .merge(ev_stable, on="GEOID", validate="1:1").merge(ev_now, on="GEOID", validate="1:1"))
check_ids(bg_static, "Per-block-group file (joined)")
bg_static = gpd.GeoDataFrame(bg_static, geometry="geometry", crs=bos.crs)
bg_static.to_file(P / "bg_static.gpkg", driver="GPKG")

# --- One shared table per step of the proposal (data/final/, committed) -----------------------------------
# Forecast (proposal steps 1-2): the quarterly table above, plus ZIP totals and the block group -> ZIP link for
# bringing the forecast up to 2026 at the ZIP level.
zipq = pd.read_parquet(P / "mvc_zip_quarter.parquet")
zipq["date"] = zipq["date"].dt.strftime("%Y-%m-%d")
write_final(zipq, "zip_quarter.csv")
write_final(pd.read_parquet(P / "bg_to_zcta.parquet"), "bg_to_zip.csv")
# Unmet demand (step 3): one row per block group, without the outline (the map version is bg_static.gpkg).
block_groups = pd.DataFrame(bg_static.drop(columns="geometry"))
write_final(block_groups, "block_groups.csv")
# Optimization (step 4): candidate sites with their location, and block group-to-site walking distances
# within FINAL_MAX_WALK_M (the complete tables stay in data/processed/).
cand = gpd.read_file(P / "candidates.gpkg", layer="sites").to_crs(config.CRS_STORAGE)
cand["lon"], cand["lat"] = cand.geometry.x.round(6), cand.geometry.y.round(6)
write_final(pd.DataFrame(cand.drop(columns="geometry")), "candidate_sites.csv")
near = {}
for src, name in [("dist_bg_site.parquet", "distances_bg_site.csv"), ("dist_bg_station.parquet", "distances_bg_station.csv")]:
    d = pd.read_parquet(P / src)
    near[name] = d[d["walk_m_est"] <= config.FINAL_MAX_WALK_M].reset_index(drop=True)
    write_final(near[name], name)

# --- QA ------------------------------------------------------------------------------------------------
qa.append(f"\n## Quarterly table (`data/final/panel_bg_quarter.csv`, {csv_path.stat().st_size / 1e6:.1f} MB; "
          f"reads back identical): {len(panel):,} rows ({N} block groups x {len(quarters)} quarters, "
          f"{quarters[0]} to {quarters[-1]}), {panel.shape[1]} columns")
qa.append("\n## Shared tables in `data/final/` (all read back identical)\n")
qa.append("| file | rows | columns | MB |\n|---|---|---|---|")
for f in sorted(config.FINAL.glob("*.csv")):
    t = pd.read_csv(f, nrows=0)
    n = sum(1 for _ in open(f, encoding="utf-8")) - 1
    qa.append(f"| {f.name} | {n:,} | {t.shape[1]} | {f.stat().st_size / 1e6:.2f} |")
qa.append(f"- Distance tables keep pairs within a {config.FINAL_MAX_WALK_M:,} m estimated walk: "
          + ", ".join(f"{k} {len(v):,} rows" for k, v in near.items()))
qa.append(f"- Owner-occupied share set to 0 for {int(no_res.sum())} block groups with no residential property in the "
          f"2020 inventory: {', '.join(bld.loc[no_res, 'GEOID'])}")
qa.append(f"- Jobs: {panel['jobs_carried_forward'].sum():,} rows in {panel.loc[panel['jobs_carried_forward'], 'year'].min()}-"
          f"{panel['year'].max()} reuse {latest_jobs} jobs (latest published)")

qa.append("\n## Block groups left out of the block-group model")
qa.append(f"- Used: {int(static['model_block_group'].sum())} of {N}, holding "
          f"{static.loc[static['model_block_group'], 'pop2020'].sum() / static['pop2020'].sum():.1%} of 2020 residents")
for k, v in static.loc[~static["model_block_group"], "model_exclusion_reason"].value_counts().items():
    ids = static.loc[static["model_exclusion_reason"] == k]
    qa.append(f"- {k}: {v} ({ids['pop2020'].sum():,} residents; EVs in {stable_q}: "
              f"{ev_stable.set_index('GEOID').loc[ids['GEOID'], f'ev_count_adj_{stable_q}'].sum():,.0f})")
qa.append(f"- Rows usable for modeling (`include_in_model`: model block group and quarter <= "
          f"{config.MVC_GEOCODE_STABLE_THROUGH[:7]}): {panel['include_in_model'].sum():,}")

qa.append("\n## Rows available for training and testing (model block groups, quarters through 2024-Q4)\n")
qa.append("| target | test year | training rows (target before the test year) | test rows (target in the test year) |"
          "\n|---|---|---|---|")
for h in config.TARGET_HORIZONS_Q:
    ok = panel["include_in_model"] & panel[f"target_usable_next{h}q"]
    ty = panel[f"target_quarter_next{h}q"].str[:4].astype(float)
    for y in config.VALIDATION_TEST_YEARS:
        qa.append(f"| {h} quarter(s) ahead | {y} | {(ok & (ty < y)).sum():,} | {(ok & (ty == y)).sum():,} |")

# Missing values in the rows the model will use, for every feature.
use = panel[panel["include_in_model"]]
skip = {"GEOID", "quarter", "quarter_start"}
miss = use.drop(columns=list(skip)).isna().sum()
miss = miss[miss > 0]
lag_like = [c for c in miss.index if c.startswith(("ev_count_adj_lag", "ev_share_adj_lag", "target_"))]
qa.append("\n## Missing values in rows used for modeling")
qa.append(f"- Expected (no earlier or later quarter in the data): {', '.join(f'{c} {miss[c]:,}' for c in lag_like)}")
other = miss.drop(lag_like)
qa.append("- Other columns with missing values: " + (", ".join(f"{c} {v:,}" for c, v in other.items()) if len(other) else "none"))

qa.append("\n## Summary of main features (rows used for modeling)\n")
qa.append("| column | median | 10th pct | 90th pct | max |\n|---|---|---|---|---|")
for c in ["ev_count_adj", "ev_share_adj", "stn_ports_open_to_all", "jobs_total", "pop_density_km2", "renter_share",
          "single_unit_share", "no_vehicle_share", "median_income", "floor_area_commercial_sqft_per_km2"]:
    v = use[c].astype(float)
    qa.append(f"| {c} | {v.median():.3g} | {v.quantile(.1):.3g} | {v.quantile(.9):.3g} | {v.max():.3g} |")

# Sanity: totals match the earlier steps.
t = panel.groupby("quarter")["ev_count_adj"].sum()
qa.append(f"\n- Boston EVs (adjusted) in the table: {t.iloc[0]:,.0f} in {quarters[0]}, {t[stable_q]:,.0f} in {stable_q}, "
          f"{t.iloc[-1]:,.0f} in {quarters[-1]} (same as step 2)")
qa.append(f"- Ports open to all at the start of {quarters[-1]}: {panel.loc[panel['quarter'] == quarters[-1], 'stn_ports_open_to_all'].sum():,} (step 6)")

# --- Maps --------------------------------------------------------------------------------------------------
m = bg_static.to_crs(config.CRS_METRIC)
m["ev_per_1000"] = m[f"ev_count_adj_{stable_q}"] / m["pop2020"].where(m["pop2020"] > 0) * 1000
first = mvc[mvc["quarter"] == quarters[0]].set_index("GEOID")["ev_count_adj"]
m["ev_growth"] = m[f"ev_count_adj_{stable_q}"] - m["GEOID"].map(first)
maps = [("ev_per_1000", f"EVs per 1,000 residents, {stable_q}", "Blues"),
        ("ev_growth", f"EVs added, {quarters[0]} to {stable_q}", "Blues"),
        ("renter_share", "Share of households renting (2020-24 survey)", "Purples"),
        (f"ports_open_to_all_walk_{config.WALK_BASE_M}m", f"Public ports within a {config.WALK_BASE_M} m walk (today)", "Greens")]
fig, axes = plt.subplots(2, 2, figsize=(12, 13))
for ax, (col, title, cmap) in zip(axes.ravel(), maps):
    out = m[~m["model_block_group"]]
    vals = m[m["model_block_group"]]
    out.plot(ax=ax, color="#d9d9d9", edgecolor="white", linewidth=0.2)
    vmax = vals[col].quantile(0.95)
    vals.plot(ax=ax, column=col, cmap=cmap, vmin=0, vmax=vmax, edgecolor="white", linewidth=0.2, legend=True,
              legend_kwds={"shrink": 0.6, "label": "values above the 95th percentile shown at the top color"})
    ax.set_title(title, fontsize=11)
    ax.set_axis_off()
xmin, ymin, xmax, ymax = m[m["model_block_group"]].total_bounds
for ax in axes.ravel():
    ax.set_xlim(xmin - 300, xmax + 300)
    ax.set_ylim(ymin - 300, ymax + 300)
fig.suptitle("Step 10 QA maps (grey = block groups left out of the block-group model)", fontsize=12)
fig.tight_layout()
fig.savefig(config.QA / "10_panel_maps.png", dpi=130, bbox_inches="tight")

(config.QA / "10_panel.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
