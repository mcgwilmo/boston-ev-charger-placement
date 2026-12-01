"""Step 4: jobs in each Boston block group, 2020-2024 (LEHD LODES8 workplace data).

LODES counts jobs at the place of work, by census block (a block group is made of blocks; the first
12 digits of the 15-digit block ID are the block group ID). It covers jobs reported through
state unemployment-insurance records and federal employment, so self-employed people are not counted.

What this step does:
1. Sums jobs from blocks to block groups for each year, in total and for a few industries.
2. Adds every Boston block group for every year, with 0 jobs where LODES has no rows.
3. Computes jobs per km^2 of land.
4. Flags block group-years whose count changed by at least JOBS_SHIFT_MIN jobs and at least
   JOBS_SHIFT_MIN_SHARE of the previous year's count.
   These are mostly large employers changing the address they report, not real moves.
5. Adds each block group's average over 2020-2024, which smooths out those reporting shifts.

Inputs  (data/raw/): lodes8_ma_wac_S000_JT00_{2020..2024}.csv.gz; (data/processed/): bg_boston.gpkg
Outputs (data/processed/): lodes_bg_year.parquet, qa/04_lodes.md
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 4 QA: jobs by block group (LODES8)\n"]

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg")
bos_ids = sorted(bos["GEOID"])
land = bos.set_index("GEOID")["land_km2"]

sector_cols = list(config.LODES_SECTORS)
frames = []
qa.append("| year | blocks in Massachusetts file | Boston blocks with jobs | file created |\n|---|---|---|---|")
for year in config.LODES_YEARS:
    df = pd.read_csv(config.RAW / f"lodes8_ma_wac_S000_JT00_{year}.csv.gz",
                     dtype={"w_geocode": str, "createdate": str},
                     usecols=["w_geocode", "C000", *sector_cols, "createdate"])
    assert (df["w_geocode"].str.len() == 15).all(), f"{year}: block IDs are not 15 digits"
    assert not df["w_geocode"].duplicated().any(), f"{year}: repeated block IDs"
    n_ma = len(df)
    df["GEOID"] = df["w_geocode"].str[:12]
    df = df[df["GEOID"].isin(bos_ids)]
    qa.append(f"| {year} | {n_ma:,} | {len(df):,} | {df['createdate'].iloc[0]} |")
    agg = df.groupby("GEOID")[["C000", *sector_cols]].sum()
    agg = agg.rename(columns={"C000": "jobs_total"})
    # Several LODES columns can map to one of our names (office = finance + professional services).
    agg = agg.rename(columns=config.LODES_SECTORS).T.groupby(level=0).sum().T
    agg["year"] = year
    frames.append(agg.reset_index())

raw = pd.concat(frames, ignore_index=True)
job_cols = ["jobs_total", *dict.fromkeys(config.LODES_SECTORS.values())]

# Every Boston block group in every year; no LODES rows means no reported jobs.
grid = pd.MultiIndex.from_product([bos_ids, config.LODES_YEARS], names=["GEOID", "year"])
out = raw.set_index(["GEOID", "year"])[job_cols].reindex(grid)
out["no_jobs_reported"] = out["jobs_total"].isna()
out[job_cols] = out[job_cols].fillna(0).astype(int)
out = out.reset_index()

out["land_km2"] = out["GEOID"].map(land)
out["job_density_km2"] = (out["jobs_total"] / out["land_km2"]).where(out["land_km2"] > 0)

out = out.sort_values(["GEOID", "year"])
out["jobs_change"] = out.groupby("GEOID")["jobs_total"].diff()
prev = out.groupby("GEOID")["jobs_total"].shift()
out["jobs_reporting_shift"] = ((out["jobs_change"].abs() >= config.JOBS_SHIFT_MIN)
                               & (out["jobs_change"].abs() >= config.JOBS_SHIFT_MIN_SHARE * prev))
avg = out.groupby("GEOID")[job_cols].mean()
for c in job_cols:
    out[c + "_avg_2020_2024"] = out["GEOID"].map(avg[c])
out["job_density_avg_km2"] = (out["jobs_total_avg_2020_2024"] / out["land_km2"]).where(out["land_km2"] > 0)

out.to_parquet(config.PROCESSED / "lodes_bg_year.parquet", index=False)

# --- QA ----------------------------------------------------------------------------------
qa.append(f"\n- Output rows: {len(out):,} ({len(bos_ids)} block groups x {len(config.LODES_YEARS)} years)")
nz = out[out["no_jobs_reported"]]
qa.append(f"- Block group-years with no jobs reported (filled with 0): {len(nz)} "
          f"across {nz['GEOID'].nunique()} block groups")

qa.append("\n## Boston totals by year")
qa.append("| year | " + " | ".join(job_cols) + " |\n|" + "---|" * (len(job_cols) + 1))
tot = out.groupby("year")[job_cols].sum()
for y, r in tot.iterrows():
    qa.append(f"| {y} | " + " | ".join(f"{v:,}" for v in r) + " |")

qa.append("\n## Concentration")
top = out[out.year == config.LODES_YEARS[-1]].nlargest(5, "jobs_total")
qa.append(f"- Largest block groups in {config.LODES_YEARS[-1]}: "
          + "; ".join(f"{g} ({j:,})" for g, j in zip(top["GEOID"], top["jobs_total"])))
share_top = tot.loc[config.LODES_YEARS[-1], "jobs_total"]
qa.append(f"- The single largest block group holds {top['jobs_total'].iloc[0] / share_top:.1%} of Boston jobs")

qa.append(f"\n## Likely reporting shifts (change of at least {config.JOBS_SHIFT_MIN:,} jobs and at least "
          f"{config.JOBS_SHIFT_MIN_SHARE:.0%} of the previous year's jobs)")
sh = out[out["jobs_reporting_shift"]].sort_values("jobs_change")
qa.append("| block group | year | change | jobs that year |\n|---|---|---|---|")
qa += [f"| {r.GEOID} | {r.year} | {int(r.jobs_change):+,} | {r.jobs_total:,} |" for r in sh.itertuples()]
w = out.pivot(index="GEOID", columns="year", values="jobs_total")
corr = np.corrcoef(np.log1p(w[config.LODES_YEARS[0]]), np.log1p(w[config.LODES_YEARS[-1]]))[0, 1]
qa.append(f"\n- Correlation of block-group jobs (log scale) between {config.LODES_YEARS[0]} and "
          f"{config.LODES_YEARS[-1]}: {corr:.3f}. The overall pattern is very stable, so large one-year "
          f"swings are more likely reporting changes than real moves")

(config.QA / "04_lodes.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
