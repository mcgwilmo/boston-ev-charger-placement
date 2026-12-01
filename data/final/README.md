# The final table: `panel_bg_quarter.csv`

One row per Boston neighborhood (2020 Census block group) per quarter, from 2020Q1 to 2026Q4:
581 block groups × 28 quarters = 16,268 rows. Each row holds the number of electric vehicles (EVs) registered
there that quarter, what might explain it (housing, income, jobs, nearby chargers and so on), and the EV count
one quarter and one year later for a model to predict.

It is made by `src/processing/run_all.py` (step 10, `10_panel.py`) from the raw files in `data/raw/`. The
column table at the bottom is written by that script from `src/processing/panel_columns.py`, so it always
matches the file. Decisions behind the table are explained in `docs/data_dictionary_and_decisions.md`
(decision D19 and the steps before it).

## Loading it

The block-group ID (`GEOID`) looks like a number but must be read as text, or its leading digits may be
changed (and it will not match other files).

```python
import pandas as pd
df = pd.read_csv("data/final/panel_bg_quarter.csv", dtype={"GEOID": str})
```

```r
df <- readr::read_csv("data/final/panel_bg_quarter.csv", col_types = readr::cols(GEOID = "c"))
```

In Excel, open it with Data > From Text/CSV and set `GEOID` to Text; double-clicking the file turns the IDs
into numbers in scientific notation. True/false columns are written as `True` and `False`; blank cells are
missing values.

## Using it for the EV forecast

1. **Rows.** Keep `include_in_model == True` (11,120 rows: 556 block groups × 2020Q1–2024Q4). The other 25
   block groups have very few residents, only dorms, or fleets registered there (such as Logan Airport);
   `model_exclusion_reason` says which. Quarters after 2024Q4 are left out because the state stopped placing
   newly registered vehicles in block groups, so block-group counts from 2025 on are our estimates.
2. **What to predict.** Pick a horizon: `target_ev_count_next4q` (one year ahead) or `target_ev_count_next1q`
   (one quarter ahead), or the growth versions `target_ev_change_next*q`. Keep only rows where the matching
   `target_usable_next*q` is True.
3. **Training and testing.** Train on earlier years and test on later ones, by the quarter being predicted
   (`target_quarter_next*q`): test on 2023 training on targets in 2020–22, then test on 2024 training on
   targets in 2020–23. Do not split rows at random: the same block group appears in every quarter, and the
   model would be tested on years it has seen.
4. **Predictors.** Use columns whose role below is `feature`. Never use `target` columns as predictors. Columns
   marked `alt` are other versions of a feature (for example the uncorrected EV count): use one version at a
   time, as a sensitivity check. `flag` and `info` columns choose or describe rows and are not predictors.
5. **Forecasting 2025–26 and checking it.** Train on 2020–24 and forecast forward. Block-group counts for
   2025–26 are estimates, so check the forecast against ZIP-code totals instead
   (`data/processed/mvc_zip_quarter.parquet`; compare each ZIP's change since 2020–24, not its raw count,
   because postal ZIP codes and Census ZIP areas do not line up exactly).

## For the charger optimization

This table is for forecasting EVs. The optimization also needs today's chargers, candidate sites and walking
distances, which are in `data/processed/bg_static.gpkg` (one row per block group, with map outlines),
`dist_bg_site.parquet` and `dist_bg_station.parquet` (made by `run_all.py`). Today's chargers are deliberately
not in this table: a 2021 row must only contain what existed in 2021, or a model would learn from the future.

## Caveats

- **EV counts after 2024 are estimates** at the block-group level (see above). ZIP-code and citywide totals stay
  reliable through 2026.
- **"EV" includes plug-in hybrids**, which the state data cannot separate from battery EVs (about 37% of
  plug-ins in Massachusetts).
- **Charger history is a lower bound.** It is rebuilt from today's station list, so stations that closed are
  missing, and many stations' listed opening date is the day they were added to the list (2021-01-27), so
  counts up to 2021Q1 are too low (`before_main_listing_batch`).
- **Jobs stop at 2024** (the latest published year); 2025–26 repeat 2024 (`jobs_carried_forward`). Large
  employers sometimes change the address they report, so prefer the 2020–24 averages.
- **Survey values are fixed.** Income, renting, housing type and car ownership come from the 2020–24 Census
  survey as a single estimate, the same in every quarter, with sizable margins of error (margins are in
  `data/processed/acs_bg.parquet`). Buildings come from a single February 2020 inventory.
- **Home charging is not measured.** Housing type and renting are only rough signs of whether residents can
  charge at home.

## Updating the file

`run_all.py` rewrites this file and the column table. Commit it again only when its contents change: each
committed version adds about 10 MB to the repository's history. When adding or renaming a column in
`10_panel.py`, add its definition to `src/processing/panel_columns.py`; step 10 stops with an error otherwise.

## Columns

Role: `key` identifies the row; `feature` can be used to predict; `target` is what to predict (never a
predictor); `alt` is another version of a feature, for sensitivity checks; `flag` selects rows or block groups;
`info` describes the data. "Changes" says whether the value differs between quarters of the same block group.
"Blank in model rows" counts missing values among the 11,120 `include_in_model` rows.

<!-- columns:start -->
| column | meaning | units | from step | changes | role | blank in model rows |
|---|---|---|---|---|---|---|
| `GEOID` | 2020 Census block group ID (12 digits: state 25, county 025, tract, block group). Read as text. |  | 1 | fixed | key | 0 |
| `quarter` | Quarter of the row, e.g. 2020Q1. |  | 2 | every quarter | key | 0 |
| `quarter_start` | First day of the quarter (the vehicle census counts vehicles on this date). | date | 2 | every quarter | key | 0 |
| `year` | Calendar year of the quarter. |  | 10 | every quarter | key | 0 |
| `quarter_index` | Quarters since 2020Q1 (0 = 2020Q1, 27 = 2026Q4); handy for trends. | quarters | 10 | every quarter | feature | 0 |
| `ev_count_adj` | EVs (battery electric plus plug-in hybrid) registered in the block group, corrected for vehicles the state did not place in a block group (ZIP-based correction). The main EV measure. After 2024Q4 it is an estimate (see caveats). | vehicles | 2 | every quarter | feature | 0 |
| `ev_count_obs` | EVs the state placed in this block group, with no correction. Undercounts from 2022, badly after 2024. | vehicles | 2 | every quarter | alt | 0 |
| `ev_count_adj_city` | EVs corrected with a single citywide factor instead of ZIP by ZIP (first version; spreads airport rental fleets onto homes in 2022-24). | vehicles | 2 | every quarter | alt | 0 |
| `total_vehicles_adj` | All registered vehicles (gas, hybrid and EV), corrected the same way as ev_count_adj. | vehicles | 2 | every quarter | feature | 0 |
| `total_vehicles_obs` | All registered vehicles the state placed in this block group, no correction. | vehicles | 2 | every quarter | alt | 0 |
| `ev_share_adj` | ev_count_adj / total_vehicles_adj. Blank when the block group has no vehicles. | share 0-1 | 2 | every quarter | feature | 0 |
| `ev_share` | ev_count_obs / total_vehicles_obs (uncorrected). Biased low after 2024, because EVs lost their block group faster than other cars. | share 0-1 | 2 | every quarter | alt | 0 |
| `ev_imputed_share` | Share of ev_count_adj that comes from the correction rather than from vehicles the state placed here: 1 - ev_count_obs / ev_count_adj. Blank when there are no EVs. | share 0-1 | 2 | every quarter | info | 1,795 |
| `ev_daily_miles_obs` | Total estimated miles driven per day by all the EVs the state placed here (a total, not per vehicle; about 30 miles per EV). | miles per day | 2 | every quarter | feature | 0 |
| `geocode_stable` | True for 2020Q1-2024Q4, when the state placed nearly all vehicles in a block group. Block-group counts after that are estimates. |  | 2 | every quarter | flag | 0 |
| `fleet_flag` | True for block groups with at least 100 EVs, or a jump of 50 EVs in one quarter, in 2020-24: likely fleets registered at a business address. |  | 2 | fixed | flag | 0 |
| `stn_n_sites` | Charging sites inside the block group open at the start of the quarter (records within 25 m count as one site). | sites | 6 | every quarter | feature | 0 |
| `stn_ports_total` | Charging ports inside the block group open at the start of the quarter, including ones most drivers cannot use. | ports | 6 | every quarter | feature | 0 |
| `stn_ports_open_to_all` | Ports open at the start of the quarter that any driver can use (leaves out Tesla-only, residents-only, fleet and approval-only stations). | ports | 6 | every quarter | feature | 0 |
| `stn_ports_dc_open_to_all` | Of those, fast-charging (DC) ports. | ports | 6 | every quarter | feature | 0 |
| `stn_power_kw_open_to_all` | Total charging power of the ports open to all. | kW | 6 | every quarter | feature | 0 |
| `before_main_listing_batch` | True for quarters up to 2021Q1. Many stations were added to the federal list on 2021-01-27, so charger counts before then are too low. |  | 6 | every quarter | flag | 0 |
| `jobs_year` | Year of the jobs data used for this row (2025 and 2026 rows use 2024, the latest published). | year | 4 | every year | info | 0 |
| `jobs_carried_forward` | True when the jobs columns repeat 2024 because later years are not published yet. |  | 4 | every year | flag | 0 |
| `jobs_total` | Jobs located in the block group (all workplaces; self-employed not counted). | jobs | 4 | every year | feature | 0 |
| `jobs_retail` | Retail jobs. | jobs | 4 | every year | feature | 0 |
| `jobs_food_lodging` | Restaurant, bar and hotel jobs. | jobs | 4 | every year | feature | 0 |
| `jobs_office` | Finance, insurance and professional-services jobs (typical office work). | jobs | 4 | every year | feature | 0 |
| `jobs_health` | Health care and social assistance jobs. | jobs | 4 | every year | feature | 0 |
| `jobs_education` | Education jobs. | jobs | 4 | every year | feature | 0 |
| `job_density_km2` | jobs_total / land area. Blank for the water-only block group. | jobs per km2 | 4 | every year | feature | 0 |
| `jobs_reporting_shift` | True when jobs jumped or fell by at least 3,000 and 25% in one year, which is usually an employer changing the address it reports, not a real move. Prefer the 2020-24 averages. |  | 4 | every year | flag | 0 |
| `land_km2` | Land area (water excluded). | km2 | 1 | fixed | feature | 0 |
| `water_only` | True for the one block group with no land (harbor water). |  | 1 | fixed | flag | 0 |
| `pop2020` | Residents counted in the 2020 Census. | people | 1 | fixed | feature | 0 |
| `homes2020` | Homes (housing units) counted in the 2020 Census. | homes | 1 | fixed | feature | 0 |
| `population` | Residents, 2020-24 Census survey (American Community Survey) estimate. | people | 3 | fixed | feature | 0 |
| `households` | Occupied homes (households), 2020-24 survey. | households | 3 | fixed | feature | 0 |
| `housing_units` | All homes, occupied or not, 2020-24 survey. | homes | 3 | fixed | feature | 0 |
| `pop_density_km2` | population / land area. Blank for the water-only block group. | people per km2 | 3 | fixed | feature | 0 |
| `renter_share` | Share of households that rent. Blank where there are no households. | share 0-1 | 3 | fixed | feature | 0 |
| `single_unit_share` | Share of homes in one-unit buildings (detached and row houses): a rough sign of driveway or garage access for home charging. Blank where there are no homes. | share 0-1 | 3 | fixed | feature | 0 |
| `small_multiunit_share` | Share of homes in buildings with 2-9 units. | share 0-1 | 3 | fixed | feature | 0 |
| `large_multiunit_share` | Share of homes in buildings with 10 or more units. | share 0-1 | 3 | fixed | feature | 0 |
| `no_vehicle_share` | Share of households with no car. | share 0-1 | 3 | fixed | feature | 0 |
| `median_income` | Median household income. Where the survey withheld it, filled from the census tract or neighboring block groups (see income_source); capped at 250,001. | dollars per year | 3 | fixed | feature | 0 |
| `income_source` | Where median_income comes from: block_group (own estimate), tract, neighbors, or none_no_households. |  | 3 | fixed | info | 0 |
| `income_imputed` | True when median_income was filled from the tract or neighbors. |  | 3 | fixed | flag | 0 |
| `income_topcoded` | True when median_income is at the survey's cap (250,000 or more). |  | 3 | fixed | flag | 0 |
| `income_cv` | Uncertainty of the block group's own income estimate (standard error / estimate; above 0.30 means use with caution). Blank where income was filled or capped. | ratio | 3 | fixed | info | 2,040 |
| `zero_population` | True when the survey finds no residents. |  | 3 | fixed | flag | 0 |
| `group_quarters_only` | True when residents live only in dorms, nursing homes or similar, with no households. |  | 3 | fixed | flag | 0 |
| `n_properties` | Properties listed in the February 2020 buildings inventory. Can be fractional where a property was split across block groups. | properties | 5 | fixed | feature | 0 |
| `n_residential` | Residential properties. | properties | 5 | fixed | feature | 0 |
| `n_commercial` | Commercial properties. | properties | 5 | fixed | feature | 0 |
| `n_industrial` | Industrial properties. | properties | 5 | fixed | feature | 0 |
| `n_public` | Properties the inventory classes as public or institutional. | properties | 5 | fixed | feature | 0 |
| `n_public_housing` | Boston Housing Authority properties. | properties | 5 | fixed | feature | 0 |
| `n_parking_garages` | Parking garages. | garages | 5 | fixed | feature | 0 |
| `floor_area_commercial_sqft` | Floor area of commercial and industrial buildings. | sq ft | 5 | fixed | feature | 0 |
| `floor_area_office_sqft` | Floor area of office buildings. | sq ft | 5 | fixed | feature | 0 |
| `floor_area_retail_food_sqft` | Floor area of shops, restaurants and supermarkets. | sq ft | 5 | fixed | feature | 0 |
| `floor_area_commercial_sqft_per_km2` | floor_area_commercial_sqft / land area. Blank for the water-only block group. | sq ft per km2 | 5 | fixed | feature | 0 |
| `n_commercial_per_km2` | n_commercial / land area. Blank for the water-only block group. | properties per km2 | 5 | fixed | feature | 0 |
| `owner_occupied_share` | Share of residential properties where the owner lives (0 where the inventory has no homes). renter_share is the better measure of home ownership. | share 0-1 | 5 | fixed | feature | 0 |
| `is_ej` | True if the state lists the block group as an environmental justice population (2020). |  | 7 | fixed | feature | 0 |
| `ej_criteria` | Criteria met: M = minority, I = income, E = English isolation (e.g. MI). Blank when not EJ. |  | 7 | fixed | info | 1,980 |
| `ej_minority` | Meets the minority criterion. |  | 7 | fixed | feature | 0 |
| `ej_income` | Meets the income criterion (median income at most 65% of the state's). A stricter EJ definition. |  | 7 | fixed | feature | 0 |
| `ej_english_isolation` | Meets the English-isolation criterion. |  | 7 | fixed | feature | 0 |
| `ej_criteria_count` | Number of criteria met (0-3). | count | 7 | fixed | feature | 0 |
| `ej_too_few_residents` | True for non-EJ block groups with fewer than 50 residents, which the state does not judge. |  | 7 | fixed | flag | 0 |
| `jobs_total_avg_2020_2024` | Average of jobs_total over 2020-24. Recommended over the yearly value, because it smooths employers' address changes. | jobs | 4 | fixed | feature | 0 |
| `jobs_retail_avg_2020_2024` | Average retail jobs, 2020-24. | jobs | 4 | fixed | feature | 0 |
| `jobs_food_lodging_avg_2020_2024` | Average restaurant, bar and hotel jobs, 2020-24. | jobs | 4 | fixed | feature | 0 |
| `jobs_office_avg_2020_2024` | Average office jobs, 2020-24. | jobs | 4 | fixed | feature | 0 |
| `jobs_health_avg_2020_2024` | Average health care jobs, 2020-24. | jobs | 4 | fixed | feature | 0 |
| `jobs_education_avg_2020_2024` | Average education jobs, 2020-24. | jobs | 4 | fixed | feature | 0 |
| `job_density_avg_km2` | jobs_total_avg_2020_2024 / land area. Blank for the water-only block group. | jobs per km2 | 4 | fixed | feature | 0 |
| `max_vehicles_per_household` | Most vehicles per household in any quarter of 2020-24 (typical: about 1). Above 10 means a rental or business fleet. Blank where there are no households. | vehicles per household | 10 | fixed | info | 0 |
| `model_exclusion_reason` | Why the block group is left out of the block-group model; blank when it is used. |  | 10 | fixed | info | 11,120 |
| `model_block_group` | True for the 556 block groups the block-group model should use. |  | 10 | fixed | flag | 0 |
| `ev_count_adj_lag1q` | ev_count_adj one quarter earlier. Blank in 2020Q1. | vehicles | 10 | every quarter | feature | 556 |
| `ev_count_adj_lag4q` | ev_count_adj four quarters (one year) earlier. Blank in 2020. | vehicles | 10 | every quarter | feature | 2,224 |
| `ev_share_adj_lag4q` | ev_share_adj four quarters earlier. Blank in 2020. | share 0-1 | 10 | every quarter | feature | 2,224 |
| `target_ev_count_next1q` | ev_count_adj one quarter later: a value to predict. Blank in 2026Q4. | vehicles | 10 | every quarter | target | 0 |
| `target_quarter_next1q` | The quarter that target_ev_count_next1q refers to. |  | 10 | every quarter | info | 0 |
| `target_ev_change_next1q` | target_ev_count_next1q - ev_count_adj: growth over the next quarter, an alternative value to predict. | vehicles | 10 | every quarter | target | 0 |
| `target_usable_next1q` | True when the one-quarter-ahead target falls in 2020-24 (later block-group counts are estimates, so do not train or test on them). |  | 10 | every quarter | flag | 0 |
| `target_ev_count_next4q` | ev_count_adj four quarters (one year) later: a value to predict. Blank in 2026. | vehicles | 10 | every quarter | target | 0 |
| `target_quarter_next4q` | The quarter that target_ev_count_next4q refers to. |  | 10 | every quarter | info | 0 |
| `target_ev_change_next4q` | target_ev_count_next4q - ev_count_adj: growth over the next year. | vehicles | 10 | every quarter | target | 0 |
| `target_usable_next4q` | True when the one-year-ahead target falls in 2020-24. |  | 10 | every quarter | flag | 0 |
| `include_in_model` | True for rows to use in block-group modeling: a model block group and a quarter in 2020-24 (11,120 rows). Combine with target_usable_next1q or _next4q. |  | 10 | every quarter | flag | 0 |
<!-- columns:end -->
