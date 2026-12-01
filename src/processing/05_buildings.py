"""Step 5: buildings in each Boston block group (Boston Buildings Inventory, February 2020).

The inventory has one row per property (a parcel; a condo building is one row), with its use, building
type, number of homes ("residential units"), floor area and whether the owner lives there. It has no
coordinates, so each row is placed through the parcel map.

Problems found and how they are handled:
1. Parcel IDs lost their leading zero. Boston parcel IDs are 10 digits and start with the 2-digit ward
   (01-22). The inventory stored them as numbers, so wards 01-09 became 9 digits and did not match the
   parcel map. Adding the zero back raises the match rate from 70% to 99.1%.
2. The rest are placed by (a) the "base" parcel (the first 7 digits plus 000), for parcels split or
   renumbered since 2020, then (b) the 2010 census tract listed in the inventory, spread over the 2020
   block groups in that tract in proportion to land area. Rows with neither are dropped and counted.
3. Some residential buildings have no unit count, mostly large and subsidized apartment buildings and
   mixed-use buildings. Their units are estimated from living area divided by the typical living area
   per unit for the same land-use code, capped by the maximum their building type implies. The type
   is not used as a minimum, because in large complexes every small building carries the whole
   complex's size ("100+ units"). `res_units_estimated` counts how many homes came from this rule.
4. Boston Housing Authority (public housing) properties are tax-exempt, so most are filed as public
   property with no unit count. They are treated as homes and estimated the same way.
5. Sheds and detached garages on house lots ("Add'l Res Improvement") and group quarters (dorms,
   nursing homes) are residential rows that contain no homes; they get 0 units.

Even after these fixes the inventory's home counts match the Census survey only roughly (correlation
0.77 across block groups), so the survey (step 3) is the preferred source for home counts and housing
type. This file's main value is what the survey lacks: commercial, office and retail floor area,
property counts by use, and parking garages.

Inputs  (data/raw/): boston_buildings_inventory_2020.csv, boston_parcels_2025.geojson;
        (data/processed/): bg_boston.gpkg, bg2010_to_bg2020.parquet, acs_bg.parquet
Outputs (data/processed/): buildings_bg.parquet, qa/05_buildings.md
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 5 QA: buildings by block group (Buildings Inventory, Feb 2020)\n"]

num_cols = ["units_res", "units_com", "units_mixed", "gross_area", "living_area"]
b = pd.read_csv(config.RAW / "boston_buildings_inventory_2020.csv", dtype=str,
                usecols=["id", "pid_long", "use_class", "building_typology", "lu", "assessor_description",
                         "own_occ", "census_tract_number", *num_cols])
assert b["id"].is_unique
for c in num_cols:
    b[c] = pd.to_numeric(b[c], errors="coerce")
qa.append(f"- Inventory rows: {len(b):,}")

# --- 1. Locate each row ---------------------------------------------------------------------
parcels = gpd.read_file(config.RAW / "boston_parcels_2025.geojson").to_crs(config.CRS_METRIC)
parcels["geometry"] = parcels.representative_point()  # a point guaranteed to be inside each parcel
bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg").to_crs(config.CRS_METRIC)
pj = gpd.sjoin(parcels, bos[["GEOID", "geometry"]], how="left", predicate="within")
parcel_bg = pj.set_index("map_par_id")["GEOID"]  # NaN when the parcel is outside the Boston block groups

is_digits = b["pid_long"].str.fullmatch(r"\d+", na=False)
b["pid10"] = b["pid_long"].where(is_digits).str.zfill(10)
raw_match = b["pid_long"].isin(parcel_bg.index).sum()
exact = b["pid10"].isin(parcel_bg.index)
base_id = b["pid10"].str[:7] + "000"
base = ~exact & base_id.isin(parcel_bg.index)
b["location_method"] = np.select([exact, base], ["parcel", "base_parcel"], default=None)
b["GEOID"] = np.where(exact, b["pid10"].map(parcel_bg), np.where(base, base_id.map(parcel_bg), None))

# Tract fallback: 2010 tract -> 2020 block groups, split by land area.
xw = pd.read_parquet(config.PROCESSED / "bg2010_to_bg2020.parquet")
xw["tract10"] = xw["GEOID10"].str[:11]
tw = xw.groupby(["tract10", "GEOID20"])["AREALAND_PART"].sum().reset_index()
tw["w"] = tw["AREALAND_PART"] / tw.groupby("tract10")["AREALAND_PART"].transform("sum")
tw = tw[tw["w"] > 0]
need = b["location_method"].isna() & b["census_tract_number"].isin(tw["tract10"])
b.loc[need, "location_method"] = "tract_area_split"

located = b[b["location_method"].isin(["parcel", "base_parcel"])].assign(weight=1.0)
split = (b[need].drop(columns="GEOID")
         .merge(tw[["tract10", "GEOID20", "w"]], left_on="census_tract_number", right_on="tract10")
         .rename(columns={"GEOID20": "GEOID", "w": "weight"}).drop(columns="tract10"))
rows = pd.concat([located, split], ignore_index=True)
outside = rows["GEOID"].isna() | ~rows["GEOID"].isin(bos["GEOID"])

qa.append("\n## Placing buildings on the map")
qa.append(f"- Match to the parcel map using the ID as stored: {raw_match:,} ({raw_match / len(b):.1%})")
qa.append("| how placed | rows |\n|---|---|")
qa += [f"| {k} | {v:,} |" for k, v in b["location_method"].fillna("not placed").value_counts().items()]
np_ = b[b["location_method"].isna()]
qa.append(f"\n- Not placed (no usable parcel ID or tract): {len(np_):,}; by use: "
          + ", ".join(f"{k} {v}" for k, v in np_["use_class"].fillna("blank").value_counts().items()))
qa.append(f"- Placed but outside the 581 Boston block groups (in block groups mostly outside the city): "
          f"{rows.loc[outside, 'weight'].sum():,.0f} rows")
rows = rows[~outside].copy()

# --- 2. Classify and fill missing unit counts --------------------------------------------------
residential = rows["use_class"].isin(["Residential", "Residential (Mixed-Use)"])
accessory = rows["assessor_description"].eq(config.ACCESSORY_DESCRIPTION)
group_q = rows["assessor_description"].isin(config.GROUP_QUARTERS_DESCRIPTIONS)
rows["category"] = rows["use_class"].map({
    "Residential": "residential", "Residential (Mixed-Use)": "mixed_use", "Commercial": "commercial",
    "Industrial": "industrial", "Public & Quasi-Public": "public", "Vacant": "vacant"}).fillna("unknown")
rows.loc[accessory, "category"] = "accessory"
rows.loc[group_q & residential, "category"] = "group_quarters"
# Public housing is tax-exempt, so the assessor files most of it as public property with no unit count.
public_housing = rows["assessor_description"].isin(config.PUBLIC_HOUSING_DESCRIPTIONS) & ~residential
rows.loc[public_housing, "category"] = "public_housing"
HOME_CATEGORIES = ["residential", "mixed_use", "public_housing"]

units = rows["units_res"].copy()
units[rows["category"].isin(["accessory", "group_quarters"])] = 0
miss = units.isna() & rows["category"].isin(HOME_CATEGORIES)

# Typical living area per home for each land-use code, from rows that do report units.
ref = rows[(rows["units_res"] > 0) & (rows["living_area"] > 0) & residential].drop_duplicates("id")
la_per_unit = (ref["living_area"] / ref["units_res"]).groupby(ref["lu"]).median()
la_per_unit_apts = la_per_unit.get("A")
# Public housing and other exempt buildings (code E) use the apartment-building figure.
per_unit = rows.loc[miss, "lu"].map(la_per_unit).where(~rows.loc[miss, "category"].eq("public_housing"))
per_unit = per_unit.fillna(la_per_unit_apts)
area = rows.loc[miss, "living_area"].where(rows.loc[miss, "living_area"] > 0,
                                           rows.loc[miss, "gross_area"] * 0.8)
est = (area / per_unit).round()
# Building type only caps the estimate. It is not used as a minimum: in large complexes every small
# building is tagged with the whole complex's size (e.g. "100+ units" on a 2,500 sq ft building).
hi = rows.loc[miss, "building_typology"].map(lambda t: config.TYPOLOGY_UNIT_RANGE.get(t, (1, None))[1])
est = est.fillna(1).clip(lower=1)
est = est.where(hi.isna(), np.minimum(est, hi.fillna(np.inf)))
units[miss] = est
rows["units_res_filled"] = units.fillna(0)
rows["units_estimated"] = np.where(miss, rows["units_res_filled"], 0.0)

qa.append("\n## Homes (residential units)")
one = rows.drop_duplicates("id")  # each inventory row once, for city totals
qa.append(f"- Reported units in placed rows: {one['units_res'].sum():,.0f}")
mo = one[one["id"].isin(rows.loc[miss, "id"])]
qa.append(f"- Residential and mixed-use rows with no unit count: {len(mo):,}; most common descriptions: "
          + ", ".join(f"{k} {v}" for k, v in mo["assessor_description"].value_counts().head(5).items()))
qa.append("- Typical living area per home used for the estimate (square feet, by land-use code): "
          + ", ".join(f"{k} {v:.0f}" for k, v in la_per_unit.items() if k in mo["lu"].unique()))
qa.append(f"- Estimated units added: {(rows['units_estimated'] * rows['weight']).sum():,.0f}")
qa.append(f"- Rows set to 0 units: {int(rows.loc[accessory, 'id'].nunique())} sheds/garages on house lots, "
          f"{int(rows.loc[group_q & residential, 'id'].nunique())} group-quarters buildings (dorms, nursing homes)")

# --- 3. Aggregate to block groups ----------------------------------------------------------
w = rows["weight"]
rows["is_res"] = rows["category"].isin(HOME_CATEGORIES)
typ = rows["building_typology"]
rows["units_single_family"] = np.where(typ.eq("Single-Family"), rows["units_res_filled"], 0)
rows["units_2_3"] = np.where(typ.isin(["Multi-Family (2 units)", "Multi-Family (3 units)"]), rows["units_res_filled"], 0)
rows["units_7plus"] = np.where(rows["is_res"] & ~typ.isin(["Single-Family", "Multi-Family (2 units)",
                                                          "Multi-Family (3 units)", "Multi-Family (4-6 units)"])
                               & (rows["units_res_filled"] >= 7), rows["units_res_filled"], 0)
rows["res_owner_occ"] = (rows["is_res"] & rows["own_occ"].eq("Y")).astype(float)
ga = rows["gross_area"].fillna(0)


def wsum(mask_or_values):
    return (pd.Series(mask_or_values, index=rows.index).astype(float) * w).groupby(rows["GEOID"]).sum()


agg = pd.DataFrame({
    "n_properties": wsum(1.0),
    "n_residential": wsum(rows["category"].eq("residential")),
    "n_mixed_use": wsum(rows["category"].eq("mixed_use")),
    "n_public_housing": wsum(rows["category"].eq("public_housing")),
    "n_commercial": wsum(rows["category"].eq("commercial")),
    "n_industrial": wsum(rows["category"].eq("industrial")),
    "n_public": wsum(rows["category"].eq("public")),
    "n_vacant": wsum(rows["category"].eq("vacant")),
    "n_parking_garages": wsum(typ.eq("Garage")),
    "res_units": wsum(rows["units_res_filled"]),
    "res_units_estimated": wsum(rows["units_estimated"]),
    "res_units_single_family": wsum(rows["units_single_family"]),
    "res_units_2_3_family": wsum(rows["units_2_3"]),
    "res_units_7plus": wsum(rows["units_7plus"]),
    "com_units": wsum(rows["units_com"].fillna(0)),
    "res_owner_occupied_props": wsum(rows["res_owner_occ"]),
    "floor_area_residential_sqft": wsum(np.where(rows["is_res"], ga, 0)),
    "floor_area_commercial_sqft": wsum(np.where(rows["category"].isin(["commercial", "industrial"]), ga, 0)),
    "floor_area_office_sqft": wsum(np.where(typ.eq("Office"), ga, 0)),
    "floor_area_retail_food_sqft": wsum(np.where(typ.isin(["Retail", "Restaurant", "Supermarket"]), ga, 0)),
    "floor_area_public_sqft": wsum(np.where(rows["category"].eq("public"), ga, 0)),
    "n_tract_split": wsum(rows["location_method"].eq("tract_area_split")),
})
out = agg.reindex(sorted(bos["GEOID"])).fillna(0)
out.index.name = "GEOID"
n_res_props = out["n_residential"] + out["n_mixed_use"] + out["n_public_housing"]
out["single_family_unit_share"] = (out["res_units_single_family"] / out["res_units"]).where(out["res_units"] > 0)
out["units_7plus_share"] = (out["res_units_7plus"] / out["res_units"]).where(out["res_units"] > 0)
out["owner_occupied_share"] = (out["res_owner_occupied_props"] / n_res_props).where(n_res_props > 0)
out["units_estimated_share"] = (out["res_units_estimated"] / out["res_units"]).where(out["res_units"] > 0)
land = bos.set_index("GEOID")["land_km2"].reindex(out.index)
out["land_km2"] = land
for c in ["res_units", "n_commercial", "floor_area_commercial_sqft"]:
    out[c + "_per_km2"] = (out[c] / land).where(land > 0)
out["snapshot"] = "2020-02"

# --- 4. Cross-check homes against the Census survey -----------------------------------------
acs = pd.read_parquet(config.PROCESSED / "acs_bg.parquet").set_index("GEOID")["housing_units"]
out["acs_housing_units"] = acs.reindex(out.index)
out["units_vs_acs_ratio"] = (out["res_units"] / out["acs_housing_units"]).where(out["acs_housing_units"] >= 50)
out = out.reset_index()
out.to_parquet(config.PROCESSED / "buildings_bg.parquet", index=False)

qa.append("\n## Block-group totals")
qa.append(f"- Homes: {out['res_units'].sum():,.0f} (of which estimated {out['res_units_estimated'].sum():,.0f}); "
          f"the Census survey (2020-24) counts {out['acs_housing_units'].sum():,.0f}")
r = out["units_vs_acs_ratio"].dropna()
both = out[["res_units", "acs_housing_units"]].dropna()
corr = np.corrcoef(both["res_units"], both["acs_housing_units"])[0, 1]
qa.append(f"- Per block group, inventory homes vs Census homes: correlation {corr:.2f}; ratio median {r.median():.2f}, "
          f"10th-90th percentile {r.quantile(.1):.2f}-{r.quantile(.9):.2f}")
qa.append(f"- Block groups where the inventory has under half or over double the Census count: "
          f"{int(((r < .5) | (r > 2)).sum())} of {len(r)} (block groups with at least 50 Census homes)")
odd = out.loc[out["units_vs_acs_ratio"].notna() & ((out["units_vs_acs_ratio"] < .5) | (out["units_vs_acs_ratio"] > 2))]
qa.append("| block group | inventory homes | Census homes | estimated share |\n|---|---|---|---|")
qa += [f"| {g.GEOID} | {g.res_units:,.0f} | {g.acs_housing_units:,.0f} | {g.units_estimated_share:.0%} |"
       for g in odd.sort_values("units_vs_acs_ratio").itertuples()]
qa.append(f"\n- Single-family share of homes: inventory vs Census (`single_unit_share`, which also counts row "
          f"houses) correlation: "
          f"{out['single_family_unit_share'].corr(pd.read_parquet(config.PROCESSED / 'acs_bg.parquet').set_index('GEOID')['single_unit_share'].reindex(out['GEOID']).set_axis(out.index)):.2f}")
qa.append(f"- Block groups with no properties at all: {int((out['n_properties'] == 0).sum())}")
qa.append(f"- Parking garages: {out['n_parking_garages'].sum():,.0f}")

(config.QA / "05_buildings.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
