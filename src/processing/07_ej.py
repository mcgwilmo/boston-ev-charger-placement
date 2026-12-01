"""Step 7: environmental justice (EJ) block groups in Boston (MassGIS 2020 Environmental Justice Populations).

Massachusetts defines an EJ block group as one that meets at least one of these criteria:
  - Minority (M): at least 40% of residents are minority, or at least 25% are minority and the town's
    median household income is at most 150% of the state median.
  - Income (I): the block group's median household income is at most 65% of the state median.
  - English isolation (E): at least 25% of households have no adult who speaks English "very well".
The official MassGIS layer uses 2020 block groups and lists only the block groups that qualify, so a Boston
block group missing from it is not EJ.

What this step does:
1. Reads the official layer for Suffolk County (2020 block-group IDs, so no 2010-to-2020 conversion is needed).
2. Marks each Boston block group EJ or not, with one yes/no column per criterion.
3. Flags block groups with too few residents to be judged (the layer lists none under 50 residents).
4. Compares with the older 2010-geography copy in data/raw (massgis_2020_ej_boston.geojson), which is no
   longer used, so the report can say how much the choice of source matters.

Inputs  (data/raw/): massgis_ej2020_suffolk.geojson, massgis_2020_ej_boston.geojson (comparison only);
        (data/processed/): bg_boston.gpkg, acs_bg.parquet, bg2010_to_bg2020.parquet
Outputs (data/processed/): ej_bg.parquet, qa/07_ej.md
"""
import geopandas as gpd
import pandas as pd

import config

config.ensure_dirs()
qa = ["# Step 7 QA: environmental justice block groups (MassGIS 2020)\n"]

bos = gpd.read_file(config.PROCESSED / "bg_boston.gpkg")
bos_ids = sorted(bos["GEOID"])
acs = pd.read_parquet(config.PROCESSED / "acs_bg.parquet").set_index("GEOID")

ej = gpd.read_file(config.RAW / "massgis_ej2020_suffolk.geojson").drop(columns="geometry")
qa.append(f"- Suffolk County EJ block groups in the layer: {len(ej):,} "
          f"(towns: {', '.join(f'{k} {v}' for k, v in ej['MUNICIPALITY'].value_counts().items())})")
assert ej["GEOID"].is_unique, "a block group listed twice (split by a town boundary)"
assert (ej["EJ"] == "Yes").all(), "the layer is expected to list EJ block groups only"
assert ej["EJ_CRITERIA"].str.fullmatch("[MIE]+").all()

odd_town = ej[ej["GEOID"].isin(bos_ids) & (ej["MUNICIPALITY"] != "Boston")]
for r in odd_town.itertuples():
    qa.append(f"- {r.GEOID} is a Boston block group but the layer labels it {r.MUNICIPALITY}; "
              f"its EJ status is used as listed ({r.EJ_CRIT_DESC})")

ej = ej.set_index("GEOID")
out = pd.DataFrame(index=pd.Index(bos_ids, name="GEOID"))
out["is_ej"] = out.index.isin(ej.index)
crit = ej["EJ_CRITERIA"].reindex(out.index)
out["ej_criteria"] = crit.fillna("")
out["ej_minority"] = crit.str.contains("M").fillna(False).astype(bool)
out["ej_income"] = crit.str.contains("I").fillna(False).astype(bool)
out["ej_english_isolation"] = crit.str.contains("E").fillna(False).astype(bool)
out["ej_criteria_count"] = out[["ej_minority", "ej_income", "ej_english_isolation"]].sum(axis=1)
# The layer's own figures, available for EJ block groups only.
out["ej_pct_minority"] = ej["PCT_MINORITY"].reindex(out.index)
out["ej_pct_limited_english_hh"] = ej["LIMENGHHPCT"].reindex(out.index)
out["ej_income_pct_state_median"] = ej["BG_MHHI_PCT_MAHHI"].reindex(out.index)
out["ej_income_from_2019"] = ej["BG_MHHI_IS_2019"].reindex(out.index).eq(1)

# Block groups with almost no residents (parks, the harbor islands, the airport, campuses) cannot be judged.
out["population_acs"] = acs["population"].reindex(out.index)
out["ej_too_few_residents"] = ~out["is_ej"] & (out["population_acs"] < 50)
out["ej_source"] = "MassGIS 2020 EJ Populations (2020 block groups)"
out = out.reset_index()
out.to_parquet(config.PROCESSED / "ej_bg.parquet", index=False)

# --- QA ------------------------------------------------------------------------------------------
n = len(out)
qa.append(f"\n## Boston ({n} block groups)")
qa.append(f"- EJ: {out['is_ej'].sum()} ({out['is_ej'].mean():.0%}); not EJ: {(~out['is_ej']).sum()}, "
          f"of which {out['ej_too_few_residents'].sum()} have fewer than 50 residents and cannot be judged")
pop = out["population_acs"]
qa.append(f"- Share of Boston residents living in EJ block groups: {pop[out['is_ej']].sum() / pop.sum():.0%}")
land = bos.set_index("GEOID")["land_km2"].reindex(out["GEOID"]).to_numpy()
qa.append(f"- Share of Boston land in EJ block groups: {land[out['is_ej']].sum() / land.sum():.0%}")
qa.append("\n| criteria met | block groups |\n|---|---|")
for k, v in out.loc[out["is_ej"], "ej_criteria"].value_counts().items():
    qa.append(f"| {k} | {v} |")
qa.append(f"\n- Minority: {out['ej_minority'].sum()}; income: {out['ej_income'].sum()}; "
          f"English isolation: {out['ej_english_isolation'].sum()}")
qa.append(f"- EJ block groups whose income figure is from the 2019 survey (2020 value missing): {out['ej_income_from_2019'].sum()}")

# Threshold check: the layer's income criterion should match income at most 65% of the state median.
inc = out[out["is_ej"] & out["ej_income_pct_state_median"].notna()]
bad = inc[(inc["ej_income_pct_state_median"] <= 65.5) != inc["ej_income"]]
qa.append(f"- Income criterion vs income at most 65% of the state median: {len(inc) - len(bad)} of {len(inc)} agree")

# Comparison with the older 2010-geography copy, converted to 2020 block groups by land area.
old = gpd.read_file(config.RAW / "massgis_2020_ej_boston.geojson")
cw = pd.read_parquet(config.PROCESSED / "bg2010_to_bg2020.parquet")
cw = cw[cw["GEOID20"].isin(bos_ids)].copy()
cw["ej10"] = cw["GEOID10"].isin(old["GEOID10"])
share = (cw["w_20_from_10"] * cw["ej10"]).groupby(cw["GEOID20"]).sum() / cw.groupby("GEOID20")["w_20_from_10"].sum()
old_ej = (share.reindex(out["GEOID"]).fillna(0) >= 0.5).to_numpy()
ct = pd.crosstab(pd.Series(old_ej, name="older copy EJ"), pd.Series(out["is_ej"].to_numpy(), name="official EJ"))
qa.append("\n## Comparison with the older 2010-geography copy (not used)")
qa.append(f"- Older copy: {len(old)} EJ block groups in 2010 geography; converted to 2020 block groups by land area "
          f"(EJ if at least half the land was EJ)")
qa.append(f"- Agree on {int((old_ej == out['is_ej'].to_numpy()).sum())} of {n}; EJ only in the official layer: "
          f"{int(ct.loc[False, True])}; EJ only in the older copy: {int(ct.loc[True, False])}")

(config.QA / "07_ej.md").write_text("\n".join(qa) + "\n", encoding="utf-8")
print("\n".join(qa))
