# Processed data dictionary

What is in each file that `src/processing/run_all.py` makes, and what its columns mean. The final modeling
table has its own guide, `data/final/README.md`. Why each choice was made is in
`docs/data_dictionary_and_decisions.md` (decisions D1–D19), which also summarizes the per-step files.

The last step (`99_checks.py`) stops with an error if any column of any output is not named in one of these
three documents, so a new column must be documented before the pipeline passes.

Conventions:
- `GEOID` is the 12-digit 2020 Census block-group ID, always text. Boston has 581 block groups (step 1).
- Distances and areas are measured in meters in Massachusetts State Plane (EPSG:26986); map files are saved
  in longitude/latitude (EPSG:4326).
- `.parquet` files are tables (read with `pandas.read_parquet`); `.gpkg` files are map layers (read with
  `geopandas.read_file`, with `layer=` where a file has several).

## All files

| file | step | one row is | described in |
|---|---|---|---|
| `bg_boston.gpkg` | 1 | a Boston block group, with its outline | below |
| `bg2010_to_bg2020.parquet` | 1 | a pair of 2010 and 2020 block groups that share land | below |
| `bg_to_zcta.parquet` | 1 | a pair of block group and ZIP area that overlap | below |
| `mvc_bg_quarter.parquet` | 2 | a block group and quarter (581 × 28) | data dictionary; extra columns below |
| `mvc_bg_quarter_long.parquet` | 2 | a block group, quarter and fuel type | below |
| `mvc_boston_quarter_totals.parquet` | 2 | a quarter and fuel type, citywide | below |
| `mvc_zip_quarter.parquet` | 2 | a ZIP code, quarter and fuel type | below |
| `acs_bg.parquet` | 3 | a block group | data dictionary |
| `lodes_bg_year.parquet` | 4 | a block group and year, 2020–24 | data dictionary |
| `buildings_bg.parquet` | 5 | a block group | data dictionary; extra column below |
| `stations_boston.gpkg` | 6 | a charging-station record in or within 1 km of Boston | below |
| `stations_bg.parquet` | 6 | a block group, chargers today | data dictionary |
| `stations_bg_quarter.parquet` | 6 | a block group and quarter, chargers open at the start | data dictionary |
| `ej_bg.parquet` | 7 | a block group | data dictionary |
| `candidates.gpkg` | 8 | a candidate site for new chargers (layer `sites`: points; `lots`: lot outlines) | below |
| `dist_bg_site.parquet` | 9 | a block group and candidate site | below |
| `dist_bg_station.parquet` | 9 | a block group and existing station site | below |
| `reach_bg.parquet` | 9 | a block group: what is within a walk | below |
| `bg_static.gpkg` | 10 | a block group, with its outline: fixed features, chargers today, walking reach | below |
| `data/final/panel_bg_quarter.csv` | 10 | a block group and quarter: the modeling table | `data/final/README.md` |

## Inputs to the charger optimization

### `candidates.gpkg` (step 8)

Layer `sites`: one point per candidate (792: 58 lots, at a point inside the lot, and 734 curb block faces).
Layer `lots`: the 58 lot outlines, with the same columns.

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
| `in_city_lot_list` | True if the lot is on the Transportation Department's list of municipal lots; False for 5 unlisted tier 1 lots to check before use | |
| `area_sqft` | Lot area | sq ft |
| `parcels` | Parcel IDs that make up the lot | |
| `address` | Street address (lots) | |
| `custody` | City department that holds the lot | |
| `street`, `blk_no`, `dir` | Curb block face: street, block and side of the street | |
| `GEOID` | Block group the site is in | |
| `snapped_to_bg` | True for 7 curb faces just over the city line, assigned to the nearest Boston block group (within 50 m) | |
| `dist_nearest_open_station_m` | Straight-line distance to the nearest station open to all | meters |
| `station_on_site` | True if a station is within 30 m of the lot or curb point | |
| `existing_ports_on_site` | Ports already there | ports |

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

### `dist_bg_site.parquet` and `dist_bg_station.parquet` (step 9)

Every block group paired with every candidate site (581 × 792 = 460,152 rows) and with every existing station
site (581 × 348 = 202,188). Distances are measured from the block group's demand point, the
population-weighted center of its 2020 Census blocks (`demand_x_m`, `demand_y_m` in `bg_boston.gpkg`).

| column | meaning | units |
|---|---|---|
| `GEOID` | Block group | |
| `site_id`, `site_type`, `tier` | Candidate site (`dist_bg_site`; see `candidates.gpkg`) | |
| `station_site_id` | Station site (`dist_bg_station`; = `site_id` in `stations_boston.gpkg`) | |
| `dist_m` | Straight-line distance | meters |
| `walk_m_est` | Estimated walking distance = `dist_m` × 1.30, the detour measured on real walking routes (D18) | meters |
| `in_boston`, `open_to_all` | Station site is in Boston; at least one of its records is open to all (`dist_bg_station`) | |
| `ports_total`, `ports_open_to_all`, `ports_dc_open_to_all`, `power_kw_open_to_all` | Ports and power at the station site, all and open to all (`dist_bg_station`) | ports, kW |

### `reach_bg.parquet` (step 9)

One row per block group: what lies within a walk of where its residents live, for walks of w = 200, 400 (the
base case, Boston's 5-minute goal) and 800 m. A walk of w counts as a straight line of w ÷ 1.30.

| column | meaning | units |
|---|---|---|
| `ports_open_to_all_walk_{w}m`, `ports_dc_open_to_all_walk_{w}m` | Existing ports open to all, all and fast, within a walk of w | ports |
| `power_kw_open_to_all_walk_{w}m` | Their total power | kW |
| `station_sites_open_to_all_walk_{w}m` | Station sites with ports open to all | sites |
| `candidate_lots_walk_{w}m`, `candidate_curbs_walk_{w}m` | Candidate lots and curb faces | sites |
| `candidate_max_ports_walk_{w}m` | Sum of their `max_ports` | ports |
| `dist_nearest_open_station_m`, `dist_nearest_candidate_lot_m`, `dist_nearest_candidate_m` | Straight-line distance to the nearest station site open to all, candidate lot, and candidate of any kind | meters |
| `walk_nearest_open_station_m_est`, `walk_nearest_candidate_lot_m_est`, `walk_nearest_candidate_m_est` | The same as estimated walks (× 1.30) | meters |
| `demand_point_source` | How the demand point was placed (population-weighted center; nearest populated block; representative point if no residents) | |

### `bg_static.gpkg` (step 10)

One row per block group with its outline, for maps and the optimization. It holds every fixed column of the
final table (see `data/final/README.md`), the demand point (`demand_x_m`, `demand_y_m`, `demand_lon`,
`demand_lat`, `demand_point_source`), every column of `reach_bg.parquet` except its nearest-station distance,
and:

| column | meaning | units |
|---|---|---|
| `stn_now_*` | Chargers today from `stations_bg.parquet`: `stn_now_ports_open_to_all`, `stn_now_ports_dc_open_to_all`, `stn_now_power_kw_open_to_all`, `stn_now_n_sites` (inside the block group), `stn_now_ports_open_to_all_within_1000m` (within 1 km, straight line), `stn_now_dist_nearest_open_station_m` (to the nearest station record open to all) | ports, kW, sites, meters |
| `ev_count_adj_2024Q4` | EVs in 2024Q4, the last quarter with reliable block-group counts | vehicles |
| `ev_count_adj_2026Q4`, `ev_share_adj_2026Q4` | EVs and EV share of vehicles in 2026Q4 (block-group values are estimates after 2024; see D11) | vehicles, share 0–1 |

## Geography (step 1)

### `bg_boston.gpkg`

Besides the columns in the data dictionary: `TRACTCE` (6-digit census tract code), `BLKGRPCE` (1-digit block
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

Described in the data dictionary. Compare a ZIP's change over time, not its count against block-group sums:
postal ZIPs and Census ZIP areas do not line up exactly.

## Buildings (step 5)

Extra column in `buildings_bg.parquet`: `res_owner_occupied_props`, the number of residential properties where
the owner lives (the numerator of `owner_occupied_share`).
