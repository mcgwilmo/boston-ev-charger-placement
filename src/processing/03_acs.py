"""Step 3: American Community Survey (ACS) 2024 5-year neighborhood characteristics.

Builds one row per Boston block group with population, income, renting, housing type and car
ownership, plus how uncertain each value is.

What the ACS values are:
- Each value is a survey estimate pooled over 2020-2024. It is one number per block group, not a
  yearly series, so it is used as a fixed (time-invariant) characteristic in the quarterly table.
- Each estimate "_E" has a margin of error "_M": the true value is within estimate +/- margin with
  90% confidence. Block-group samples are small, so margins are often large.
- Large negative numbers are Census codes, not data (for example -666666666 = "too few survey
  responses to compute"). They are turned into missing values here.
- Median income is capped by the Census Bureau: 250,001 means "250,000 or more".

Filling missing median income, in order:
1. the block group's own value;
2. the value for its census tract (a larger area holding a few block groups);
3. the household-weighted average of the neighboring block groups that touch it.
Block groups with no households keep a missing income. `income_source` records which rule was used.

Inputs  (data/raw/): acs_2024_suffolk_block_groups.json, acs_2024_suffolk_block_groups_moe.json,
                     acs_2024_suffolk_tracts_income.json; (data/processed/): bg_boston.gpkg
Outputs (data/processed/): acs_bg.parquet, qa/03_acs.md
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 3 QA: ACS 2024 5-year neighborhood characteristics\n"]

# Census codes that appear in place of an estimate or a margin of error. Every one is a negative
# number, so "negative = code" is the rule. Margin code -555555555 means the estimate is fixed by
# the Census Bureau (no sampling error), so that margin becomes 0; the other codes become missing.
MOE_ZERO_CODE = -555555555
INCOME_TOP_CODE = 250001


def load_acs(name: str, geo_cols: list[str]) -> pd.DataFrame:
    rows = json.loads((config.RAW / name).read_text(encoding="utf-8-sig"))
    df = pd.DataFrame(rows[1:], columns=rows[0])
    df["GEOID"] = df[geo_cols].apply("".join, axis=1)
    return df


bg_cols = ["state", "county", "tract", "block group"]
est = load_acs("acs_2024_suffolk_block_groups.json", bg_cols)
moe = load_acs("acs_2024_suffolk_block_groups_moe.json", bg_cols)
tract = load_acs("acs_2024_suffolk_tracts_income.json", ["state", "county", "tract"])
qa.append(f"- Suffolk County block groups in the extract: {len(est)}; tracts: {len(tract)}")

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg")
bos_ids = set(bos["GEOID"])
est = est[est["GEOID"].isin(bos_ids)].set_index("GEOID").sort_index()
moe = moe[moe["GEOID"].isin(bos_ids)].set_index("GEOID").reindex(est.index)
missing = bos_ids - set(est.index)
assert not missing, f"Boston block groups missing from the ACS extract: {sorted(missing)}"
qa.append(f"- Boston block groups: {len(est)} (all {len(bos_ids)} from step 1 are present)")

e_cols = [c for c in est.columns if c.startswith("B") and c.endswith("E")]
m_cols = [c for c in moe.columns if c.startswith("B") and c.endswith("M")]
E = est[e_cols].astype(float)
M = moe[m_cols].astype(float)
M.columns = [c[:-1] + "E" for c in M.columns]  # align margin columns with estimate columns

qa.append("\n## Census codes turned into missing values")
for name, df in (("estimates", E), ("margins of error", M)):
    codes = df[df < 0].stack().value_counts()
    if codes.empty:
        qa.append(f"- {name}: none")
    for code, n in codes.items():
        cols = sorted(df.columns[(df == code).any()])
        qa.append(f"- {name}: {int(code)} appears {n} times (in {', '.join(cols)})")
M = M.mask(M == MOE_ZERO_CODE, 0.0)
E = E.mask(E < 0)
M = M.mask(M < 0)


def share(num_cols: list[str], den_col: str) -> tuple[pd.Series, pd.Series]:
    """Share = sum(num) / den, and its margin of error using the Census Bureau's formula for
    a proportion (ACS General Handbook, ch. 8). Missing when the denominator is 0."""
    num = E[num_cols].sum(axis=1, min_count=len(num_cols))
    num_moe = np.sqrt((M[num_cols] ** 2).sum(axis=1, min_count=len(num_cols)))
    den, den_moe = E[den_col], M[den_col]
    p = (num / den).where(den > 0)
    inside = num_moe**2 - p**2 * den_moe**2
    # If the term under the root is negative, the handbook says to use the ratio formula (+) instead.
    inside = inside.where(inside >= 0, num_moe**2 + p**2 * den_moe**2)
    return p, np.sqrt(inside) / den.where(den > 0)


out = pd.DataFrame(index=E.index)
out["population"] = E["B01003_001E"]
out["population_moe"] = M["B01003_001E"]
out["households"] = E["B25003_001E"]  # occupied housing units = households
out["housing_units"] = E["B25024_001E"]

land = bos.set_index("GEOID")["land_km2"].reindex(out.index)
out["land_km2"] = land
out["pop_density_km2"] = (out["population"] / land).where(land > 0)

# Housing structure (table B25024): _002 one-unit detached, _003 one-unit attached (row houses,
# townhouses), _004 two units, _005 3-4, _006 5-9, _007 10-19, _008 20-49, _009 50 or more,
# _010 mobile home, _011 boat/RV/van.
shares = {
    "renter_share": (["B25003_003E"], "B25003_001E"),
    "single_unit_share": (["B25024_002E", "B25024_003E"], "B25024_001E"),
    "small_multiunit_share": (["B25024_004E", "B25024_005E", "B25024_006E"], "B25024_001E"),
    "large_multiunit_share": (["B25024_007E", "B25024_008E", "B25024_009E"], "B25024_001E"),
    "no_vehicle_share": (["B25044_003E", "B25044_010E"], "B25044_001E"),
}
for name, (num, den) in shares.items():
    out[name], out[name + "_moe"] = share(num, den)

# --- Median household income -------------------------------------------------------------
inc_bg = E["B19013_001E"]
inc_bg_moe = M["B19013_001E"]
tract["B19013_001E"] = pd.to_numeric(tract["B19013_001E"])
tract_inc = tract.set_index("GEOID")["B19013_001E"].where(lambda s: s > 0)
inc_tract = pd.Series(out.index.str[:11], index=out.index).map(tract_inc)

has_hh = out["households"] > 0
income = inc_bg.copy()
source = pd.Series(np.where(inc_bg.notna(), "block_group", None), index=out.index, dtype=object)
use_tract = income.isna() & has_hh & inc_tract.notna()
income[use_tract] = inc_tract[use_tract]
source[use_tract] = "tract"

# Neighbors: block groups whose boundaries touch (a 1 m buffer absorbs tiny gaps in the boundary file).
geo = bos.set_index("GEOID").reindex(out.index).to_crs(config.CRS_METRIC)
need = income.isna() & has_hh
for gid in income.index[need]:
    touching = geo.index[geo.intersects(geo.loc[gid, "geometry"].buffer(1)) & (geo.index != gid)]
    nb = pd.DataFrame({"inc": income.reindex(touching), "hh": out["households"].reindex(touching)}).dropna()
    nb = nb[(nb["hh"] > 0) & source.reindex(nb.index).isin(["block_group", "tract"])]
    if len(nb):
        income[gid] = np.average(nb["inc"], weights=nb["hh"])
        source[gid] = "neighbors"
source[income.isna() & ~has_hh] = "none_no_households"
source[income.isna() & has_hh] = "none"

out["median_income"] = income
out["median_income_moe"] = inc_bg_moe.where(source == "block_group")
out["income_source"] = source
out["income_imputed"] = source.isin(["tract", "neighbors"])
out["income_topcoded"] = income >= INCOME_TOP_CODE
out["income_cv"] = (out["median_income_moe"] / 1.645) / out["median_income"]

# --- Flags -------------------------------------------------------------------------------
out["zero_population"] = out["population"].fillna(0) == 0
# People but no households: everyone lives in group quarters (dorms, prisons, nursing homes).
out["group_quarters_only"] = (out["population"] > 0) & (out["households"].fillna(0) == 0)
out["acs_period"] = "2020-2024"

out = out.reset_index()
out.to_parquet(config.PROCESSED / "acs_bg.parquet", index=False)

# --- QA ----------------------------------------------------------------------------------
qa.append("\n## Block groups with no residents or no households")
qa.append(f"- No population: {out['zero_population'].sum()} "
          f"(e.g. parks, the airport, industrial land). Their shares and income are missing.")
qa.append(f"- People but no households (group quarters only, e.g. dorms or prisons): "
          f"{out['group_quarters_only'].sum()} ({', '.join(out.loc[out.group_quarters_only, 'GEOID'])})")

qa.append("\n## Median household income")
vc = out["income_source"].value_counts()
qa.append("| source | block groups |\n|---|---|")
qa += [f"| {k} | {v} |" for k, v in vc.items()]
qa.append(f"\n- Capped at {INCOME_TOP_CODE:,} (\"250,000 or more\"): {out['income_topcoded'].sum()} block groups")
cv = out["income_cv"].dropna()
qa.append(f"- Uncertainty of block-group income (coefficient of variation = standard error / estimate): "
          f"median {cv.median():.2f}; {int((cv > 0.3).sum())} of {len(cv)} above 0.30, a common cutoff "
          f"for 'use with caution'")
both = inc_bg.notna() & inc_tract.notna()
corr = np.corrcoef(np.log(inc_bg[both]), np.log(inc_tract[both]))[0, 1]
qa.append(f"- Where both exist, block-group and tract income correlate at {corr:.2f} (log scale), "
          f"which supports using the tract value as a fill-in")

qa.append("\n## Derived values (Boston block groups with households)")
qa.append("| value | median | 10th pct | 90th pct | median margin of error | missing |\n|---|---|---|---|---|---|")
hh = out[out["households"] > 0]
for name in ["pop_density_km2", *shares, "median_income"]:
    s = hh[name]
    m = hh.get(name + "_moe", pd.Series(dtype=float))
    qa.append(f"| {name} | {s.median():.3g} | {s.quantile(.1):.3g} | {s.quantile(.9):.3g} | "
              f"{m.median():.3g} | {int(s.isna().sum())} |")

qa.append("\n## Checks")
for name in shares:
    s = out[name].dropna()
    assert ((s >= 0) & (s <= 1)).all(), f"{name} outside 0-1"
qa.append("- All shares are between 0 and 1")
tot_pop = out["population"].sum()
qa.append(f"- Boston population (sum of block groups): {tot_pop:,.0f}. For comparison, the 2020 Census "
          f"counted 675,647 people in Boston. Block groups are assigned to Boston by the 50%-of-area rule "
          f"and the survey covers 2020-2024, so a small difference is expected")
qa.append(f"- Block groups with income from their own estimate but no margin of error: "
          f"{int((out.income_source.eq('block_group') & out.median_income_moe.isna()).sum())} "
          f"(the Census Bureau gives no margin when the median is in the open-ended top income bracket)")

(config.QA / "03_acs.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
