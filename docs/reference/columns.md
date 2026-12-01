# Columns of the shared tables

Every column of every table in `data/final/`. You only need this to look a column up; the step guides
(`docs/step1_forecast.md` and so on) name the columns each step uses. Read ID columns (`GEOID`, `ZCTA5`, `zip`,
`parcels`) as text. All distances are measured from each block group's demand point, the population-weighted
center of its 2020 Census blocks (where its residents live).

## `panel_bg_quarter.csv`: one row per block group per quarter (step 1)

Role: `key` identifies the row; `feature` can be used to predict; `target` is what to predict (never a
predictor); `alt` is another version of a feature, for sensitivity checks; `flag` selects rows or block groups;
`info` describes the data. "Changes" says whether the value differs between quarters of the same block group.
"Blank in model rows" counts missing values among the 11,120 `include_in_model` rows. This table is written by
step 10 from `src/processing/panel_columns.py`, so it always matches the file.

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

## `zip_quarter.csv`: one row per ZIP code, quarter and fuel type

| column | meaning | units |
|---|---|---|
| `zip` | ZIP code (text) | |
| `date`, `quarter` | First day of the quarter, and the quarter (e.g. 2024Q4) | |
| `fuel` | `zev` = EVs (battery and plug-in hybrid), `hybrid` = conventional hybrids, `ice` = gas and diesel | |
| `zip_count` | Boston vehicles registered with that ZIP code (vehicles with no ZIP spread proportionally): the real total | vehicles |
| `bg_located_in_zip` | Vehicles the state placed in Boston block groups, split by area into ZIP areas | vehicles |
| `bg_adj_in_zip` | The same for the corrected counts (`ev_count_adj`) | vehicles |
| `zip_factor` | The ZIP's correction factor: how much its count grew relative to its located vehicles, compared with 2020–24 | ratio |
| `zip_has_own_baseline` | False for small ZIPs, which use the pooled factor of all other ZIPs | |
| `fleet_zip` | True for 02128 (East Boston and Logan Airport), whose rental fleets are kept out of homes | |
| `geocode_stable` | True through 2024Q4, when block-group counts are reliable | |

## `bg_to_zip.csv`: which block groups lie in which ZIP area

One row per overlapping block group and ZIP area: `GEOID`, `ZCTA5` (5-digit Census ZIP area, which
approximates a postal ZIP code) and `w_bg_in_zip` (share of the block group's area in that ZIP area; sums to 1
per block group). 2 of the 581 block groups overlap no ZIP area and are missing.

## `block_groups.csv`: one row per block group (581)

Everything about a block group that does not change over time, for the demand and optimization steps. The map
version with outlines is `data/processed/bg_static.gpkg` (made by `run_all.py`).

- **Fixed features and model flags:** every column of `panel_bg_quarter.csv` whose "changes" value is `fixed`
  (Census survey, buildings, environmental justice, job averages, `model_block_group` and so on); meanings in the
  first table above.
- **Demand point:** `demand_lon`, `demand_lat` (longitude and latitude), `demand_x_m`, `demand_y_m` (meters,
  Massachusetts State Plane, EPSG:26986), and `demand_point_source` (population-weighted center; the nearest
  populated block where the center falls outside an oddly shaped block group; a point inside the block group
  where nobody lives).
- **EVs:** `ev_count_adj_2024Q4` (the last quarter with reliable block-group counts); `ev_count_adj_2026Q4`,
  `ev_share_adj_2026Q4` (EVs and EV share of all vehicles in 2026Q4; each ZIP's real total split across its
  block groups).

Chargers today, from the current federal station list:

| column | meaning | units |
|---|---|---|
| `stn_now_ports_open_to_all`, `stn_now_ports_dc_open_to_all` | Ports any driver can use, all and fast (DC), inside the block group | ports |
| `stn_now_power_kw_open_to_all` | Their total power | kW |
| `stn_now_n_sites` | Charging sites inside the block group (records within 25 m count as one site) | sites |
| `stn_now_ports_open_to_all_within_1000m` | Ports open to all within 1 km in a straight line, including just outside Boston | ports |
| `stn_now_dist_nearest_open_station_m` | Straight-line distance to the nearest station open to all | meters |

What lies within a walk of where residents live, for walks of w = 200, 400 (the base case, Boston's goal of a
charger within a 5-minute walk) and 800 m. A walk of w counts as a straight line of w ÷ 1.30:

| column | meaning | units |
|---|---|---|
| `ports_open_to_all_walk_{w}m`, `ports_dc_open_to_all_walk_{w}m` | Existing ports open to all, all and fast, within a walk of w | ports |
| `power_kw_open_to_all_walk_{w}m` | Their total power | kW |
| `station_sites_open_to_all_walk_{w}m` | Station sites with ports open to all | sites |
| `candidate_lots_walk_{w}m`, `candidate_curbs_walk_{w}m` | Candidate lots and curb faces | sites |
| `candidate_max_ports_walk_{w}m` | Sum of their `max_ports` | ports |
| `dist_nearest_candidate_lot_m`, `dist_nearest_candidate_m` | Straight-line distance to the nearest candidate lot, and to the nearest candidate of any kind | meters |
| `walk_nearest_open_station_m_est`, `walk_nearest_candidate_lot_m_est`, `walk_nearest_candidate_m_est` | Estimated walk (× 1.30) to the nearest station site open to all, candidate lot, and candidate of any kind | meters |

## `candidate_sites.csv`: one row per candidate site (792)

58 city lots and 734 metered curb block faces. The lot outlines are in
`data/processed/candidates.gpkg`, layer `lots`.

| column | meaning | units |
|---|---|---|
| `site_id` | Candidate ID: `L0001`… for lots, `C0001`… for curb block faces | |
| `name` | Lot name from the city's lot list or property audit; for curbs, the street, block and side | |
| `site_type` | `lot` or `curb` | |
| `tier` | 1 municipal lot or garage, 2 library, school or archives lot, 3 other public agency lot (Water and Sewer, Public Health), 4 curb | |
| `cost_class` | `surface_lot`, `garage` or `curb`, for assigning installation costs | |
| `max_ports` | Assumed most ports the site can take: spaces, capped at 20 per lot and 4 per block face | ports |
| `est_spaces` | Parking spaces: the city's count for listed lots, otherwise lot area ÷ 375 sq ft; for curbs, metered spaces | spaces |
| `spaces_source` | `city lot list` or `estimated from lot area`; blank for curbs, whose spaces are counted from meters | |
| `in_city_lot_list` | True if the lot is on the Transportation Department's list of municipal lots; False for 5 unlisted tier 1 lots to check before use; blank for curbs | |
| `area_sqft` | Lot area | sq ft |
| `parcels` | Parcel IDs that make up the lot, separated by `;` (text) | |
| `address` | Street address (lots) | |
| `custody` | City department that holds the lot | |
| `street`, `blk_no`, `dir` | Curb block face: street, block and side of the street | |
| `GEOID` | Block group the site is in | |
| `snapped_to_bg` | True for 7 curb faces just over the city line, assigned to the nearest Boston block group (within 50 m) | |
| `dist_nearest_open_station_m` | Straight-line distance to the nearest station open to all | meters |
| `station_on_site` | True if a station is within 30 m of the lot or curb point | |
| `existing_ports_on_site` | Ports already there | ports |
| `lon`, `lat` | Location (for lots, a point inside the lot) | degrees |

## `distances_bg_site.csv` and `distances_bg_station.csv`

Every block group paired with every candidate site, and with every existing station site (in Boston or up to
1 km outside), **within a 1,600 m estimated walk** (`FINAL_MAX_WALK_M`), twice the longest walking limit
tested. Pairs farther apart cannot serve each other in any scenario. The complete tables (every pair, 27 MB)
are `data/processed/dist_bg_site.parquet` and `dist_bg_station.parquet`, made by `run_all.py`.

| column | meaning | units |
|---|---|---|
| `GEOID` | Block group | |
| `site_id`, `site_type`, `tier` | Candidate site (`distances_bg_site`; see `candidate_sites.csv`) | |
| `station_site_id` | Station site (`distances_bg_station`; = `site_id` in `data/processed/stations_boston.gpkg`) | |
| `dist_m` | Straight-line distance from the block group's demand point | meters |
| `walk_m_est` | Estimated walking distance = `dist_m` × 1.30, the detour measured on real walking routes | meters |
| `in_boston`, `open_to_all` | Station site is in Boston; at least one of its records is open to all (`distances_bg_station`) | |
| `ports_total`, `ports_open_to_all`, `ports_dc_open_to_all`, `power_kw_open_to_all` | Ports and power at the station site, all and open to all (`distances_bg_station`) | ports, kW |
