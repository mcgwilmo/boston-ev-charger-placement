# Processed data dictionary

What is in each file that `src/processing/run_all.py` makes, and what its columns mean. The shared tables in
`data/final/` are described in `docs/reference/columns.md`, which also describes the columns of the processed
files they are copied from. The big decisions are in `docs/decisions.md`.

The last step (`99_checks.py`) stops with an error if any column of any output is not named in these documents,
or if a file is missing from the list below, so a new column or file must be documented before the pipeline
passes.

Conventions:
- `GEOID` is the 12-digit 2020 Census block-group ID, always text. Boston has 581 block groups (step 1).
- Distances and areas are measured in meters in Massachusetts State Plane (EPSG:26986); map files are saved
  in longitude/latitude (EPSG:4326).
- `.parquet` files are tables (read with `pandas.read_parquet`); `.gpkg` files are map layers (read with
  `geopandas.read_file`, with `layer=` where a file has several).

## All files

`data/processed/` (not in Git; made by `run_all.py`):

| file | step | one row is | described in |
|---|---|---|---|
| `bg_boston.gpkg` | 1 | a Boston block group, with its outline | below |
| `bg2010_to_bg2020.parquet` | 1 | a pair of 2010 and 2020 block groups that share land | below |
| `bg_to_zcta.parquet` | 1 | a pair of block group and ZIP area that overlap | `docs/reference/columns.md` (same as `bg_to_zip.csv`) |
| `mvc_bg_quarter.parquet` | 2 | a block group and quarter (581 × 28) | summary at the end; extra columns below |
| `mvc_bg_quarter_long.parquet` | 2 | a block group, quarter and fuel type | below |
| `mvc_boston_quarter_totals.parquet` | 2 | a quarter and fuel type, citywide | below |
| `mvc_zip_quarter.parquet` | 2 | a ZIP code, quarter and fuel type | `docs/reference/columns.md` (same as `zip_quarter.csv`) |
| `acs_bg.parquet` | 3 | a block group | summary at the end |
| `lodes_bg_year.parquet` | 4 | a block group and year, 2020–24 | summary at the end |
| `buildings_bg.parquet` | 5 | a block group | summary at the end; extra column below |
| `stations_boston.gpkg` | 6 | a charging-station record in or within 1 km of Boston | below |
| `stations_bg.parquet` | 6 | a block group, chargers today | summary at the end |
| `stations_bg_quarter.parquet` | 6 | a block group and quarter, chargers open at the start | summary at the end |
| `ej_bg.parquet` | 7 | a block group | summary at the end |
| `candidates.gpkg` | 8 | a candidate site for new chargers (layer `sites`: points; `lots`: lot outlines) | `docs/reference/columns.md` (same columns as `candidate_sites.csv`, without `lon`, `lat`) |
| `dist_bg_site.parquet` | 9 | a block group and candidate site (every pair) | `docs/reference/columns.md` |
| `dist_bg_station.parquet` | 9 | a block group and existing station site (every pair) | `docs/reference/columns.md` |
| `reach_bg.parquet` | 9 | a block group: what is within a walk | `docs/reference/columns.md` (in `block_groups.csv`), plus `dist_nearest_open_station_m` (see `stations_bg.parquet`) |
| `bg_static.gpkg` | 10 | a block group, with its outline: fixed features, chargers today, walking reach | `docs/reference/columns.md` (same as `block_groups.csv`, plus outlines) |

`data/final/` (in Git; made by step 10; one set per step of the proposal):

| file | step | one row is | described in |
|---|---|---|---|
| `data/final/panel_bg_quarter.csv` | 10 | a block group and quarter: the forecast table | `docs/reference/columns.md` |
| `data/final/zip_quarter.csv` | 10 | a ZIP code, quarter and fuel type | `docs/reference/columns.md` |
| `data/final/bg_to_zip.csv` | 10 | a pair of block group and ZIP area that overlap | `docs/reference/columns.md` |
| `data/final/block_groups.csv` | 10 | a block group: fixed features, chargers today, walking reach | `docs/reference/columns.md` |
| `data/final/candidate_sites.csv` | 10 | a candidate site for new chargers | `docs/reference/columns.md` |
| `data/final/distances_bg_site.csv` | 10 | a block group and candidate site within a 1,600 m walk | `docs/reference/columns.md` |
| `data/final/distances_bg_station.csv` | 10 | a block group and existing station site within a 1,600 m walk | `docs/reference/columns.md` |

## Existing stations

### `stations_boston.gpkg` (step 6)

One point per station record from the federal Alternative Fuels Data Center list (current snapshot), inside
Boston or within 1 km outside (1,141).

| column | meaning | units |
|---|---|---|
| `id` | Station ID in the federal list | |
| `station_name`, `street_address`, `city`, `zip` | As listed (the city field often names a neighborhood) | |
| `GEOID` | Boston block group the station is in; blank outside Boston | |
| `in_boston` | True if inside a Boston block group | |
| `dist_to_boston_m` | Distance outside Boston (0 inside) | meters |
| `site_id` | Records within 25 m of each other share a site (one garage can be 70 records) | |
| `ev_network`, `facility_type` | Charging network and type of place, as listed | |
| `ports_l1`, `ports_l2`, `ports_dc`, `ports_total` | Ports by charger type (Level 1, Level 2, fast/DC) and in total | ports |
| `kw_per_port_l2`, `kw_per_port_dc` | Power per port; blanks filled with the Boston median (6.5 kW Level 2, 62 kW fast) | kW |
| `power_kw` | Total power of the station's ports | kW |
| `tesla_only` | True for Tesla-only chargers | |
| `limited_access` | True for apartment buildings (likely residents only), a fleet garage, and stations whose hours text says approval is needed or Teslas only | |
| `open_to_all` | True when the station is neither Tesla-only nor limited access | |
| `access_note` | Why a station is limited | |
| `open_date`, `open_date_is_batch` | Listed opening date; True when the date is a listing batch (2020-06-12, 2021-01-27) rather than a real opening | |
| `date_last_confirmed`, `snapshot` | When the record was last confirmed, and the download snapshot | date |

## Geography (step 1)

### `bg_boston.gpkg`

Besides the columns in the summary at the end: `TRACTCE` (6-digit census tract code), `BLKGRPCE` (1-digit block
group number within the tract), `ALAND` and `AWATER` (land and water area from TIGER/Line, square meters).

### `bg2010_to_bg2020.parquet`

One row per pair of a 2010 and a 2020 block group (Massachusetts) that share land, from the Census
relationship file.

| column | meaning | units |
|---|---|---|
| `GEOID10`, `GEOID20` | 2010 and 2020 block-group IDs | |
| `AREALAND_PART`, `AREAWATER_PART` | Land and water area the two share | m² |
| `AREALAND_BLKGRP_10`, `AREALAND_BLKGRP_20` | Total land area of each block group | m² |
| `w_10_to_20` | Share of the 2010 block group's land in this 2020 block group: splits 2010 counts | share 0–1 |
| `w_20_from_10` | Share of the 2020 block group's land from this 2010 block group: averages 2010 values | share 0–1 |

### `bg_to_zcta.parquet`

One row per overlapping block group and ZIP area: `GEOID`, `ZCTA5` (5-digit Census ZIP Code Tabulation Area,
which approximates a postal ZIP code) and `w_bg_in_zip` (share of the block group's area in that ZIP area;
sums to 1 per block group).

## Vehicle census (step 2)

### Extra columns in `mvc_bg_quarter.parquet`

- `{ice,hybrid,zev}_count_{obs,adj,adj_city}`: vehicles by fuel type (ice = gas and diesel, hybrid =
  conventional hybrids, zev = EVs including plug-in hybrids): observed, ZIP-corrected, citywide-corrected.
- `{ice,hybrid,zev}_daily_miles_obs`: total daily miles of the observed vehicles of that type (a total, not per
  vehicle).
- `total_vehicles_adj_city`: all vehicles, citywide-corrected.
- `ev_adj_chg_qoq`, `ev_adj_chg_yoy`: change in `ev_count_adj` from the quarter before and from four quarters
  before (vehicles).

### `mvc_bg_quarter_long.parquet`

The same counts with one row per block group, quarter (`date`) and fuel type (`fuel`: `ice`, `hybrid`, `zev`):
`count_obs`, `count_adj`, `count_adj_city` (vehicles), `daily_miles_obs`, `daily_miles_adj` (total daily miles),
and `zip_factor` (the ZIP-based correction factor applied).

### `mvc_boston_quarter_totals.parquet`

Citywide totals by quarter (`DATE`) and fuel type (`fuel`).

| column | meaning | units |
|---|---|---|
| `label_total` | Vehicles the state labels as garaged in Boston, with or without a block group | vehicles |
| `label_located` | Of those, vehicles the state placed in a block group | vehicles |
| `in_boston_bgs` | Vehicles placed in Boston block groups (any label) | vehicles |
| `blank_share` | 1 − `label_located` ÷ `label_total`: share with no block group | share 0–1 |
| `scale` | `label_total` ÷ `label_located`: the citywide correction factor (sensitivity version) | ratio |
| `count_obs`, `count_adj`, `count_adj_city` | Sum of the block-group counts: observed, ZIP-corrected, citywide-corrected | vehicles |
| `pooled_s` | ZIP correction factor pooled across ZIPs, used for fleet and thin ZIPs | ratio |
| `not_allocated` | `label_total` − `count_adj`: Boston vehicles not assigned to any block group (mainly airport fleets) | vehicles |

### `mvc_zip_quarter.parquet`

Columns in `docs/reference/columns.md` (`zip_quarter.csv` is the same table). Compare a ZIP's change over time, not its count against block-group sums:
postal ZIPs and Census ZIP areas do not line up exactly.

## Buildings (step 5)

Extra column in `buildings_bg.parquet`: `res_owner_occupied_props`, the number of residential properties where
the owner lives (the numerator of `owner_occupied_share`).

## Columns of each processed file (summary by step)

A summary per step. Column-by-column tables for every file are in `docs/reference/processed_data_dictionary.md`, and for the shared tables in `docs/reference/columns.md`; step 11 (`99_checks.py`) fails if any column is missing from these documents.
- `bg_boston.gpkg` (step 1): the 581 2020 block groups within Boston, defined as at least 50% of polygon area inside TIGER place 2507000. Columns include `land_km2`, `water_only`, `boston_overlap_share`, a representative point inside each polygon (`rep_x_m`/`rep_y_m` in EPSG:26986, `rep_lon`/`rep_lat`), the 2020 Census count of people and homes (`pop2020`, `homes2020`, from the 2020 blocks), and the demand point used for all distances (`demand_x_m`/`demand_y_m`, `demand_lon`/`demand_lat`, `demand_point_source`).
- `bg2010_to_bg2020.parquet` (step 1): land-area crosswalk. `w_10_to_20` splits 2010 counts across 2020 block groups; `w_20_from_10` area-weights 2010 attributes onto 2020 block groups.
- `bg_to_zcta.parquet` (step 1): block group → ZCTA (ZIP) crosswalk. `w_bg_in_zip` is the share of a block group's area in each ZCTA. 579 of 581 block groups are matched; 468 lie at least 95% in one ZCTA.
- `mvc_bg_quarter.parquet` (step 2): one row per Boston block group per quarter (581 × 28). Columns:
  - per-class counts `{ice,hybrid,zev}_count_{obs,adj,adj_city}`
  - `total_vehicles_*`, `ev_count_*`, `ev_daily_miles_obs`
  - `ev_share` (observed) and `ev_share_adj`. Use `ev_share_adj` after 2024: fuel classes lose geocodes at different rates, so the observed share is biased low (Boston 2026-Q4: 3.2% observed vs 3.9% adjusted).
  - `ev_adj_chg_qoq`/`_yoy`
  - `geocode_stable` (quarter ≤ 2024-Q4) and `ev_imputed_share`
  - `fleet_flag`: block groups with at least 100 EVs or a quarterly EV change of at least 50, likely fleets
- `mvc_bg_quarter_long.parquet` (step 2): the same data, one row per block group, quarter, and fuel class. Includes `zip_factor`.
- `mvc_boston_quarter_totals.parquet` (step 2): Boston-labeled totals, un-geocoded shares, pooled ZIP factors, observed and adjusted totals, and `not_allocated` (Boston-labeled vehicles not assigned to any block group, mainly fleets).
- `acs_bg.parquet` (step 3): one row per Boston block group (581). Columns:
  - `population`, `households` (occupied homes), `housing_units`, `land_km2`, `pop_density_km2` (people per km² of land)
  - `renter_share`: renting households ÷ all households
  - `single_unit_share`: homes in one-unit buildings (detached houses, row houses, townhouses) ÷ all homes. A rough sign of driveway or garage access, not proof of home charging.
  - `small_multiunit_share`: homes in buildings with 2–9 units
  - `large_multiunit_share`: homes in buildings with 10 or more units (`B25024_007`–`_009`)
  - `no_vehicle_share`: households with no car ÷ all households
  - `median_income` (dollars) with `income_source` (`block_group`, `tract`, `neighbors`, `none_no_households`), `income_imputed`, `income_topcoded`, and `income_cv` (standard error ÷ estimate; above 0.30 is a common "use with caution" cutoff)
  - `*_moe`: the 90% margin of error for each value above (income margin only where the block group's own value is used)
  - `zero_population`, `group_quarters_only`, `acs_period` (`2020-2024`)
- `lodes_bg_year.parquet` (step 4): one row per Boston block group per year, 2020–2024 (581 × 5). Columns:
  - `jobs_total`, `jobs_retail`, `jobs_food_lodging`, `jobs_office`, `jobs_health`, `jobs_education`
  - `land_km2`, `job_density_km2` (jobs per km² of land; missing for water-only block groups)
  - `no_jobs_reported` (LODES had no rows; counts set to 0), `jobs_change` (change from the year before), `jobs_reporting_shift`
  - `*_avg_2020_2024` for each job column and `job_density_avg_km2`: the five-year averages, the recommended inputs
- `buildings_bg.parquet` (step 5): one row per Boston block group (581). Counts can be fractional where a property was split across a tract's block groups. Columns:
  - property counts: `n_properties`, `n_residential`, `n_mixed_use`, `n_public_housing`, `n_commercial`, `n_industrial`, `n_public`, `n_vacant`, `n_parking_garages`, `n_tract_split` (properties placed by tract)
  - homes: `res_units` (reported plus estimated), `res_units_estimated`, `units_estimated_share`, `res_units_single_family`, `res_units_2_3_family`, `res_units_7plus`, `single_family_unit_share`, `units_7plus_share`, `com_units`
  - `owner_occupied_share`: share of residential properties where the owner lives
  - floor area in square feet: `floor_area_residential_sqft`, `floor_area_commercial_sqft` (commercial and industrial), `floor_area_office_sqft`, `floor_area_retail_food_sqft` (retail, restaurants, supermarkets), `floor_area_public_sqft`
  - densities: `res_units_per_km2`, `n_commercial_per_km2`, `floor_area_commercial_sqft_per_km2`, plus `land_km2`
  - Census check: `acs_housing_units`, `units_vs_acs_ratio` (only for block groups with at least 50 Census homes)
  - `snapshot` (`2020-02`)
- `stations_boston.gpkg` (step 6): one point per AFDC station record inside Boston or within 1 km outside (1,141: 790 inside, 351 outside). Columns: `id`, `station_name`, `street_address`, `city`, `zip`, `GEOID` (blank outside Boston), `in_boston`, `dist_to_boston_m`, `site_id`, `ev_network`, `facility_type`, `ports_l1`, `ports_l2`, `ports_dc`, `ports_total`, `kw_per_port_l2`, `kw_per_port_dc`, `power_kw`, `tesla_only`, `limited_access`, `open_to_all`, `access_note`, `open_date`, `open_date_is_batch`, `date_last_confirmed`, `snapshot`.
- `stations_bg.parquet` (step 6): one row per Boston block group (581), as of the snapshot. Columns:
  - stations inside the block group: `n_station_records`, `n_sites`, `ports_l2`, `ports_dc`, `ports_total`, `power_kw`, `has_station`, and `ports_open_to_all`, `ports_dc_open_to_all`, `power_kw_open_to_all`
  - nearby supply, from stations open to all within 1 km of the block group's demand point (including outside Boston): `ports_open_to_all_within_1000m`, `ports_dc_open_to_all_within_1000m`, `power_kw_open_to_all_within_1000m`, `sites_open_to_all_within_1000m`. These are straight-line; for walking distances, use `reach_bg.parquet` (step 9).
  - `dist_nearest_open_station_m`: meters from the demand point to the nearest station open to all (stations more than 1 km outside Boston are not in the file, so long distances at the city edge can be overstated)
  - `snapshot`
- `stations_bg_quarter.parquet` (step 6): one row per block group and quarter (581 × 28), counting stations whose open date is before `quarter_start`. Same station columns as above (no nearby or distance columns), plus `before_main_listing_batch`. A lower bound, because closed stations are missing.
- `ej_bg.parquet` (step 7): one row per Boston block group (581). Columns: `is_ej`, `ej_criteria` (e.g. `MI`), `ej_minority`, `ej_income`, `ej_english_isolation`, `ej_criteria_count`; the layer's own figures for EJ block groups (`ej_pct_minority`, `ej_pct_limited_english_hh`, `ej_income_pct_state_median`, `ej_income_from_2019`); `population_acs`, `ej_too_few_residents`, `ej_source`.
- `candidates.gpkg` (step 8): layer `sites` has one point per candidate (792; lots at a point inside the lot), layer `lots` has the 58 lot outlines with the same columns. Columns: `site_id` (`L0001`… lots, `C0001`… curbs), `name`, `site_type` (`lot` / `curb`), `tier` (1 municipal lot or garage, 2 library/school lot, 3 other public agency lot, 4 curb), `cost_class` (`surface_lot`, `garage`, `curb`), `est_spaces`, `spaces_source` (`city lot list` / `estimated from lot area`), `in_city_lot_list`, `max_ports`, `area_sqft`, `parcels`, `address`, `custody` (lots), `street`, `blk_no`, `dir` (curbs), `GEOID`, `snapped_to_bg`, `dist_nearest_open_station_m`, `station_on_site`, `existing_ports_on_site`.
- `dist_bg_site.parquet` (step 9): one row per block group and candidate site (581 × 792 = 460,152). Columns: `GEOID`, `site_id`, `site_type`, `tier`, `dist_m` (straight-line meters from the block group's demand point), `walk_m_est` (`dist_m` × `WALK_DETOUR_FACTOR`).
- `dist_bg_station.parquet` (step 9): one row per block group and existing station site (581 × 348 = 202,188; 237 sites in Boston, 111 up to 1 km outside). Columns: `GEOID`, `station_site_id` (= `site_id` in `stations_boston.gpkg`), `dist_m`, `walk_m_est`, `in_boston`, `open_to_all` (at least one record open to all), `ports_total`, `ports_open_to_all`, `ports_dc_open_to_all`, `power_kw_open_to_all`.
- `reach_bg.parquet` (step 9): one row per Boston block group (581). For each walking distance w in 200, 400 (base case) and 800 m: existing supply open to all within a walk of w (`ports_open_to_all_walk_{w}m`, `ports_dc_open_to_all_walk_{w}m`, `power_kw_open_to_all_walk_{w}m`, `station_sites_open_to_all_walk_{w}m`) and candidates within a walk of w (`candidate_lots_walk_{w}m`, `candidate_curbs_walk_{w}m`, `candidate_max_ports_walk_{w}m`). Also straight-line `dist_nearest_open_station_m`, `dist_nearest_candidate_lot_m`, `dist_nearest_candidate_m`, their estimated walks `walk_nearest_*_m_est`, and `demand_point_source`.
- `data/final/panel_bg_quarter.csv` (step 10; committed to Git, about 10 MB, unlike the files in `data/processed/`): the modeling table, one row per block group per quarter (581 × 28 = 16,268; 94 columns). CSV stores no column types, so read `GEOID` as text (`dtype={"GEOID": str}`); step 10 checks that the file reads back identical to the table it wrote. **The full guide and a column-by-column reference (meaning, units, source step, role, blanks) are in `docs/reference/columns.md`**, generated from `src/processing/panel_columns.py`; the list below is a summary. Columns:
  - keys and time: `GEOID`, `quarter`, `quarter_start`, `year`, `quarter_index` (0 = 2020Q1)
  - vehicle census (step 2): `ev_count_adj` (the target measure), `ev_count_obs`, `ev_count_adj_city`, `total_vehicles_adj`, `total_vehicles_obs`, `ev_share_adj`, `ev_share`, `ev_imputed_share` (missing when there are no EVs), `ev_daily_miles_obs`, `geocode_stable`, `fleet_flag`
  - past and future EV counts: `ev_count_adj_lag1q`, `ev_count_adj_lag4q`, `ev_share_adj_lag4q`; for h = 1 and 4: `target_ev_count_next{h}q`, `target_ev_change_next{h}q`, `target_quarter_next{h}q`, `target_usable_next{h}q`
  - chargers open at the start of the quarter (step 6): `stn_n_sites`, `stn_ports_total`, `stn_ports_open_to_all`, `stn_ports_dc_open_to_all`, `stn_power_kw_open_to_all`, `before_main_listing_batch`
  - jobs for the year (step 4): `jobs_year`, `jobs_carried_forward`, `jobs_total`, `jobs_retail`, `jobs_food_lodging`, `jobs_office`, `jobs_health`, `jobs_education`, `job_density_km2`, `jobs_reporting_shift`, and the 2020–24 averages `*_avg_2020_2024`, `job_density_avg_km2`
  - fixed features: `land_km2`, `water_only`, `pop2020`, `homes2020`; Census survey (step 3) `population`, `households`, `housing_units`, `pop_density_km2`, `renter_share`, `single_unit_share`, `small_multiunit_share`, `large_multiunit_share`, `no_vehicle_share`, `median_income`, `income_source`, `income_imputed`, `income_topcoded`, `income_cv`, `zero_population`, `group_quarters_only` (margins of error stay in `acs_bg.parquet`); buildings (step 5) `n_properties`, `n_residential`, `n_commercial`, `n_industrial`, `n_public`, `n_public_housing`, `n_parking_garages`, `floor_area_commercial_sqft`, `floor_area_office_sqft`, `floor_area_retail_food_sqft`, `floor_area_commercial_sqft_per_km2`, `n_commercial_per_km2`, `owner_occupied_share`; EJ (step 7) `is_ej`, `ej_criteria`, `ej_minority`, `ej_income`, `ej_english_isolation`, `ej_criteria_count`, `ej_too_few_residents`
  - model flags: `max_vehicles_per_household`, `model_block_group`, `model_exclusion_reason`, `include_in_model`
- `bg_static.gpkg` (step 10): one row per block group (581) with its outline, for maps and the optimization: demand point, all fixed features and model flags above, chargers today (`stn_now_*`, from step 6), everything in `reach_bg.parquet` (step 9), and EV counts in 2024Q4 (last reliable block-group quarter) and 2026Q4.
- `mvc_zip_quarter.parquet` (step 2): one row per ZIP, quarter and fuel class, for using 2025–26 at the ZIP level. Columns: `zip`, `date`, `quarter`, `fuel`, `zip_count` (Boston vehicles with that ZIP, blank ZIPs spread proportionally), `bg_located_in_zip` (located vehicles in Boston block groups, split by area into ZIPs), `bg_adj_in_zip` (the same for the adjusted counts), `zip_factor`, `zip_has_own_baseline`, `fleet_zip`, `geocode_stable`. Postal ZIPs and Census ZIP areas do not line up exactly, so compare a ZIP's change over time (relative to its 2020–24 level), not its count against block-group sums.
- The other shared tables in `data/final/` (step 10; committed): `zip_quarter.csv` and `bg_to_zip.csv` (copies of `mvc_zip_quarter.parquet` and `bg_to_zcta.parquet`, for the forecast), `block_groups.csv` (`bg_static.gpkg` without outlines, for unmet demand), and `candidate_sites.csv`, `distances_bg_site.csv`, `distances_bg_station.csv` (the candidate sites with longitude and latitude, and the distance tables cut to pairs within a 1,600 m walk, `FINAL_MAX_WALK_M`, for the optimization). Guides: `data/final/README.md`.
- `qa/`: per-step QA summaries and charts.
