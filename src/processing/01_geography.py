"""Step 1: geography backbone.

Builds the set of 2020 Census block groups within Boston city limits, each with a demand point
(the population-weighted center of its 2020 Census blocks), the 2010 -> 2020 block-group crosswalk used to
convert 2010-vintage sources, and the block group -> ZIP code (ZCTA) crosswalk used with the Vehicle Census
ZIP snapshot.

Inputs  (data/raw/): tiger_2024_ma_block_groups.zip, tiger_2024_ma_places.zip,
                     census_bg2020_bg2010_relationship_ma.txt, census_2020_zcta_boston_area.geojson,
                     census_2020_blocks_suffolk.geojson
Outputs (data/processed/): bg_boston.gpkg, bg2010_to_bg2020.parquet, bg_to_zcta.parquet,
                           qa/01_geography.md, qa/01_geography_map.png
"""
import json

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 1 QA: geography\n"]

# --- Suffolk County block groups ----------------------------------------------
bg = gpd.read_file(config.RAW / "tiger_2024_ma_block_groups.zip")
bg = bg[bg["COUNTYFP"] == config.SUFFOLK_COUNTY_FIPS].to_crs(config.CRS_METRIC)
bg = bg[["GEOID", "TRACTCE", "BLKGRPCE", "ALAND", "AWATER", "geometry"]].copy()
qa.append(f"- Suffolk County block groups (TIGER 2024): {len(bg)}")

# --- Boston boundary --------------------------------------------------------------
places = gpd.read_file(config.RAW / "tiger_2024_ma_places.zip")
boston = places[places["GEOID"] == config.BOSTON_PLACE_GEOID].to_crs(config.CRS_METRIC)
assert len(boston) == 1, "Boston place polygon not found"
boston_geom = boston.geometry.iloc[0]

# Share of each block group's polygon area inside Boston. TIGER polygons include
# inland/coastal water, so this is a total-area share, a close proxy for land share.
bg["boston_overlap_share"] = bg.geometry.intersection(boston_geom).area / bg.geometry.area
bg["in_boston"] = bg["boston_overlap_share"] >= config.BOSTON_OVERLAP_MIN

partial = bg[(bg["boston_overlap_share"] > 0.01) & (bg["boston_overlap_share"] < 0.99)]
qa.append(f"- Boston rule: overlap share >= {config.BOSTON_OVERLAP_MIN}")
qa.append(f"- Block groups in Boston: {int(bg['in_boston'].sum())}")
qa.append(f"- Partially overlapping block groups (1-99%): {len(partial)}")
if len(partial):
    qa.append("\n| GEOID | overlap share | included |\n|---|---|---|")
    for _, r in partial.sort_values("boston_overlap_share").iterrows():
        qa.append(f"| {r.GEOID} | {r.boston_overlap_share:.3f} | {r.in_boston} |")
    qa.append("")

boston_bg = bg[bg["in_boston"]].copy()

# --- Attributes ---------------------------------------------------------------------
boston_bg["land_km2"] = boston_bg["ALAND"] / 1e6
boston_bg["water_only"] = boston_bg["ALAND"] == 0
rep = boston_bg.geometry.representative_point()  # guaranteed inside the polygon
boston_bg["rep_x_m"] = rep.x  # EPSG:26986 meters, for distance work
boston_bg["rep_y_m"] = rep.y
rep_ll = gpd.GeoSeries(rep, crs=config.CRS_METRIC).to_crs(config.CRS_STORAGE)
boston_bg["rep_lon"] = rep_ll.x
boston_bg["rep_lat"] = rep_ll.y

# Demand point: where the block group's residents live, used for all distance work (steps 6 and 9). It is
# the average location of the block group's 2020 Census blocks, each weighted by its 2020 population. A
# block group is often mostly park, rail yard or water, so its geometric center can be far from any home.
blocks = gpd.read_file(config.RAW / "census_2020_blocks_suffolk.geojson")
blocks = pd.DataFrame(blocks.drop(columns="geometry"))
n_blocks_suffolk = len(blocks)
assert blocks["GEOID"].str.len().eq(15).all() and blocks["GEOID"].is_unique
blocks["bg"] = blocks["GEOID"].str[:12]
pts = gpd.GeoSeries(gpd.points_from_xy(blocks["INTPTLON"].astype(float), blocks["INTPTLAT"].astype(float)),
                    crs=config.CRS_STORAGE).to_crs(config.CRS_METRIC)
blocks["x"], blocks["y"] = pts.x.to_numpy(), pts.y.to_numpy()
blocks = blocks[blocks["bg"].isin(boston_bg["GEOID"])].copy()
blocks["wx"], blocks["wy"] = blocks["POP100"] * blocks["x"], blocks["POP100"] * blocks["y"]
bg_pop = blocks.groupby("bg")[["POP100", "HU100", "wx", "wy"]].sum().rename(
    columns={"POP100": "pop2020", "HU100": "homes2020"})
boston_bg = boston_bg.merge(bg_pop, left_on="GEOID", right_index=True, how="left")
boston_bg[["pop2020", "homes2020"]] = boston_bg[["pop2020", "homes2020"]].fillna(0).astype(int)
has_pop = boston_bg["pop2020"] > 0
boston_bg["demand_x_m"] = np.where(has_pop, boston_bg["wx"] / boston_bg["pop2020"].where(has_pop), boston_bg["rep_x_m"])
boston_bg["demand_y_m"] = np.where(has_pop, boston_bg["wy"] / boston_bg["pop2020"].where(has_pop), boston_bg["rep_y_m"])
boston_bg["demand_point_source"] = np.where(has_pop, "population-weighted center",
                                            "representative point (no residents in 2020)")
# A weighted center can land outside an oddly shaped block group (around a park or a bay). Then use the
# center of the populated block nearest to it, so the point always sits where people live.
center = gpd.GeoSeries(gpd.points_from_xy(boston_bg["demand_x_m"], boston_bg["demand_y_m"]),
                       index=boston_bg.index, crs=config.CRS_METRIC)
outside = has_pop & ~center.within(boston_bg.geometry)
for i in boston_bg.index[outside]:
    b = blocks[(blocks["bg"] == boston_bg.at[i, "GEOID"]) & (blocks["POP100"] > 0)]
    j = ((b["x"] - boston_bg.at[i, "demand_x_m"]) ** 2 + (b["y"] - boston_bg.at[i, "demand_y_m"]) ** 2).idxmin()
    boston_bg.loc[i, ["demand_x_m", "demand_y_m"]] = b.loc[j, ["x", "y"]].to_numpy()
    boston_bg.at[i, "demand_point_source"] = "populated block nearest the weighted center"
demand_ll = gpd.GeoSeries(gpd.points_from_xy(boston_bg["demand_x_m"], boston_bg["demand_y_m"]),
                          crs=config.CRS_METRIC).to_crs(config.CRS_STORAGE)
boston_bg["demand_lon"] = demand_ll.x.to_numpy()
boston_bg["demand_lat"] = demand_ll.y.to_numpy()
shift = pd.Series(np.hypot(boston_bg["demand_x_m"] - boston_bg["rep_x_m"],
                           boston_bg["demand_y_m"] - boston_bg["rep_y_m"]).to_numpy(), index=boston_bg["GEOID"].to_numpy())

qa.append("\n## Demand points (where residents live)")
qa.append(f"- 2020 Census blocks in Suffolk County: {n_blocks_suffolk:,}; in Boston block groups: {len(blocks):,}")
qa.append(f"- 2020 Census population of the Boston block groups: {boston_bg['pop2020'].sum():,} "
          f"(official City of Boston 2020 count: 675,647; block groups follow the 50% rule, not the exact city line)")
for k, v in boston_bg["demand_point_source"].value_counts().items():
    qa.append(f"- {k}: {v}")
qa.append(f"- Distance from the representative point to the demand point: median {shift.median():,.0f} m, "
          f"90th percentile {shift.quantile(0.9):,.0f} m, largest {shift.max():,.0f} m ({shift.idxmax()})")

qa.append(f"\n- Water-only block groups (ALAND = 0): {int(boston_bg['water_only'].sum())} "
          f"{sorted(boston_bg.loc[boston_bg['water_only'], 'GEOID'])}")
qa.append(f"- Boston land area: {boston_bg['land_km2'].sum():.1f} km2")
smallest = boston_bg.nsmallest(5, "land_km2")[["GEOID", "land_km2"]]
qa.append("- Smallest land areas (km2): " + ", ".join(f"{g} {a:.4f}" for g, a in smallest.values))

out_cols = ["GEOID", "TRACTCE", "BLKGRPCE", "ALAND", "AWATER", "land_km2", "water_only",
            "boston_overlap_share", "rep_x_m", "rep_y_m", "rep_lon", "rep_lat", "pop2020", "homes2020",
            "demand_x_m", "demand_y_m", "demand_lon", "demand_lat", "demand_point_source", "geometry"]
boston_bg[out_cols].sort_values("GEOID").to_crs(config.CRS_STORAGE).to_file(
    config.PROCESSED / "bg_boston.gpkg", driver="GPKG")

# --- ID checks against other sources -----------------------------------------------------
ids = set(boston_bg["GEOID"])
mvc_ids = set(pd.read_csv(config.RAW / "massdot_mvc_snapshot_block_group.csv",
                          usecols=["BLOCKGROUP"], dtype=str)["BLOCKGROUP"].dropna())
mvc_suffolk = {g for g in mvc_ids if g.startswith(config.STATE_FIPS + config.SUFFOLK_COUNTY_FIPS)}
acs_rows = json.loads((config.RAW / "acs_2024_suffolk_block_groups.json").read_text(encoding="utf-8-sig"))
acs_ids = {"".join(r[-4:]) for r in acs_rows[1:]}  # state + county + tract + block group
suffolk_ids = set(bg["GEOID"])
qa.append("\n## ID checks")
qa.append(f"- MVC Suffolk IDs not in TIGER 2024 Suffolk: {len(mvc_suffolk - suffolk_ids)}")
qa.append(f"- Boston block groups with no MVC rows at all: {len(ids - mvc_suffolk)} {sorted(ids - mvc_suffolk)}")
qa.append(f"- ACS IDs not in TIGER 2024 Suffolk: {len(acs_ids - suffolk_ids)}")
qa.append(f"- Boston block groups missing from ACS: {len(ids - acs_ids)}")

# --- 2010 -> 2020 crosswalk ---------------------------------------------------------------
rel = pd.read_csv(config.RAW / "census_bg2020_bg2010_relationship_ma.txt", sep="|", dtype=str)
num = ["AREALAND_BLKGRP_20", "AREALAND_BLKGRP_10", "AREALAND_PART", "AREAWATER_PART",
       "AREAWATER_BLKGRP_20", "AREAWATER_BLKGRP_10"]
rel[num] = rel[num].astype(float)
xw = rel.rename(columns={"GEOID_BLKGRP_10": "GEOID10", "GEOID_BLKGRP_20": "GEOID20"})[
    ["GEOID10", "GEOID20", "AREALAND_PART", "AREAWATER_PART", "AREALAND_BLKGRP_10", "AREALAND_BLKGRP_20"]]
# Share of the 2010 block group's land that falls in the 2020 block group (allocates 2010 counts).
xw["w_10_to_20"] = xw["AREALAND_PART"] / xw["AREALAND_BLKGRP_10"]
# Share of the 2020 block group's land that came from the 2010 block group (area-weights 2010 attributes).
xw["w_20_from_10"] = xw["AREALAND_PART"] / xw["AREALAND_BLKGRP_20"]
xw = xw[xw["AREALAND_PART"] > 0]  # drop water-only slivers
xw.to_parquet(config.PROCESSED / "bg2010_to_bg2020.parquet", index=False)

s10 = xw.groupby("GEOID10")["w_10_to_20"].sum()
s20 = xw.groupby("GEOID20")["w_20_from_10"].sum()
qa.append("\n## Crosswalk")
qa.append(f"- Pairs with land overlap: {len(xw)}; 2010 BGs: {xw.GEOID10.nunique()}; 2020 BGs: {xw.GEOID20.nunique()}")
qa.append(f"- 2010 BGs whose weights don't sum to 1 (+/-0.001): {int(((s10 - 1).abs() > 1e-3).sum())}")
qa.append(f"- 2020 BGs whose weights don't sum to 1 (+/-0.001): {int(((s20 - 1).abs() > 1e-3).sum())}")
unchanged = xw[(xw["w_10_to_20"] > 0.999) & (xw["w_20_from_10"] > 0.999)]
qa.append(f"- Boston 2020 BGs identical to a single 2010 BG: "
          f"{unchanged['GEOID20'].isin(ids).sum()} of {len(ids)}")

# --- Block group -> ZIP code (ZCTA) crosswalk -------------------------------------------------
# Links block groups to the ZIP codes in the Vehicle Census ZIP snapshot. Weight = share of the
# block group's polygon area in each ZCTA, renormalized to sum to 1 (ZCTAs omit some water).
zcta = gpd.read_file(config.RAW / "census_2020_zcta_boston_area.geojson").to_crs(config.CRS_METRIC)
ov = gpd.overlay(boston_bg[["GEOID", "geometry"]], zcta[["ZCTA5", "geometry"]],
                 how="intersection", keep_geom_type=True)
ov["area"] = ov.geometry.area
ov = ov[ov["area"] > 1.0]  # drop sub-square-meter slivers from boundary noise
ov["w_bg_in_zip"] = ov["area"] / ov.groupby("GEOID")["area"].transform("sum")
bz = ov[["GEOID", "ZCTA5", "w_bg_in_zip"]].sort_values(["GEOID", "ZCTA5"])
bz.to_parquet(config.PROCESSED / "bg_to_zcta.parquet", index=False)
top = bz.groupby("GEOID")["w_bg_in_zip"].max()
qa.append("\n## Block group -> ZIP (ZCTA) crosswalk")
qa.append(f"- Boston block groups matched to a ZCTA: {bz.GEOID.nunique()} of {len(ids)} "
          f"(unmatched: {sorted(ids - set(bz.GEOID))})")
qa.append(f"- ZCTAs touched: {bz.ZCTA5.nunique()}; block groups with >= 95% of area in one ZCTA: "
          f"{int((top >= 0.95).sum())}; split across ZCTAs (largest share < 95%): {int((top < 0.95).sum())}")

# --- Map ------------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(8, 9))
bg.plot(ax=ax, color="#e5e5e5", edgecolor="white", linewidth=0.3)
boston_bg.plot(ax=ax, color="#4c78a8", edgecolor="white", linewidth=0.3)
if len(partial):
    partial.boundary.plot(ax=ax, color="#e45756", linewidth=0.8)
boston.boundary.plot(ax=ax, color="black", linewidth=1)
ax.set_title(f"Boston block groups (blue, n={len(boston_bg)}); grey = rest of Suffolk;\n"
             "black = city boundary; red outline = partial overlap")
ax.set_axis_off()
fig.savefig(config.QA / "01_geography_map.png", dpi=150, bbox_inches="tight")

(config.QA / "01_geography.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
