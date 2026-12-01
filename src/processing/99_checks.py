"""Step 11: final checks across all steps, run last by run_all.py.

Each step checks itself; this script checks that the steps agree with each other, compares the results with
published outside figures, and checks that every column of every output is documented. It writes a pass/fail
table to qa/99_checks.md and stops with an error if any check fails, so a broken change cannot slip through a
full rerun.

1. Consistency: every per-block-group file has the same 581 block groups once each (or once per quarter or
   year); totals carried from one step to another match; the shared tables in data/final/ match the files they
   are copied from.
2. Outside benchmarks (figures and sources in BENCHMARKS below): Boston's 2020 Census population, the Census
   survey's population, statewide EV registrations from the federal Alternative Fuels Data Center, and the
   City of Boston's payroll jobs count.
3. Documentation: every column of every output file is named in the repo's documentation.

Inputs: everything in data/processed/ and data/final/, data/raw/massdot_mvc_snapshot_block_group.csv
Outputs: qa/99_checks.md
"""
import re

import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
P = config.PROCESSED
results = []  # (group, check, expected, found, passed)


def check(group, name, expected, found, passed):
    results.append((group, name, expected, found, bool(passed)))


# --- 1. Consistency across steps --------------------------------------------------------------------------
bos = gpd.read_file(P / "bg_boston.gpkg")
ids = set(bos["GEOID"])
check("consistency", "Boston block groups (step 1)", "581, 12-digit text IDs", f"{len(ids)}",
      len(ids) == 581 and bos["GEOID"].str.fullmatch(r"\d{12}").all())

per_bg = {"acs_bg.parquet": 1, "buildings_bg.parquet": 1, "ej_bg.parquet": 1, "stations_bg.parquet": 1,
          "reach_bg.parquet": 1, "lodes_bg_year.parquet": 5, "mvc_bg_quarter.parquet": 28,
          "stations_bg_quarter.parquet": 28}
tables = {f: pd.read_parquet(P / f) for f in per_bg}
tables["bg_static.gpkg"] = gpd.read_file(P / "bg_static.gpkg")
per_bg["bg_static.gpkg"] = 1
TEXT_IDS = {"GEOID": str, "ZCTA5": str, "zip": str, "parcels": str}
final = {f.name: pd.read_csv(f, dtype=TEXT_IDS) for f in sorted(config.FINAL.glob("*.csv"))}
panel = final["panel_bg_quarter.csv"]
tables["data/final/panel_bg_quarter.csv"] = panel
per_bg["data/final/panel_bg_quarter.csv"] = 28
tables["data/final/block_groups.csv"] = final["block_groups.csv"]
per_bg["data/final/block_groups.csv"] = 1
for f, per in per_bg.items():
    t = tables[f]
    counts = t["GEOID"].value_counts()
    ok = set(t["GEOID"]) == ids and (counts == per).all()
    check("consistency", f"{f}: same block groups, {per} row(s) each", f"{581 * per:,} rows", f"{len(t):,} rows", ok)

cand = gpd.read_file(P / "candidates.gpkg", layer="sites")
check("consistency", "candidates.gpkg: unique site IDs, all in a Boston block group", f"{len(cand)} unique",
      f"{cand['site_id'].nunique()} unique, {cand['GEOID'].isin(ids).sum()} in Boston",
      cand["site_id"].is_unique and cand["GEOID"].isin(ids).all())
ds = pd.read_parquet(P / "dist_bg_site.parquet")
check("consistency", "dist_bg_site: every block group x every candidate", f"{581 * len(cand):,}", f"{len(ds):,}",
      len(ds) == 581 * len(cand) and not ds.duplicated(["GEOID", "site_id"]).any() and set(ds["site_id"]) == set(cand["site_id"]))
st = gpd.read_file(P / "stations_boston.gpkg")
dt = pd.read_parquet(P / "dist_bg_station.parquet")
n_sites = st["site_id"].nunique()
check("consistency", "dist_bg_station: every block group x every station site", f"{581 * n_sites:,}", f"{len(dt):,}",
      len(dt) == 581 * n_sites and not dt.duplicated(["GEOID", "station_site_id"]).any())

mvc = tables["mvc_bg_quarter.parquet"]
a = mvc.groupby("quarter")["ev_count_adj"].sum()
b = panel.groupby("quarter")["ev_count_adj"].sum()
check("consistency", "Final table EV totals match step 2, every quarter", "equal", f"largest gap {(a - b).abs().max():.6f}",
      np.allclose(a, b))
tot = pd.read_parquet(P / "mvc_boston_quarter_totals.parquet")
tz = tot[tot["fuel"] == "zev"].set_index(tot.loc[tot["fuel"] == "zev", "DATE"].dt.to_period("Q").astype(str))["count_adj"]
check("consistency", "Step 2 city totals match its block-group sums (EVs)", "equal", f"largest gap {(tz - a).abs().max():.6f}",
      np.allclose(tz.sort_index(), a.sort_index()))
zq = pd.read_parquet(P / "mvc_zip_quarter.parquet")
zz = zq[zq["fuel"] == "zev"].groupby("quarter")["bg_adj_in_zip"].sum()
gap = ((zz - a) / a).abs().max()
check("consistency", "ZIP table holds the block-group EV totals (2 block groups have no ZIP area)", "within 1%",
      f"{gap:.2%}", gap < 0.01)
sq = tables["stations_bg_quarter.parquet"]
a = sq.groupby("quarter")["ports_open_to_all"].sum()
b = panel.groupby("quarter")["stn_ports_open_to_all"].sum()
check("consistency", "Final table charger counts match step 6, every quarter", "equal", f"largest gap {(a - b).abs().max()}",
      (a == b).all())
now = tables["stations_bg.parquet"]["ports_open_to_all"].sum()
st_in = st[st["in_boston"] & st["open_to_all"]]["ports_total"].sum()
check("consistency", "Step 6 ports open to all: block-group total = station file", f"{st_in:,}", f"{now:,}", now == st_in)
bs = tables["bg_static.gpkg"].set_index("GEOID")
pl = panel[panel["quarter"] == panel["quarter"].max()].set_index("GEOID")
same = all(np.allclose(bs[c].astype(float), pl.loc[bs.index, c].astype(float), equal_nan=True)
           for c in ["renter_share", "median_income", "pop2020", "jobs_total_avg_2020_2024"])
check("consistency", "bg_static.gpkg fixed features equal the final table's", "equal", "equal" if same else "differ", same)

# The shared tables in data/final/ match the files they are copied from.
def same_table(a, b):
    a, b = a.reset_index(drop=True), pd.DataFrame(b).reset_index(drop=True)
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return False
    num = b.select_dtypes("number").columns
    rest = [c for c in b.columns if c not in num]
    return (np.allclose(a[num].to_numpy(float), b[num].to_numpy(float), rtol=1e-9, equal_nan=True)
            and all(a[c].astype(str).fillna("").replace("nan", "").equals(b[c].astype(str).fillna("").replace("nan", ""))
                    for c in rest if c not in ("date",)))


bsd = bs.reset_index().drop(columns="geometry")
check("consistency", "block_groups.csv = bg_static.gpkg without outlines", "equal", "",
      same_table(final["block_groups.csv"], bsd))
fc = final["candidate_sites.csv"]
check("consistency", "candidate_sites.csv: same sites as candidates.gpkg, located inside Boston's box",
      f"{len(cand)} sites", f"{len(fc)} sites",
      list(fc["site_id"]) == list(cand["site_id"]) and fc["lon"].between(-71.2, -70.9).all() and fc["lat"].between(42.2, 42.45).all())
for name, full in [("distances_bg_site.csv", ds), ("distances_bg_station.csv", dt)]:
    keep = full[full["walk_m_est"] <= config.FINAL_MAX_WALK_M]
    check("consistency", f"{name}: exactly the pairs within a {config.FINAL_MAX_WALK_M:,} m walk", f"{len(keep):,}",
          f"{len(final[name]):,}", same_table(final[name], keep))
check("consistency", "zip_quarter.csv = mvc_zip_quarter.parquet", f"{len(zq):,} rows", f"{len(final['zip_quarter.csv']):,}",
      same_table(final["zip_quarter.csv"], zq))
bz = pd.read_parquet(P / "bg_to_zcta.parquet")
check("consistency", "bg_to_zip.csv = bg_to_zcta.parquet", f"{len(bz):,} rows", f"{len(final['bg_to_zip.csv']):,}",
      same_table(final["bg_to_zip.csv"], bz))
check("consistency", "Final table: rows to model", "11,120 (556 block groups x 20 quarters)",
      f"{panel['include_in_model'].sum():,} ({panel.loc[panel['include_in_model'], 'GEOID'].nunique()} block groups)",
      panel["include_in_model"].sum() == panel.loc[panel["include_in_model"], "GEOID"].nunique() * 20)

# --- 2. Outside benchmarks -------------------------------------------------------------------------------
BENCHMARKS = {
    # U.S. Census Bureau, 2020 Census: City of Boston population.
    "boston_pop_2020": 675_647,
    # U.S. DOE Alternative Fuels Data Center, vehicle registration counts by state (BEV + PHEV, Massachusetts),
    # through the year before each vehicle-census snapshot date. See report log section 3.
    "afdc_ma_plugins": {"2022-01-01": 52_700, "2024-01-01": 117_600, "2025-01-01": 143_300},
    # City of Boston, "Boston's People and Economy" (2025): about 684,000 payroll jobs in Boston in 2024.
    "boston_payroll_jobs_2024": 684_000,
}
pop = int(bos["pop2020"].sum())
check("benchmark", "Population of Boston block groups = 2020 Census count for Boston", f"{BENCHMARKS['boston_pop_2020']:,}",
      f"{pop:,}", pop == BENCHMARKS["boston_pop_2020"])
acs_pop = tables["acs_bg.parquet"]["population"].sum()
r = acs_pop / BENCHMARKS["boston_pop_2020"] - 1
check("benchmark", "Census survey 2020-24 population vs 2020 Census", "within 3%", f"{acs_pop:,.0f} ({r:+.1%})", abs(r) <= 0.03)

raw = pd.read_csv(config.RAW / "massdot_mvc_snapshot_block_group.csv", usecols=["DATE", "FUELCLASS", "COUNT"])
raw["date"] = pd.to_datetime(raw["DATE"]).dt.strftime("%Y-%m-%d")
for d, afdc in BENCHMARKS["afdc_ma_plugins"].items():
    mvc_ma = raw[(raw["date"] == d) & raw["FUELCLASS"].isin(config.EV_FUEL_CLASSES)]["COUNT"].sum()
    r = mvc_ma / afdc
    check("benchmark", f"Massachusetts EVs in the vehicle census, {d}, vs federal registrations (AFDC)",
          "85-100% of AFDC (method differences)", f"{mvc_ma:,} ({r:.0%})", 0.85 <= r <= 1.0)

jobs = tables["lodes_bg_year.parquet"]
j24 = jobs[jobs["year"] == 2024]["jobs_total"].sum()
r = j24 / BENCHMARKS["boston_payroll_jobs_2024"] - 1
check("benchmark", "Boston jobs 2024 (LODES) vs City of Boston payroll jobs", "within 10% (different sources and coverage)",
      f"{j24:,} ({r:+.1%})", abs(r) <= 0.10)

# --- 3. Every column documented ---------------------------------------------------------------------------
docs = "\n".join((config.REPO_ROOT / f).read_text(encoding="utf-8") for f in
                 ["docs/decisions.md", "docs/reference/processed_data_dictionary.md",
                 "docs/reference/columns.md"])
# A column counts as documented when it appears in backticks, e.g. `renter_share`. Names written as patterns
# also count: `*` stands for any text (`*_moe`), {a,b} for a choice (`{ice,hybrid,zev}_count_obs`), and {w} for
# any value (`ports_open_to_all_walk_{w}m`).
tokens = set(re.findall(r"`([A-Za-z0-9_*{},.]+)`", docs))
patterns = []
for t in tokens:
    if any(ch in t for ch in "*{"):
        rx = re.escape(t).replace(r"\*", "[0-9A-Za-z_]*")
        rx = re.sub(r"\\{([A-Za-z0-9_]+(?:,[A-Za-z0-9_]+)+)\\}", lambda m: "(" + m.group(1).replace(",", "|") + ")", rx)
        rx = re.sub(r"\\{[A-Za-z]+\\}", "[0-9A-Za-z_]+", rx)
        patterns.append(re.compile("^" + rx + "$"))


def is_documented(col):
    return col in tokens or any(p.match(col) for p in patterns)


files = sorted(p for p in P.glob("*.parquet")) + sorted(P.glob("*.gpkg")) + sorted(config.FINAL.glob("*.csv"))
for f in files:
    if f.suffix == ".gpkg":
        cols = set()
        for layer in gpd.list_layers(f)["name"]:
            cols |= set(gpd.read_file(f, layer=layer, rows=1).columns)
    elif f.suffix == ".csv":
        cols = set(final[f.name].columns)
    else:
        cols = set(pd.read_parquet(f).columns)
    cols.discard("geometry")
    missing = sorted(c for c in cols if not is_documented(c))
    check("documentation", f"{f.name}: every column named in the docs", f"{len(cols)} columns",
          "all documented" if not missing else "missing: " + ", ".join(missing), not missing)

# Every file in data/processed/ is listed in the processed data dictionary, and every listed file exists, so
# leftover files from older versions of the pipeline (or undocumented new ones) are caught.
listed = set(re.findall(r"^\| `([^`]+\.(?:parquet|gpkg|csv))` \|", (config.REPO_ROOT / "docs/reference/processed_data_dictionary.md")
                        .read_text(encoding="utf-8"), flags=re.M))
on_disk = {p.name for p in P.iterdir() if p.is_file()} | {f"data/final/{n}" for n in final}
extra, absent = sorted(on_disk - listed), sorted(listed - on_disk)
check("documentation", "Files in data/processed and data/final match the list in docs/reference/processed_data_dictionary.md",
      f"{len(listed)} files", "match" if not (extra or absent) else f"not listed: {extra}; listed but missing: {absent}",
      not extra and not absent)

# --- Report ----------------------------------------------------------------------------------------------
n_fail = sum(not r[4] for r in results)
lines = ["# Step 11 QA: final checks across all steps\n",
         f"**{len(results) - n_fail} of {len(results)} checks passed.**\n",
         "| group | check | expected | found | result |", "|---|---|---|---|---|"]
lines += [f"| {g} | {c} | {e} | {f} | {'pass' if ok else '**FAIL**'} |" for g, c, e, f, ok in results]
lines.append("\nBenchmark sources: U.S. Census Bureau, 2020 Census (Boston population); U.S. DOE Alternative Fuels "
             "Data Center, vehicle registration counts by state; City of Boston, \"Boston's People and Economy\" "
             "(2025), payroll jobs in 2024.")
(config.QA / "99_checks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
if n_fail:
    raise SystemExit(f"{n_fail} check(s) failed; see data/processed/qa/99_checks.md")
