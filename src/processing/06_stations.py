"""Step 6: existing public EV charging stations in and near Boston (DOE Alternative Fuels Data Center).

The AFDC file is a current snapshot (retrieved November 2026) of public, open EV stations in Massachusetts.
Stations that closed or were removed are not in it, so counts for past quarters are a lower bound.

What this step does:
1. Keeps stations inside the Boston block groups (located by their coordinates, because many Boston
   stations list a neighborhood such as Dorchester as their city) plus stations up to STATION_BUFFER_M
   outside, which still serve Boston drivers.
2. Fills blank port counts with 0 (a blank means the station has no ports of that type).
3. Groups records within STATION_SITE_RADIUS_M into sites, because ChargePoint lists each charging post
   as its own station.
4. Computes charging power per station from the reported power of each port; blanks get the Boston median
   for that charger type.
5. Flags stations most drivers cannot use: Tesla-only chargers, residents-only apartment buildings, a fleet
   garage, and airport taxi/ride-app lots that need approval.
6. Flags open dates that are listing batches (many sites sharing one date), where the station likely opened earlier.
7. Totals ports and power per Boston block group now, within STATION_NEARBY_M of each block group, and as of
   the start of each quarter in the vehicle panel (from each station's open date).

Inputs  (data/raw/): afdc_public_ev_stations_ma.geojson; (data/processed/): bg_boston.gpkg, mvc_bg_quarter.parquet
Outputs (data/processed/): stations_boston.gpkg, stations_bg.parquet, stations_bg_quarter.parquet, qa/06_stations.md
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 6 QA: existing public charging stations (AFDC)\n"]

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg").to_crs(config.CRS_METRIC)
bos_ids = sorted(bos["GEOID"])
city = bos.union_all()

raw = gpd.read_file(config.RAW / "afdc_public_ev_stations_ma.geojson").to_crs(config.CRS_METRIC)
snapshot = pd.to_datetime(raw["date_last_confirmed"]).max().date()
qa.append(f"- Massachusetts records: {len(raw):,}; latest confirmation date in the file: {snapshot}")
assert raw["id"].is_unique, "repeated station IDs"
assert (raw["status_code"] == "E").all() and (raw["access_code"] == "public").all()

# --- 1. Location: inside Boston block groups, or within the buffer outside -------------------
st = gpd.sjoin(raw, bos[["GEOID", "geometry"]], how="left", predicate="within").drop(columns="index_right")
st["dist_to_boston_m"] = st.geometry.distance(city).round(1)
st["in_boston"] = st["GEOID"].notna()
st = st[st["in_boston"] | (st["dist_to_boston_m"] <= config.STATION_BUFFER_M)].copy()
inb = st["in_boston"]
qa.append(f"- Inside Boston block groups: {inb.sum():,}; within {config.STATION_BUFFER_M:,} m outside: {(~inb).sum():,}")
qa.append(f"- Of the Boston stations, {(st.loc[inb, 'city'] != 'Boston').sum()} list a city other than "
          f"\"Boston\" ({', '.join(sorted(st.loc[inb & (st['city'] != 'Boston'), 'city'].unique()))}), "
          f"which is why location, not the city field, decides")

# --- 2. Ports: blank means none of that type ---------------------------------------------------
port_cols = {"ev_level1_evse_num": "ports_l1", "ev_level2_evse_num": "ports_l2", "ev_dc_fast_num": "ports_dc"}
for c in port_cols:
    qa.append(f"- `{c}` blank for {st.loc[inb, c].isna().sum()} of {inb.sum()} Boston stations (set to 0)")
st = st.rename(columns=port_cols)
st[list(port_cols.values())] = st[list(port_cols.values())].fillna(0).astype(int)
st["ports_total"] = st[list(port_cols.values())].sum(axis=1)
assert (st["ports_total"] > 0).all(), "a station with no ports"

# --- 3. Sites: records within STATION_SITE_RADIUS_M of each other -------------------------------
blobs = gpd.GeoDataFrame(geometry=list(st.buffer(config.STATION_SITE_RADIUS_M).union_all().geoms),
                         crs=config.CRS_METRIC)
blobs["site_id"] = np.arange(len(blobs))
st = gpd.sjoin(st, blobs, how="left", predicate="within").drop(columns="index_right")
assert st["site_id"].notna().all()

# --- 4. Power per port, from each station's list of charging units -----------------------------
def mean_kw(units, level):
    vals = []
    for u in units if isinstance(units, list) else []:
        if u.get("charging_level") != level:
            continue
        for c in (u.get("connectors") or {}).values():
            if c and c.get("port_count") and c.get("power_kw"):
                vals += [c["power_kw"]] * int(c["port_count"])
    return np.mean(vals) if vals else np.nan

st["kw_per_port_l2"] = st["ev_charging_units"].apply(mean_kw, level="2")
st["kw_per_port_dc"] = st["ev_charging_units"].apply(mean_kw, level="dc_fast")
med = {lvl: st.loc[inb & (st[f"ports_{lvl}"] > 0), f"kw_per_port_{lvl}"].median() for lvl in ["l2", "dc"]}
for lvl in ["l2", "dc"]:
    has = st[f"ports_{lvl}"] > 0
    miss = has & st[f"kw_per_port_{lvl}"].isna()
    qa.append(f"- Power per port, {lvl}: Boston median {med[lvl]:.1f} kW; missing for {miss.sum()} stations "
              f"with such ports (filled with the median)")
    st[f"kw_per_port_{lvl}"] = st[f"kw_per_port_{lvl}"].where(~miss, med[lvl]).where(has)
L1_KW = 1.4  # standard 120 V outlet; no Boston station has Level 1 ports
st["power_kw"] = (st["ports_l1"] * L1_KW + st["ports_l2"] * st["kw_per_port_l2"].fillna(0)
                  + st["ports_dc"] * st["kw_per_port_dc"].fillna(0)).round(1)

# --- 5. Who can use it --------------------------------------------------------------------------
conn = st["ev_connector_types"].apply(lambda x: set(x) if isinstance(x, (list, np.ndarray)) else set())
access_text = st["access_days_time"].fillna("")
st["tesla_only"] = conn.apply(lambda s: s == {"TESLA"}) | access_text.str.contains("Teslas only", case=False)
st["limited_access"] = (st["facility_type"].isin(config.LIMITED_ACCESS_FACILITY_TYPES)
                        | access_text.str.contains("|".join(config.LIMITED_ACCESS_PHRASES), case=False)
                        | st["restricted_access"].fillna(False).astype(bool))
st["open_to_all"] = ~(st["tesla_only"] | st["limited_access"])
reason = np.select([st["tesla_only"], st["facility_type"].eq("MULTI_UNIT_DWELLING"),
                    st["facility_type"].eq("FLEET_GARAGE"), access_text.str.contains("approval", case=False),
                    st["restricted_access"].fillna(False).astype(bool)],
                   ["Tesla only", "apartment building (likely residents only)", "fleet garage",
                    "approval needed (taxi / ride-app / limo lot)", "restricted to customers"], default="")
st["access_note"] = reason

# --- 6. Open dates and listing batches ------------------------------------------------------------
st["open_date"] = pd.to_datetime(st["open_date"])
b = st[inb].groupby("open_date").agg(n=("id", "size"), sites=("site_id", "nunique"))
batch_dates = b[(b["n"] >= config.STATION_BATCH_MIN_RECORDS) & (b["sites"] >= config.STATION_BATCH_MIN_SITES)].index
st["open_date_is_batch"] = st["open_date"].isin(batch_dates)

# --- Point file ------------------------------------------------------------------------------------
keep = ["id", "station_name", "street_address", "city", "zip", "GEOID", "in_boston", "dist_to_boston_m",
        "site_id", "ev_network", "facility_type", "ports_l1", "ports_l2", "ports_dc", "ports_total",
        "kw_per_port_l2", "kw_per_port_dc", "power_kw", "tesla_only", "limited_access", "open_to_all",
        "access_note", "open_date", "open_date_is_batch", "date_last_confirmed", "geometry"]
pts = st[keep].copy()
pts["open_date"] = pts["open_date"].dt.date.astype(str)
pts["date_last_confirmed"] = pd.to_datetime(pts["date_last_confirmed"]).dt.date.astype(str)
pts["snapshot"] = str(snapshot)
pts.to_crs(config.CRS_STORAGE).to_file(config.PROCESSED / "stations_boston.gpkg", driver="GPKG")

# --- 7. Block-group totals -------------------------------------------------------------------------
def bg_totals(df):
    g = df.groupby("GEOID")
    out = pd.DataFrame({
        "n_station_records": g.size(),
        "n_sites": g["site_id"].nunique(),
        "ports_l2": g["ports_l2"].sum(),
        "ports_dc": g["ports_dc"].sum(),
        "ports_total": g["ports_total"].sum(),
        "power_kw": g["power_kw"].sum(),
        "ports_open_to_all": df[df["open_to_all"]].groupby("GEOID")["ports_total"].sum(),
        "ports_dc_open_to_all": df[df["open_to_all"]].groupby("GEOID")["ports_dc"].sum(),
        "power_kw_open_to_all": df[df["open_to_all"]].groupby("GEOID")["power_kw"].sum(),
    }).reindex(bos_ids)
    return out.fillna(0)

b_in = st[inb]
cur = bg_totals(b_in)
cur["has_station"] = cur["ports_total"] > 0

# Ports near each block group's demand point (where its residents live; step 1), including stations just outside the city.
rep = gpd.GeoDataFrame(bos[["GEOID"]], geometry=gpd.points_from_xy(bos["demand_x_m"], bos["demand_y_m"]),
                       crs=config.CRS_METRIC)
near = gpd.sjoin(rep.assign(geometry=rep.buffer(config.STATION_NEARBY_M)),
                 st[st["open_to_all"]][["ports_total", "ports_dc", "power_kw", "site_id", "geometry"]],
                 how="inner", predicate="contains")
g = near.groupby("GEOID")
r = config.STATION_NEARBY_M
cur[f"ports_open_to_all_within_{r}m"] = g["ports_total"].sum().reindex(bos_ids).fillna(0)
cur[f"ports_dc_open_to_all_within_{r}m"] = g["ports_dc"].sum().reindex(bos_ids).fillna(0)
cur[f"power_kw_open_to_all_within_{r}m"] = g["power_kw"].sum().reindex(bos_ids).fillna(0)
cur[f"sites_open_to_all_within_{r}m"] = g["site_id"].nunique().reindex(bos_ids).fillna(0)

# Distance from each block group's demand point (where its residents live; step 1) to the nearest station open to all.
open_pts = st[st["open_to_all"]]
cur["dist_nearest_open_station_m"] = rep.set_index("GEOID").geometry.apply(
    lambda p: open_pts.distance(p).min()).round(0).reindex(bos_ids)
cur["snapshot"] = str(snapshot)
int_cols = [c for c in cur.columns if c.startswith(("n_", "ports", "sites"))]
cur[int_cols] = cur[int_cols].astype(int)
cur = cur.reset_index().rename(columns={"index": "GEOID"})
cur.to_parquet(config.PROCESSED / "stations_bg.parquet", index=False)

# Quarterly history: stations open on the first day of each quarter of the vehicle panel.
quarters = sorted(pd.read_parquet(config.PROCESSED / "mvc_bg_quarter.parquet", columns=["quarter"])["quarter"].unique())
frames = []
for q in quarters:
    start = pd.Period(q, freq="Q").start_time
    t = bg_totals(b_in[b_in["open_date"] < start])
    t["quarter"] = q
    t["quarter_start"] = start.date()
    frames.append(t)
hist = pd.concat(frames).reset_index().rename(columns={"index": "GEOID"})
hist_int = [c for c in hist.columns if c.startswith(("n_", "ports"))]
hist[hist_int] = hist[hist_int].astype(int)
# Quarters starting on or before the largest listing batch miss those stations even if they were already open.
main_batch = b.loc[batch_dates, "n"].idxmax()
hist["before_main_listing_batch"] = pd.to_datetime(hist["quarter_start"]) <= main_batch
hist = hist[["GEOID", "quarter", "quarter_start"] + [c for c in hist.columns if c not in ("GEOID", "quarter", "quarter_start")]]
hist.to_parquet(config.PROCESSED / "stations_bg_quarter.parquet", index=False)

# --- QA ---------------------------------------------------------------------------------------------
qa.append(f"- `restricted_access` is True for {raw['restricted_access'].fillna(False).astype(bool).sum()} "
          f"Massachusetts stations and {st.loc[inb, 'restricted_access'].fillna(False).astype(bool).sum()} in Boston")
qa.append("\n## Boston totals now")
bi = st[inb]
qa.append(f"- Station records: {len(bi):,}; sites (records within {config.STATION_SITE_RADIUS_M} m grouped): "
          f"{bi['site_id'].nunique():,}; distinct street addresses: {bi['street_address'].str.lower().str.strip().nunique():,}")
qa.append(f"- Ports: Level 1 {bi['ports_l1'].sum():,}, Level 2 {bi['ports_l2'].sum():,}, fast {bi['ports_dc'].sum():,}; "
          f"total power {bi['power_kw'].sum():,.0f} kW")
qa.append(f"- Block groups with at least one station: {cur['has_station'].sum()} of {len(cur)}")
qa.append(f"- Network: " + "; ".join(f"{k} {v}" for k, v in bi["ev_network"].value_counts().head(6).items()))
qa.append("\n## Stations most drivers cannot use (kept, flagged; excluded from `*_open_to_all`)")
qa.append("| reason | records | Level 2 ports | fast ports |\n|---|---|---|---|")
for k, d in bi[~bi["open_to_all"]].groupby("access_note"):
    qa.append(f"| {k} | {len(d)} | {d['ports_l2'].sum()} | {d['ports_dc'].sum()} |")
qa.append("\n## Open dates")
qa.append("| open date | Boston records | sites |\n|---|---|---|")
for dte, r_ in b.loc[batch_dates].iterrows():
    qa.append(f"| {dte.date()} | {r_['n']} | {r_['sites']} |")
qa.append("These dates are listing batches: many separate sites share one open date, so the date is likely "
          "when they were added to the database, not when they opened.")
qa.append("\n| year | Boston records opened | ports opened |\n|---|---|---|")
for y, d in bi.groupby(bi["open_date"].dt.year):
    qa.append(f"| {y} | {len(d)} | {d['ports_total'].sum()} |")
qa.append("\n## Boston ports open at the start of selected quarters (lower bound: closed stations are missing)")
qa.append("| quarter | sites | ports | fast ports |\n|---|---|---|---|")
for q in quarters[::4] + [quarters[-1]]:
    h = hist[hist["quarter"] == q]
    qa.append(f"| {q} | {h['n_sites'].sum()} | {h['ports_total'].sum():,} | {h['ports_dc'].sum()} |")
qa.append(f"\n- Block groups whose nearest station open to all is more than {r:,} m away: "
          f"{(cur['dist_nearest_open_station_m'] > r).sum()}; median distance {cur['dist_nearest_open_station_m'].median():,.0f} m")

(config.QA / "06_stations.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
