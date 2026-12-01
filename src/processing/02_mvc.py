"""Step 2: MassDOT Vehicle Census (MVC), the EV target.

Builds a zero-filled Boston block group x quarter x fuel class panel of vehicle counts.

Field meanings (inferred from the data; MassDOT publishes no field dictionary for this layer):
- BLOCKGROUP: 2020 block group where the vehicle is located. Blank for vehicles that were not
  geocoded.
- MUNICIPALITY: the vehicle's municipality. For located vehicles it agrees with the block group's
  city 99.6% of the time, so it is a location label that also covers un-geocoded vehicles. One
  (DATE, BLOCKGROUP, FUELCLASS) key can appear under several labels, so counts are summed.
- DAILYMILES: total daily miles of all vehicles in the row, not a per-vehicle average. It scales
  with COUNT and gives 28-34 miles per vehicle per day.

Un-geocoded vehicles: `*_adj` counts use the MVC ZIP-code snapshot (about 1% blank ZIPs) to
estimate, ZIP by ZIP, how much the geocoded share has fallen since the stable period. Each block
group is scaled by its ZIP's factor. Fleet ZIPs (Logan Airport) get the pooled factor, so fleets
are not spread onto homes. `*_adj_city` (scaled to the Boston-labeled total) is a sensitivity
check. Raw counts are kept as `*_obs`.

Inputs  (data/raw/): massdot_mvc_snapshot_block_group.csv, massdot_mvc_snapshot_zip_code.csv;
        (data/processed/): bg_boston.gpkg, bg_to_zcta.parquet
Outputs (data/processed/): mvc_bg_quarter_long.parquet, mvc_bg_quarter.parquet,
                           mvc_boston_quarter_totals.parquet, mvc_zip_quarter.parquet, qa/02_mvc.md, qa/02_mvc_totals.png
"""
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 2 QA: MassDOT Vehicle Census\n"]

mvc = pd.read_csv(config.RAW / "massdot_mvc_snapshot_block_group.csv", dtype={"BLOCKGROUP": str})
mvc["DATE"] = pd.to_datetime(mvc["DATE"])
mvc["fuel"] = mvc["FUELCLASS"].map(config.FUEL_CLASS_NAMES)
assert mvc["fuel"].notna().all(), "Unexpected FUELCLASS value"
assert (mvc["COUNT"] >= 1).all()
dates = sorted(mvc["DATE"].unique())
qa.append(f"- Raw rows: {len(mvc):,}; quarters: {len(dates)} "
          f"({pd.Timestamp(dates[0]).date()} to {pd.Timestamp(dates[-1]).date()})")

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg")[["GEOID"]]
bos_ids = set(bos["GEOID"])
mvc["blank_bg"] = mvc["BLOCKGROUP"].isna()
mvc["in_boston_bg"] = mvc["BLOCKGROUP"].isin(bos_ids)
mvc["boston_label"] = mvc["MUNICIPALITY"] == config.MVC_BOSTON_LABEL

# --- Field checks ---------------------------------------------------------------------
located = mvc[~mvc["blank_bg"]]
lab = located[located["boston_label"]]
qa.append("\n## Field checks")
qa.append(f"- Boston-labeled located vehicles that sit in Boston block groups: "
          f"{lab.loc[lab.in_boston_bg, 'COUNT'].sum() / lab['COUNT'].sum():.4f}")
inb = located[located["in_boston_bg"]]
qa.append(f"- Vehicles in Boston block groups that carry the Boston label: "
          f"{inb.loc[inb.boston_label, 'COUNT'].sum() / inb['COUNT'].sum():.4f}")
mpv = mvc.groupby("fuel")["DAILYMILES"].sum() / mvc.groupby("fuel")["COUNT"].sum()
qa.append("- DAILYMILES per vehicle (sum / count): "
          + ", ".join(f"{k} {v:.1f}" for k, v in mpv.items()) + " -> DAILYMILES is a row total")

# --- Boston totals and the un-geocoded share -------------------------------------------
lab_all = mvc[mvc["boston_label"]]
tot = (lab_all.groupby(["DATE", "fuel"])["COUNT"].sum().rename("label_total").to_frame()
       .join(lab_all[~lab_all["blank_bg"]].groupby(["DATE", "fuel"])["COUNT"].sum().rename("label_located"))
       .join(inb.groupby(["DATE", "fuel"])["COUNT"].sum().rename("in_boston_bgs")))
tot["blank_share"] = 1 - tot["label_located"] / tot["label_total"]
tot["scale"] = tot["label_total"] / tot["label_located"]
tot = tot.reset_index()
tot.to_parquet(config.PROCESSED / "mvc_boston_quarter_totals.parquet", index=False)

qa.append("\n## Boston: un-geocoded share by quarter (Boston-labeled vehicles with blank block group)")
qa.append("\n| quarter | ice | hybrid | zev | zev label total | zev in Boston BGs |\n|---|---|---|---|---|---|")
bs = tot.pivot(index="DATE", columns="fuel", values="blank_share")
zt = tot[tot.fuel == "zev"].set_index("DATE")
for d in bs.index:
    qa.append(f"| {d.date()} | {bs.loc[d, 'ice']:.3f} | {bs.loc[d, 'hybrid']:.3f} | {bs.loc[d, 'zev']:.3f} "
              f"| {int(zt.loc[d, 'label_total']):,} | {int(zt.loc[d, 'in_boston_bgs']):,} |")

# --- Collapse, filter to Boston, zero-fill ----------------------------------------------
g = (inb.groupby(["BLOCKGROUP", "DATE", "fuel"])[["COUNT", "DAILYMILES"]].sum()
     .rename(columns={"COUNT": "count_obs", "DAILYMILES": "daily_miles_obs"}))
dupes = inb.groupby(["BLOCKGROUP", "DATE", "fuel"]).size()
qa.append("\n## Panel")
qa.append(f"- Boston (block group, quarter, fuel) keys split across several MUNICIPALITY labels "
          f"(summed): {int((dupes > 1).sum()):,}")
grid = pd.MultiIndex.from_product([sorted(bos_ids), dates, list(config.FUEL_CLASS_NAMES.values())],
                                  names=["BLOCKGROUP", "DATE", "fuel"])
long = g.reindex(grid, fill_value=0).reset_index().rename(columns={"BLOCKGROUP": "GEOID", "DATE": "date"})
qa.append(f"- Grid: {len(bos_ids)} block groups x {len(dates)} quarters x 3 fuel classes = {len(long):,} rows; "
          f"zero-filled: {int((long.count_obs == 0).sum()):,}")

# Citywide rescale (sensitivity check only): every block group scaled to the Boston-labeled total.
long = long.merge(tot[["DATE", "fuel", "scale"]].rename(columns={"DATE": "date"}), on=["date", "fuel"])
long["count_adj_city"] = long["count_obs"] * long["scale"]
long = long.drop(columns="scale")

# --- ZIP-based adjustment (primary) ------------------------------------------------------
# R_z(t,f) = ZIP-snapshot Boston count / located count of Boston block groups in ZIP z.
# s_z(t,f) = R_z(t,f) / R_z(stable baseline): the change in un-geocoded share since the stable
# period. count_adj = count_obs x sum_z w_bz s_z. Fleet ZIPs and thin ZIPs use the pooled s.
zipdf = pd.read_csv(config.RAW / "massdot_mvc_snapshot_zip_code.csv", dtype={"ZIPCODE": str})
zipdf = zipdf[zipdf["MUNICIPALITY"] == config.MVC_BOSTON_LABEL].copy()
zipdf["date"] = pd.to_datetime(zipdf["DATE"])
zipdf["fuel"] = zipdf["FUELCLASS"].map(config.FUEL_CLASS_NAMES)
Z = zipdf.dropna(subset=["ZIPCODE"]).groupby(["date", "fuel", "ZIPCODE"])["COUNT"].sum()
Z.index = Z.index.set_names(["date", "fuel", "ZCTA5"])
# The ZIP layer has its own blank ZIPs (up to 20% of Boston EVs in 2021, ~1% by 2025). Spread
# them across ZIPs proportionally so they don't show up as a change in the ratio.
zip_all = zipdf.groupby(["date", "fuel"])["COUNT"].sum()
Z = Z * (zip_all / Z.groupby(level=["date", "fuel"]).sum()).reindex(Z.index.droplevel("ZCTA5")).values
bz = pd.read_parquet(config.PROCESSED / "bg_to_zcta.parquet")
lz = long.merge(bz, on="GEOID")
L = (lz["count_obs"] * lz["w_bg_in_zip"]).groupby([lz["date"], lz["fuel"], lz["ZCTA5"]]).sum()
r = pd.DataFrame({"Z": Z, "L": L}).fillna(0)
stable_mask = r.index.get_level_values("date") <= pd.Timestamp(config.MVC_GEOCODE_STABLE_THROUGH)
base = r[stable_mask].groupby(level=["fuel", "ZCTA5"])[["Z", "L"]].sum()
base["R_base"] = base["Z"] / base["L"]
own_ok = (base["L"] >= config.MVC_ZIP_MIN_BASELINE) & (base["Z"] > 0)
own_ok &= ~base.index.get_level_values("ZCTA5").isin(config.MVC_FLEET_ZIPS)
r = r.join(base["R_base"]).join(own_ok.rename("own_ok"))
r["own_ok"] = r["own_ok"].fillna(False).astype(bool)
r["expected"] = r["L"] * r["R_base"]  # ZIP count if un-geocoded share were at its stable level
pooled = r[r["own_ok"]].groupby(level=["date", "fuel"])[["Z", "expected"]].sum()
pooled["s_pooled"] = pooled["Z"] / pooled["expected"]
r = r.join(pooled["s_pooled"], on=["date", "fuel"])
r["s"] = (r["Z"] / r["expected"]).where(r["own_ok"] & (r["L"] > 0), r["s_pooled"])
s = r["s"].reset_index()

lz = lz.merge(s, on=["date", "fuel", "ZCTA5"], how="left")
lz = lz.merge(pooled["s_pooled"].reset_index(), on=["date", "fuel"], how="left")
lz["s"] = lz["s"].fillna(lz["s_pooled"])
g_bg = (lz["w_bg_in_zip"] * lz["s"]).groupby([lz["GEOID"], lz["date"], lz["fuel"]]).sum().rename("zip_factor")
long = long.merge(g_bg.reset_index(), on=["GEOID", "date", "fuel"], how="left")
long = long.merge(pooled["s_pooled"].reset_index(), on=["date", "fuel"], how="left")
long["zip_factor"] = long["zip_factor"].fillna(long["s_pooled"])  # 2 block groups with no ZCTA
long["count_adj"] = long["count_obs"] * long["zip_factor"]
long["daily_miles_adj"] = long["daily_miles_obs"] * long["zip_factor"]
long = long.drop(columns="s_pooled")
long.to_parquet(config.PROCESSED / "mvc_bg_quarter_long.parquet", index=False)

# ZIP x quarter totals, for decision D11: 2025-26 is used at the ZIP level (out-of-sample check and calibration
# of block-group forecasts), because ZIP codes stayed about 99% complete when block groups did not.
la = long[["GEOID", "date", "fuel", "count_adj"]].merge(bz, on="GEOID")
alloc = (la["count_adj"] * la["w_bg_in_zip"]).groupby([la["date"], la["fuel"], la["ZCTA5"]]).sum()
zq = r[["Z", "L", "s", "own_ok"]].join(alloc.rename("bg_adj_in_zip")).reset_index().rename(columns={
    "ZCTA5": "zip", "Z": "zip_count", "L": "bg_located_in_zip", "s": "zip_factor", "own_ok": "zip_has_own_baseline"})
zq["fleet_zip"] = zq["zip"].isin(config.MVC_FLEET_ZIPS)
zq["quarter"] = zq["date"].dt.to_period("Q").astype(str)
zq["geocode_stable"] = zq["date"] <= pd.Timestamp(config.MVC_GEOCODE_STABLE_THROUGH)
zq.to_parquet(config.PROCESSED / "mvc_zip_quarter.parquet", index=False)

adj_tot = long.groupby(["date", "fuel"])[["count_obs", "count_adj", "count_adj_city"]].sum()
tot = tot.merge(adj_tot.reset_index().rename(columns={"date": "DATE"}), on=["DATE", "fuel"])
tot["pooled_s"] = tot.set_index(["DATE", "fuel"]).index.map(pooled["s_pooled"])
tot["not_allocated"] = tot["label_total"] - tot["count_adj"]  # fleets, blank ZIPs, ZIPs outside Boston
tot.to_parquet(config.PROCESSED / "mvc_boston_quarter_totals.parquet", index=False)

qa.append("\n## ZIP-based adjustment")
qa.append(f"- Fleet ZIPs (pooled factor, fleet vehicles not allocated): {config.MVC_FLEET_ZIPS}")
qa.append("- ZIPs with their own baseline, by fuel: "
          + ", ".join(f"{f} {int(own_ok.xs(f, level='fuel').sum())}" for f in ["ice", "hybrid", "zev"]))
qa.append("\n| quarter | pooled s: ice | hybrid | zev | EVs observed | EVs adj (ZIP) | EVs adj (city) | Boston-labeled EVs |"
          "\n|---|---|---|---|---|---|---|---|")
pv = tot.pivot(index="DATE", columns="fuel", values="pooled_s")
for d in pv.index:
    zr = tot[(tot.DATE == d) & (tot.fuel == "zev")].iloc[0]
    qa.append(f"| {d.date()} | {pv.loc[d, 'ice']:.3f} | {pv.loc[d, 'hybrid']:.3f} | {pv.loc[d, 'zev']:.3f} "
              f"| {zr.count_obs:,.0f} | {zr.count_adj:,.0f} | {zr.count_adj_city:,.0f} | {zr.label_total:,.0f} |")
z128 = r.xs("zev", level="fuel")
if "02128" in z128.index.get_level_values("ZCTA5"):
    e = z128.xs("02128", level="ZCTA5")
    qa.append("\n- ZIP 02128 EVs, ZIP count vs located (shows the airport fleet): "
              + ", ".join(f"{d.date()} {int(row.Z)}/{row.L:.0f}" for d, row in e.iloc[::4].iterrows()))

# --- Wide panel -------------------------------------------------------------------------
w = long.pivot_table(index=["GEOID", "date"], columns="fuel",
                     values=["count_obs", "count_adj", "count_adj_city", "daily_miles_obs"], aggfunc="sum")
w.columns = [f"{fuel}_{v}" for v, fuel in w.columns]
w = w.reset_index()
ev = [config.FUEL_CLASS_NAMES[c] for c in config.EV_FUEL_CLASSES]
fuels = list(config.FUEL_CLASS_NAMES.values())
for s in ["obs", "adj", "adj_city"]:
    w[f"total_vehicles_{s}"] = w[[f"{f}_count_{s}" for f in fuels]].sum(axis=1)
    w[f"ev_count_{s}"] = w[[f"{f}_count_{s}" for f in ev]].sum(axis=1)
w["ev_share"] = (w["ev_count_obs"] / w["total_vehicles_obs"]).where(w["total_vehicles_obs"] > 0)
# Fuel classes lose geocodes at different rates after 2024, so use the adjusted share there.
w["ev_share_adj"] = (w["ev_count_adj"] / w["total_vehicles_adj"]).where(w["total_vehicles_adj"] > 0)
# Share of the adjusted EV count that is imputed rather than located. After 2024-Q4 new and
# re-registered vehicles are not geocoded at all, so block-group growth within a ZIP is imputed.
w["ev_imputed_share"] = (1 - w["ev_count_obs"] / w["ev_count_adj"]).where(w["ev_count_adj"] > 0).clip(lower=0)
w["ev_daily_miles_obs"] = w[[f"{f}_daily_miles_obs" for f in ev]].sum(axis=1)
w["quarter"] = w["date"].dt.to_period("Q").astype(str)
w = w.sort_values(["GEOID", "date"])
gb = w.groupby("GEOID")
w["ev_adj_chg_qoq"] = gb["ev_count_adj"].diff(1)
w["ev_adj_chg_yoy"] = gb["ev_count_adj"].diff(4)
w["geocode_stable"] = w["date"] <= pd.Timestamp(config.MVC_GEOCODE_STABLE_THROUGH)

# Fleet flag: use the stable period so geocoding losses don't trigger it.
st = w[w["geocode_stable"]]
big = st.groupby("GEOID")["ev_count_obs"].max() >= config.FLEET_EV_COUNT_MIN
jump = st.groupby("GEOID")["ev_count_obs"].diff().abs().groupby(st["GEOID"]).max() >= config.FLEET_EV_JUMP_MIN
fleet = sorted(set(big[big].index) | set(jump[jump].index))
w["fleet_flag"] = w["GEOID"].isin(fleet)
w.to_parquet(config.PROCESSED / "mvc_bg_quarter.parquet", index=False)

qa.append(f"- `ev_count` = {config.EV_FUEL_CLASSES} (BEV + PHEV; see config)")
qa.append(f"- zev_count_obs <= total_vehicles_obs everywhere: "
          f"{bool((w.ev_count_obs <= w.total_vehicles_obs).all())}")
qa.append(f"- Block groups with 0 EVs in every quarter: "
          f"{int((w.groupby('GEOID').ev_count_obs.max() == 0).sum())}")
qa.append(f"- Geocode-stable quarters (<= {config.MVC_GEOCODE_STABLE_THROUGH}): "
          f"{int(w.drop_duplicates('date').geocode_stable.sum())} of {len(dates)}")

qa.append(f"\n## Possible fleet block groups (stable period; max EVs >= {config.FLEET_EV_COUNT_MIN} "
          f"or a quarterly change >= {config.FLEET_EV_JUMP_MIN})")
qa.append("\n| GEOID | max EVs | max abs quarterly change | max EV share |\n|---|---|---|---|")
for gid in fleet:
    r = st[st.GEOID == gid]
    qa.append(f"| {gid} | {int(r.ev_count_obs.max())} | {int(r.ev_count_obs.diff().abs().max())} "
              f"| {r.ev_share.max():.3f} |")

last = w[w["date"] == pd.Timestamp(config.MVC_GEOCODE_STABLE_THROUGH)]
qa.append(f"\n## Distribution at {config.MVC_GEOCODE_STABLE_THROUGH} (EVs per block group, observed)")
qa.append("- " + ", ".join(f"p{int(q * 100)} {last.ev_count_obs.quantile(q):.0f}"
                           for q in [0.1, 0.25, 0.5, 0.75, 0.9, 0.99]))
qa.append(f"- Boston EV share: {last.ev_count_obs.sum() / last.total_vehicles_obs.sum():.4f}")

# --- Chart: Boston-labeled total, ZIP-adjusted, and located counts ---------------
fig, axes = plt.subplots(1, 3, figsize=(13, 3.6), sharex=True)
titles = {"zev": "Zero-Emission (EV)", "hybrid": "Hybrid", "ice": "Not Advanced"}
for ax, f in zip(axes, ["zev", "hybrid", "ice"]):
    t = tot[tot.fuel == f]
    ax.plot(t.DATE, t.label_total, color="#2a6fdb", lw=2, label="Boston-labeled total")
    ax.plot(t.DATE, t.count_adj, color="#1a9e77", lw=2, label="Adjusted (ZIP-based)")
    ax.plot(t.DATE, t.in_boston_bgs, color="#d9822b", lw=2, label="Located in Boston block groups")
    ax.axvline(pd.Timestamp(config.MVC_GEOCODE_STABLE_THROUGH), color="#888", lw=1, ls="--")
    ax.set_title(titles[f], fontsize=10)
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color="#e5e5e5", lw=0.6)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
axes[0].set_ylabel("vehicles")
axes[0].legend(frameon=False, fontsize=8, loc="upper left")
fig.suptitle("Boston vehicles by quarter; dashed line = last geocode-stable quarter", fontsize=11)
fig.tight_layout()
fig.savefig(config.QA / "02_mvc_totals.png", dpi=150, bbox_inches="tight")

(config.QA / "02_mvc.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
