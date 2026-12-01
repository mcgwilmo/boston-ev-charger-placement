"""Step 8: candidate sites for new public chargers: city parking lots and metered curbs.

Tier 1 municipal lots come from the Transportation Department's own lot layer (32 lots with space counts).
Other lots come from the City Property Audit (January 2026), which lists city-owned or rented property but has
no land-use field, so parking lots are found by name and sorted into tiers:
  1. (also) audit "Municipal Lot" parcels not in the city's list, and the Lafayette Garage - flagged for checking
  2. parking lots at libraries, schools and other public-facing city buildings
  3. lots of other public agencies (Water and Sewer, Public Health) - a separate scenario
Name matches that are not usable lots (grass areas, playgrounds, police/fire/public-works yards, the tow
lot, parcels that are mostly a building or field, leased or non-city-used parcels) are kept in the QA list
with the reason but not in the output.

Curbside candidates come from parking meters (one meter per space), grouped into block faces (street, block,
side of street). They are the extension scenario.

Capacity is an assumption: lots get min(spaces, LOT_MAX_PORTS) ports, where spaces are the city's count for
listed municipal lots and area / LOT_SQFT_PER_SPACE otherwise; block faces get min(spaces, CURB_MAX_PORTS).

Inputs  (data/raw/): boston_municipal_parking_lots.geojson, boston_city_property_audit_2026.geojson,
        boston_parking_meters.geojson; (data/processed/): bg_boston.gpkg, stations_boston.gpkg
Outputs (data/processed/): candidates.gpkg (layers `sites` = points, `lots` = lot outlines), qa/08_candidates.md
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 8 QA: candidate sites\n"]
SQFT_PER_M2 = 10.7639

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg").to_crs(config.CRS_METRIC)
stations = gpd.read_file(config.PROCESSED / "stations_boston.gpkg").to_crs(config.CRS_METRIC)
open_st = stations[stations["open_to_all"]]

# --- Lots -----------------------------------------------------------------------------------------
aud = gpd.read_file(config.RAW / "boston_city_property_audit_2026.geojson")
qa.append(f"- Property audit records: {len(aud):,}; without a shape (dropped): {aud.geometry.isna().sum()}")
aud = aud[aud.geometry.notna()].to_crs(config.CRS_METRIC).copy()
aud["Owner"] = aud["Owner"].replace({"CITY OF BOSTON": "City of Boston"})
name = aud["Prop_NAME"].fillna("")
cust = aud["Care_and_Custody"].fillna("")
user = aud["User_Agency"].fillna("")

is_name = name.str.contains(config.LOT_NAME_PATTERN, case=False, regex=True)
lots = aud[is_name].copy()
n_name = len(lots)
excl = pd.Series("", index=lots.index)
rules = [
    (lots["Prop_NAME"].str.contains(config.LOT_EXCLUDE_PATTERN, case=False, regex=True), "not a usable lot (by name)"),
    (lots["Care_and_Custody"].isin(config.LOT_EXCLUDE_CUSTODY), "police / fire / public-works lot"),
    (lots["Lease"].eq("Lease"), "leased"),
    (lots["User_Agency"].fillna("").str.contains("Non C", case=False), "used by a non-city party"),
]
for mask, why in rules:
    excl = excl.where((excl != "") | ~mask, why)
tier = np.select(
    [lots["Prop_NAME"].str.contains(config.LOT_TIER1_PATTERN, case=False, regex=True),
     lots["Care_and_Custody"].isin(config.LOT_TIER2_CUSTODY) & lots["Owner"].eq("City of Boston"),
     lots["Owner"].isin(config.LOT_TIER3_OWNERS)],
    [1, 2, 3], default=0)
lots["tier"] = tier
excl = excl.where((excl != "") | (lots["tier"] > 0), "not a city department lot")
lots["excluded_reason"] = excl
review = lots.copy()
lots = lots[lots["excluded_reason"] == ""].copy()

# Merge parcels of the same lot (same name, within LOT_MERGE_DISTANCE_M of each other).
merged = []
for (nm, t), g in lots.groupby(["Prop_NAME", "tier"]):
    blobs = gpd.GeoSeries([g.buffer(config.LOT_MERGE_DISTANCE_M).union_all()], crs=config.CRS_METRIC).explode(index_parts=False)
    for blob in blobs:
        part = g[g.intersects(blob)]
        merged.append({
            "name": nm, "tier": t,
            "parcels": ";".join(part["Parcel"].astype(str)),
            "n_parcels": len(part),
            "address": part["Address"].iloc[0],
            "custody": part["Care_and_Custody"].iloc[0],
            "owner": part["Owner"].iloc[0],
            "lot_size_sf_listed": part["Lot_Size_SF"].sum(),
            "geometry": part.union_all(),
        })
lots = gpd.GeoDataFrame(merged, crs=config.CRS_METRIC)
lots["in_city_lot_list"] = False
lots["spaces_source"] = "estimated from lot area"

# Tier 1 comes first from the Transportation Department's own list of municipal lots (with space counts).
# Audit "Municipal Lot" parcels next to a listed lot are the same lot and are dropped; the rest are kept
# as tier 1 but flagged as not in the city's list.
city = gpd.read_file(config.RAW / "boston_municipal_parking_lots.geojson")
qa.append(f"- City municipal lot layer: {len(city)} records, {city.geometry.notna().sum()} with an outline "
          f"(the others are blank), {city['numberofspaces'].sum():,.0f} spaces")
city = city[city.geometry.notna()].to_crs(config.CRS_METRIC)
city_lots = gpd.GeoDataFrame({
    "name": "Municipal Lot " + city["lotnumber"].astype(int).astype(str),
    "tier": 1, "parcels": "", "n_parcels": 0,
    "address": (city["addressnumber"].fillna(0).astype(int).astype(str) + " " + city["street"].fillna("")
                + ", " + city["neighborhood"].fillna("")),
    "custody": "BTD", "owner": "City of Boston", "lot_size_sf_listed": np.nan,
    "est_spaces": city["numberofspaces"].astype(int),
    "in_city_lot_list": True, "spaces_source": "city lot list",
}, geometry=city.geometry.values, crs=config.CRS_METRIC)
near_city = (lots["tier"] == 1) & lots.geometry.apply(lambda g: (city.distance(g) <= config.LOT_CITY_LIST_MATCH_M).any())
qa.append(f"- Audit tier 1 lots that are the same as a listed municipal lot (replaced by the list): {near_city.sum()}; "
          f"audit tier 1 lots not in the list (kept, flagged): {((lots['tier'] == 1) & ~near_city).sum()}")
listed_hit = city.geometry.apply(lambda g: (lots.loc[lots["tier"] == 1].distance(g) <= config.LOT_CITY_LIST_MATCH_M).any())
qa.append(f"- Listed municipal lots the name rules had found: {listed_hit.sum()} of {len(city)}; missed: "
          + "; ".join(city_lots.loc[~listed_hit.to_numpy(), "name"] + " (" + city_lots.loc[~listed_hit.to_numpy(), "address"] + ")"))
lots = pd.concat([city_lots, lots[~near_city]], ignore_index=True)
lots = gpd.GeoDataFrame(lots, geometry="geometry", crs=config.CRS_METRIC)

lots["area_sqft"] = (lots.area * SQFT_PER_M2).round(0)
est = np.floor(lots["area_sqft"] / config.LOT_SQFT_PER_SPACE)
lots["est_spaces"] = lots["est_spaces"].where(lots["in_city_lot_list"], est).astype(int)
small = lots["est_spaces"] < config.LOT_MIN_SPACES
lots = lots[~small].copy()
lots["max_ports"] = lots["est_spaces"].clip(upper=config.LOT_MAX_PORTS)
lots["site_type"] = "lot"
lots["cost_class"] = np.where(lots["name"].str.contains("garage", case=False), "garage", "surface_lot")

# --- Curbside ------------------------------------------------------------------------------------------
met = gpd.read_file(config.RAW / "boston_parking_meters.geojson")
n_met = len(met)
met = met[met.geometry.notna() & met["meter_state"].eq("ACTIVE") & met["space_state"].eq("ACTIVE")].copy()
qa.append(f"- Parking meters: {n_met:,}; active with a location: {len(met):,} (each is one space)")
met = met.to_crs(config.CRS_METRIC)
met["dir"] = met["dir"].str.upper()
met = met.drop_duplicates(subset=["street", "blk_no", "dir", "space_number", "geometry"])
met = met[met[["street", "blk_no", "dir"]].notna().all(axis=1)]
faces = (met.groupby(["street", "blk_no", "dir"])
         .agg(spaces=("objectid", "size"), geometry=("geometry", lambda s: s.union_all().centroid))
         .reset_index())
faces = gpd.GeoDataFrame(faces, geometry="geometry", crs=config.CRS_METRIC)
faces["name"] = faces["street"] + " (block " + faces["blk_no"] + ", " + faces["dir"] + " side)"
faces["tier"] = 4
faces["max_ports"] = faces["spaces"].clip(upper=config.CURB_MAX_PORTS)
faces["site_type"] = "curb"
faces["cost_class"] = "curb"

# --- Combine, place in block groups, distance to existing stations ---------------------------------------
lot_pts = lots.copy()
lot_pts["geometry"] = lots.representative_point()
cols = ["name", "site_type", "tier", "cost_class", "max_ports", "geometry"]
sites = pd.concat([lot_pts[cols + ["est_spaces", "spaces_source", "in_city_lot_list", "area_sqft", "parcels",
                                   "address", "custody"]],
                   faces[cols + ["spaces", "street", "blk_no", "dir"]].rename(columns={"spaces": "est_spaces"})],
                  ignore_index=True)
sites = gpd.GeoDataFrame(sites, geometry="geometry", crs=config.CRS_METRIC)
sites["site_id"] = np.where(sites["site_type"] == "lot", "L", "C") + (sites.groupby("site_type").cumcount() + 1).astype(str).str.zfill(4)
# Lots come first in `sites`, in the same order as `lots`, so their outlines can be looked up by site_id.
outline = dict(zip(sites.loc[sites["site_type"] == "lot", "site_id"], lots.geometry))

j = gpd.sjoin(sites, bos[["GEOID", "geometry"]], how="left", predicate="within").drop(columns="index_right")
j = j[~j.index.duplicated()]
outside = j["GEOID"].isna()
near = gpd.sjoin_nearest(j[outside].drop(columns="GEOID"), bos[["GEOID", "geometry"]], how="left",
                         max_distance=config.CURB_SNAP_DISTANCE_M, distance_col="snap_m").drop(columns="index_right")
near = near[~near.index.duplicated()]
j.loc[outside, "GEOID"] = near["GEOID"]
j["snapped_to_bg"] = outside & j["GEOID"].notna()
n_drop = j["GEOID"].isna().sum()
sites = j[j["GEOID"].notna()].copy()

# Distance from each lot outline (or curb point) to the nearest existing station open to all.
lot_ids = sites["site_type"] == "lot"
shape = sites.apply(lambda r: outline.get(r["site_id"], r.geometry), axis=1)
sites["dist_nearest_open_station_m"] = shape.apply(lambda g: open_st.distance(g).min()).round(0)
sites["station_on_site"] = sites["dist_nearest_open_station_m"] <= config.CANDIDATE_STATION_ON_SITE_M
# Ports already installed on the site (all stations, including limited-access ones).
sites["existing_ports_on_site"] = shape.apply(
    lambda g: int(stations.loc[stations.distance(g) <= config.CANDIDATE_STATION_ON_SITE_M, "ports_total"].sum()))

path = config.PROCESSED / "candidates.gpkg"
if path.exists():
    path.unlink()
sites.to_crs(config.CRS_STORAGE).to_file(path, layer="sites", driver="GPKG")
lot_out = gpd.GeoDataFrame(sites.loc[lot_ids].drop(columns="geometry"),
                           geometry=[outline[s] for s in sites.loc[lot_ids, "site_id"]], crs=config.CRS_METRIC)
lot_out.to_crs(config.CRS_STORAGE).to_file(path, layer="lots", driver="GPKG")

# --- QA ------------------------------------------------------------------------------------------------
qa.append(f"\n## Lots")
qa.append(f"- Audit records whose name mentions parking, lot or garage: {n_name}")
qa.append("| outcome | records |\n|---|---|")
for k, v in review["excluded_reason"].replace("", "kept").value_counts().items():
    qa.append(f"| {k} | {v} |")
qa.append(f"- Kept records by tier: " + ", ".join(f"tier {t}: {v}" for t, v in review[review['excluded_reason'] == ''].groupby('tier').size().items()))
qa.append(f"- After merging parcels of the same lot: {len(lots) + small.sum()} lots; {small.sum()} too small "
          f"for {config.LOT_MIN_SPACES} spaces dropped; {len(lots)} kept")
tbl = lots.groupby("tier").agg(lots=("name", "size"), area_sqft=("area_sqft", "sum"), spaces=("est_spaces", "sum"), ports=("max_ports", "sum"))
qa.append("\n| tier | lots | area (sq ft) | estimated spaces | max ports |\n|---|---|---|---|---|")
for t, r in tbl.iterrows():
    qa.append(f"| {t} | {r.lots:.0f} | {r.area_sqft:,.0f} | {r.spaces:,.0f} | {r.ports:,.0f} |")
au = lots[lots["lot_size_sf_listed"].notna()]
c = np.corrcoef(au["area_sqft"], au["lot_size_sf_listed"])[0, 1]
qa.append(f"\n- Audit lots: listed lot size vs measured outline area: correlation {c:.3f}; median ratio "
          f"{(au['lot_size_sf_listed'] / au['area_sqft']).median():.2f}")
cl = lots[lots["in_city_lot_list"]]
ratio = cl["area_sqft"] / cl["est_spaces"]
qa.append(f"- Listed municipal lots: sq ft of outline per counted space: median {ratio.median():.0f}, middle half "
          f"{ratio.quantile(0.25):.0f}-{ratio.quantile(0.75):.0f} (sets LOT_SQFT_PER_SPACE = {config.LOT_SQFT_PER_SPACE})")
fl = lots[(lots["tier"] == 1) & ~lots["in_city_lot_list"]]
qa.append(f"- Tier 1 lots not in the city's list (kept, check before use): "
          + "; ".join(f"{r.name} ({r.address}, about {r.est_spaces} spaces)" for r in fl.itertuples()))
qa.append(f"- Name matches by department not kept: " + "; ".join(
    f"{r.Prop_NAME} ({r.Care_and_Custody}): {r.excluded_reason}" for r in review[review['excluded_reason'] != ''].drop_duplicates('Prop_NAME').itertuples()))
btd_other = aud[(cust.eq("BTD") | user.str.contains("BTD")) & ~is_name]
qa.append(f"- Transportation Department records not named as parking (not included; worth a manual look): "
          + "; ".join(f"{r.Prop_NAME} ({r.Parcel}, {r.Lot_Size_SF:,.0f} sq ft)" for r in btd_other.itertuples()))

qa.append(f"\n## Curbside")
qa.append(f"- Block faces (street, block, side): {len(faces)}; spaces per face: median {faces['spaces'].median():.0f}, "
          f"max {faces['spaces'].max()}; max ports {faces['max_ports'].sum():,}")
qa.append(f"- Sites just outside the Boston block groups assigned to the nearest one (within {config.CURB_SNAP_DISTANCE_M} m): "
          f"{int(sites['snapped_to_bg'].sum())}; dropped (farther): {n_drop}")

qa.append(f"\n## All candidates")
s = sites.groupby(["site_type", "tier"]).agg(sites=("site_id", "size"), ports=("max_ports", "sum"),
                                              bgs=("GEOID", "nunique"),
                                              on_site=("station_on_site", "sum"),
                                              existing=("existing_ports_on_site", "sum"),
                                              med_dist=("dist_nearest_open_station_m", "median"))
qa.append("| type | tier | sites | max ports | block groups | sites with a station already | ports already there | median distance to nearest station (m) |\n|---|---|---|---|---|---|---|---|")
for (ty, t), r in s.iterrows():
    qa.append(f"| {ty} | {t} | {r.sites:.0f} | {r.ports:,.0f} | {r.bgs:.0f} | {r.on_site:.0f} | {r.existing:,.0f} | {r.med_dist:,.0f} |")
qa.append(f"- Lots with a station on site: " + "; ".join(sites.loc[(sites['site_type'] == 'lot') & sites['station_on_site'], 'address'].astype(str)))

(config.QA / "08_candidates.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
