# Data dictionary and initial decisions

## Spatial unit
The proposal's refined approach uses Census block groups. The common geography is 2020-vintage block groups: the MVC, ACS 2024, LODES8, and TIGER 2024 all use it and join on the 12-digit GEOID. The official MassGIS 2020 EJ layer (`massgis_ej2020_suffolk.geojson`) also uses 2020 block groups. The older EJ copy (`massgis_2020_ej_boston.geojson`) uses 2010 block groups and is kept only for comparison. The Buildings Inventory carries 2010 census tracts and parcel IDs, so place buildings through parcel polygons where possible.

## Target
EVs are battery EVs plus plug-in hybrids. The MVC "Zero-Emission" class already contains both: its statewide totals track DOE AFDC BEV + PHEV registrations, and "Hybrid" tracks conventional hybrids (evidence in `src/processing/config.py`). The EV target is therefore the Zero-Emission count alone (`EV_FUEL_CLASSES`). The MVC cannot separate BEVs from PHEVs; `PHEV_SHARE_OF_PLUGINS` (0.37, AFDC) is used when converting EVs to charging demand.

### MVC field notes
MassDOT derives municipality, ZIP code, and block group from each vehicle's garaging address. MassDOT publishes no field dictionary for the block-group layer, so the details below come from MassDOT's general descriptions and checks against the data:
- `BLOCKGROUP`: 2020 block group of the garaging address. Blank when the address was not geocoded to a block group.
- `MUNICIPALITY`: the garaging municipality. For geocoded vehicles it agrees with the block group's city 99.6% of the time. One block group, quarter, and fuel class can appear under several labels, so sum `COUNT` across labels.
- `DAILYMILES`: total daily miles for the row, not a per-vehicle average. Dividing by `COUNT` gives about 28–34 miles per vehicle per day.
- `COUNT` rows exist only when the count is at least 1, so fill missing combinations with 0.

**Geocoding caveat.** The share of Boston vehicles with a blank block group changes sharply over time:
- **Through 2024-Q4:** 3–9% for most classes. EVs are the exception from 2022-Q3, at 16–42%.
- **From 2025-Q1:** 40–65% across all classes by 2026-Q4.

The MVC ZIP-code snapshot (same vehicles, about 1% blank ZIPs after 2024) shows where the missing vehicles are:
- **Through 2024, almost all un-geocoded Boston EVs are in ZIP 02128** (East Boston, which includes Logan Airport). By 2024-Q1, 02128 has 4,248 EVs but only 275 in its block groups. The rest average about 50 miles a day, consistent with airport rental fleets.
- **Every other ZIP is essentially fully geocoded through 2024.**
- **From 2025, every ZIP loses block groups.** The cause is undocumented. It is likely a processing change at MassDOT, because newer vehicle classes are affected fastest.

**Correction.** `_adj` counts are ZIP-based:
1. For each ZIP and fuel class, compare the ZIP count with the located block-group count in that ZIP, relative to the same ratio's average over 2020–2024. Static differences between USPS ZIPs and Census ZCTAs cancel out in this ratio.
2. Scale each block group by its ZIP's change (`zip_factor`).
3. Fleet ZIPs (`MVC_FLEET_ZIPS`, currently 02128) and small ZIPs use the pooled factor of all other ZIPs instead, so airport fleets are not assigned to East Boston homes.

Results:
- **Through 2024:** `_adj` is within about 1–7% of `_obs`.
- **2025–26:** `_adj` corrects the geocoding loss. Boston EVs reach 11,325 in 2026-Q4, vs 4,975 observed and 12,966 Boston-labeled. The difference from the Boston-labeled total is mostly airport fleets.

**What 2025–26 values mean.** From 2025-Q1, newly bought or re-registered vehicles are never geocoded: a block group's located count almost never rises after 2024. So for 2025–26:
- **ZIP totals are complete.**
- **Block-group `_adj` values** equal the surviving older stock scaled by the ZIP's growth. They show where a ZIP's vehicles were, not where new EVs were added within the ZIP.
- **Losses look random within ZIPs,** so the values are roughly unbiased but noisy: about ±25% for a block group with 15 EVs.
- **`ev_imputed_share`** (= 1 − obs/adj) gives the imputed fraction for each block group and quarter: median 0 through 2024, 56% by 2026-Q4.

`_adj_city` (every block group scaled to the Boston-labeled total) is kept only as a sensitivity check. It wrongly spreads the airport fleet citywide. `geocode_stable` flags quarters through 2024-Q4 (`MVC_GEOCODE_STABLE_THROUGH`).

## ACS fields in the starter extract
- `B01003_001E`: total population. Divide by TIGER `ALAND` for population density.
- `B19013_001E`: median household income estimate. Negative values are Census annotation codes (not computable or suppressed) and must be treated as missing.
- `B25003_001E`, `B25003_003E`: total occupied housing units and renter-occupied housing units. Derive renter share with documented missing/suppression handling.
- `B25024_*E`: housing units by structure type. Retain estimates and margins of error as needed; do not assume building type identifies an EV owner's home charging access.
- `B25044_001E`, `B25044_003E`, `B25044_010E`: occupied housing units by vehicles available: total, owner-occupied with no vehicle, and renter-occupied with no vehicle. Replaces `B08201`, which is published only down to tract level and returns nulls for block groups.

The ACS five-year estimates pool responses over five years. The selected 2024 vintage represents 2020-2024 and is not a separate annual observation for each year.

Every estimate (`_E`) has a margin of error (`_M`, in `acs_2024_suffolk_block_groups_moe.json`): the true value is within estimate ± margin with 90% confidence. Block-group samples are small, so margins are large; for median income the typical margin is about ±39% of the estimate.

### How step 3 cleans the survey data (decision D12, 2026-11-30)
- **Census codes become missing values.** Large negative numbers are codes, not data. In Boston only median income has them: `-666666666` ("too few survey responses") for 108 block groups. Margin codes `-222222222` and `-333333333` (median in the open-ended top bracket) also become missing; `-555555555` (no sampling error) would become 0.
- **Income cap.** 250,001 means "$250,000 or more" (16 Boston block groups). The value is kept and flagged `income_topcoded`.
- **Missing median income is filled in this order:** the block group's own value (473), its census tract's value (84), the household-weighted average of block groups that touch it (5). The 19 block groups with no households stay missing. Block-group and tract incomes agree closely where both exist (correlation 0.75 on a log scale).
- **Shares are missing, not 0, when there is nobody to divide by:** 13 block groups have no residents and 6 have residents only in dorms, prisons or nursing homes (`zero_population`, `group_quarters_only`).
- **Margins of error for computed shares** use the Census Bureau's formula for a proportion: MOE = √(MOE_num² − share² × MOE_den²) ÷ den, switching to "+" when the term under the root is negative.
- **Fixed over time.** The values are joined to every quarter unchanged.

## Other feature fields
- LODES8 WAC `C000`: total jobs by workplace census block; sum by the first 12 digits of `w_geocode` for block-group job counts. Industry columns used: `CNS07` retail, `CNS18` accommodation and food, `CNS10` finance and insurance plus `CNS12` professional services (together "office"), `CNS16` health care, `CNS15` education. LODES covers jobs in unemployment-insurance records plus federal jobs; self-employed people are not counted.

### How step 4 cleans the jobs data (decision D13, 2026-11-30)
- **No rows means no jobs.** LODES lists only blocks with jobs, so missing block groups get 0 (9 block groups, 30 block group-years; `no_jobs_reported`).
- **Reporting shifts.** LODES places all of an employer's jobs at the address it reports, so a large employer that changes that address appears to move. In 2022, for example, 7,845 health-care jobs leave one block group and 7,841 appear in another. Changes of at least 3,000 jobs and 25% of the previous year are flagged (`jobs_reporting_shift`; `JOBS_SHIFT_MIN`, `JOBS_SHIFT_MIN_SHARE` in `config.py`).
- **Use the 2020–24 average** (`*_avg_2020_2024`) as the model input. It smooths the shifts, and job locations barely change otherwise. Yearly counts are kept for sensitivity checks.
- **2025–26.** LODES ends in 2024, so quarters in 2025–26 use 2024 values when the final table is built.
- Buildings Inventory `use_class`, `building_typology`, `lu`, `units_res`, `units_com`, `units_mixed`, `gross_area`: inputs for residential and commercial building concentration. `own_occ` flags owner-occupied properties. One row per property (a parcel; a condo building is one row). `pid_long` lost its leading zero for wards 01–09, so pad it to 10 digits before joining to the parcels' `map_par_id`.

### How step 5 cleans the buildings data (decision D14, 2026-11-30)
- **Placing rows:** padded parcel ID (98,063 rows, 99.1%); otherwise the base parcel, i.e. the first 7 digits + `000` (87); otherwise the 2010 tract, split across its 2020 block groups by land area (759). 21 blank rows are dropped.
- **Missing home counts** (2,688 residential rows, mostly large, subsidized and mixed-use apartment buildings) are estimated as living area ÷ the typical living area per home for the same land-use code (680 sq ft for apartment buildings). The building type caps the estimate but is not a minimum, because every small building in a large complex is tagged with the whole complex's size.
- **Public housing** (assessor description "Boston Housing Auth", `PUBLIC_HOUSING_DESCRIPTIONS`) is counted as homes, estimated the same way. 121A redevelopment properties are not, because many are commercial and including them worsened agreement with the Census.
- **No homes:** sheds and detached garages on house lots (`ACCESSORY_DESCRIPTION`) and dorms and nursing homes (`GROUP_QUARTERS_DESCRIPTIONS`) get 0 homes.
- **Use the Census survey for home counts and housing type.** The inventory totals 269,314 homes vs 310,625 in the survey, with block-group correlation 0.77, and 53 of 555 block groups are under half or over double the survey. Use this file for commercial, office and retail floor area, property counts by use, and parking garages.
- **Fixed over time:** one February 2020 snapshot.
- TIGER `ALAND`: land area in square meters, the denominator for density features.

### How step 6 cleans the charging stations (decision D15, 2026-11-30)
- **Location:** stations are placed by coordinates (15 Boston stations list a neighborhood as their city). Stations up to `STATION_BUFFER_M` (1 km) outside Boston are kept with `in_boston = False`.
- **Ports:** blank port counts are 0. Each record keeps its ports; records within `STATION_SITE_RADIUS_M` (25 m) share a `site_id`, because ChargePoint lists each charging post as its own station (790 records, 237 sites).
- **Power:** kW per port from `ev_charging_units`; blanks get the Boston median for that charger type (6.5 kW Level 2, 62 kW fast). Use `power_kw` to compare fast and Level 2 capacity instead of a fixed weight.
- **Access:** no Boston station has `restricted_access` = True. Tesla-only stations, apartment buildings and fleet garages (`LIMITED_ACCESS_FACILITY_TYPES`), and stations whose hours text says approval is needed or Teslas only (`LIMITED_ACCESS_PHRASES`) are flagged and left out of the `*_open_to_all` totals.
- **Open dates:** a date shared by at least 20 Boston records at 5 or more sites is a listing batch (`open_date_is_batch`). The quarterly history counts stations whose open date is before the quarter's first day; it misses closed stations, and quarters up to the 2021-01-27 batch are flagged.

### How step 7 sets environmental justice status (decision D16, 2026-11-30)
- **Source:** the official MassGIS 2020 EJ layer, which uses 2020 block groups, so no conversion from 2010 is needed.
- **Criteria** (state definition): minority = at least 40% minority, or at least 25% where the town's median income is at most 150% of the state's; income = median household income at most 65% of the state median; English isolation = at least 25% of households with no adult who speaks English very well.
- **Not listed = not EJ:** the layer contains only EJ block groups.
- **Too few residents:** non-EJ block groups with fewer than 50 residents are flagged `ej_too_few_residents`, because the layer does not judge them.
- **Coverage:** 461 of 581 Boston block groups are EJ. Use `ej_income` or `ej_criteria_count >= 2` for a stricter version.

### How step 8 builds the candidate sites (decision D17, 2026-11-30)
- **Municipal lots (tier 1):** the Transportation Department's lot layer (`boston_municipal_parking_lots.geojson`, 32 lots with space counts). Audit "Municipal Lot" parcels within `LOT_CITY_LIST_MATCH_M` of a listed lot are the same lot; the remaining ones and the Lafayette Garage stay in tier 1 with `in_city_lot_list = False` (check before use).
- **Other lots:** property-audit names matching `LOT_NAME_PATTERN` are sorted into tiers: 2 = lots held by the library, schools or property management (`LOT_TIER2_CUSTODY`), 3 = Water and Sewer / Public Health Commission lots (`LOT_TIER3_OWNERS`). Names matching `LOT_EXCLUDE_PATTERN`, police/fire/public-works lots (`LOT_EXCLUDE_CUSTODY`), leased parcels and parcels used by non-city parties are excluded; the QA file lists each with its reason.
- **Merging:** parcels with the same name within `LOT_MERGE_DISTANCE_M` (3 m) form one lot.
- **Capacity (assumptions to vary):** `est_spaces` = the city's count for listed lots, otherwise area ÷ `LOT_SQFT_PER_SPACE` (375 sq ft, the median for the listed lots); `max_ports` = spaces capped at `LOT_MAX_PORTS` (20); lots under `LOT_MIN_SPACES` (2) are dropped. Curb block faces: `max_ports` = spaces capped at `CURB_MAX_PORTS` (4).
- **Curb:** meters (one per space) grouped by street, block and side; the point is the center of the meters. Faces just outside the Boston block groups are assigned to the nearest one within `CURB_SNAP_DISTANCE_M`.
- **Existing chargers:** `station_on_site` and `existing_ports_on_site` count stations within `CANDIDATE_STATION_ON_SITE_M` (30 m) of the lot outline or curb point. 17 of the 32 listed municipal lots already have chargers.
- **Curb coverage:** meters exist only on commercial streets, while the city's curbside program puts chargers on residential streets next to parks, libraries and community centers; treat the curb candidates as business-district curbs only.

### How step 9 measures distances (decision D18, 2026-11-30)
- **Where a block group "is":** its demand point, the population-weighted center of its 2020 Census blocks (computed in step 1 from `census_2020_blocks_suffolk.geojson`). Where that center falls outside an oddly shaped block group (8 cases), the populated block nearest to it is used; block groups with no residents in 2020 (9) use the representative point. Steps 6 and 9 both measure from this point.
- **Distance:** straight line in meters (EPSG:26986), converted to walking with a measured detour factor. Real OpenStreetMap walking routes for 3,026 block group-to-site pairs (`data/raw/osm_walking_route_sample.csv`) are a median 1.30 times the straight line (middle half 1.21–1.40), so `WALK_DETOUR_FACTOR` = 1.30: a walk of W meters counts as a straight line of W ÷ 1.30, and the tables carry `walk_m_est` = `dist_m` × 1.30. With this, straight lines classify 96–99% of pairs the same as real routes. Step 9 stops with an error if the sample's median drifts more than 0.05 from the factor.
- **Walking reach:** `WALK_DISTANCES_M` = 200, 400 and 800 m of walking. The base case `WALK_BASE_M` = 400 m is Boston's own goal (every resident within a 5-minute walk of a public charger, Recharge Boston). 200 m is close to the California Energy Commission's one-eighth-mile "walking-distance charging"; 800 m (10 minutes) is a looser check.
- **Water:** the inner harbor separates East Boston from the rest of the city with no walking link. All 26 straight-line pairs within 1,200 m that cross it are at least 1,240 m by route (by ferry), so none counts as within reach.
- **Stations:** distances go to station sites (step 6's groups of records within 25 m), placed at the average location of their records, with the ports and power open to all at the site.
- **Complete tables:** every block group is paired with every candidate site and every station site, so the optimization can apply any distance cutoff.

### How step 10 builds the final tables (decision D19, 2026-11-30)
- **Grain:** one row per block group per quarter (D5), all 28 quarters kept; 2025–26 rows are flagged, not dropped (`geocode_stable`), because the optimization and ZIP-level checks use them (D11).
- **Over time versus fixed:** EV counts and chargers open at the start of the quarter change every quarter; jobs change by year (2025–26 reuse 2024, `jobs_carried_forward`); the Census survey, buildings, EJ status and 2020 population are fixed. Today's chargers and what is within a walk (steps 6 and 9) are left out of the quarterly table, because they would give a 2021 row information from 2026; they are in `bg_static.gpkg` for the optimization.
- **Targets:** the EV count `TARGET_HORIZONS_Q` (1 and 4) quarters ahead, with the target quarter and `target_usable_next{h}q` (target quarter at or before 2024-Q4, D11). Past EV counts (1 and 4 quarters before) are features.
- **Block groups left out of the block-group model** (`model_block_group = False`, reason in `model_exclusion_reason`; 25 of 581, 1.3% of residents): fewer than `MODEL_MIN_POPULATION` (50) residents (18); no households, only dorms or group housing (3); `fleet_flag` (2); more than `MODEL_MAX_VEHICLES_PER_HOUSEHOLD` (10) vehicles per household in a quarter through 2024, which catches rental and business fleets with few EVs, including Logan Airport (2). Typical block groups have about 1 vehicle per household (99th percentile 3.5; the next highest after the cutoff is 4.7).
- **Rows to model:** `include_in_model` = model block group and quarter through 2024-Q4 (11,120 rows).
- **Validation:** for each year in `VALIDATION_TEST_YEARS` (2023, 2024), train on rows whose target quarter is before that year and test on rows whose target quarter is in it.
- **Fill:** `owner_occupied_share` = 0 for 19 block groups with no residential property in the 2020 inventory (3 of them used by the model, nearly all renters).

## Processed outputs (`data/processed/`, regenerated by `src/processing/`)

A summary per step. Column-by-column tables for every file are in `docs/processed_data_dictionary.md`, and for the final table in `data/final/README.md`; step 11 (`99_checks.py`) fails if any column is missing from these documents.
- `bg_boston.gpkg` (step 1): the 581 2020 block groups within Boston, defined as at least 50% of polygon area inside TIGER place 2507000. Columns include `land_km2`, `water_only`, `boston_overlap_share`, a representative point inside each polygon (`rep_x_m`/`rep_y_m` in EPSG:26986, `rep_lon`/`rep_lat`), the 2020 Census count of people and homes (`pop2020`, `homes2020`, from the 2020 blocks), and the demand point used for all distances (`demand_x_m`/`demand_y_m`, `demand_lon`/`demand_lat`, `demand_point_source`; see D18).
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
- `data/final/panel_bg_quarter.csv` (step 10; committed to Git, about 10 MB, unlike the files in `data/processed/`): the modeling table, one row per block group per quarter (581 × 28 = 16,268; 94 columns). CSV stores no column types, so read `GEOID` as text (`dtype={"GEOID": str}`); step 10 checks that the file reads back identical to the table it wrote. **The full guide and a column-by-column reference (meaning, units, source step, role, blanks) are in `data/final/README.md`**, generated from `src/processing/panel_columns.py`; the list below is a summary. Columns:
  - keys and time: `GEOID`, `quarter`, `quarter_start`, `year`, `quarter_index` (0 = 2020Q1)
  - vehicle census (step 2): `ev_count_adj` (the target measure), `ev_count_obs`, `ev_count_adj_city`, `total_vehicles_adj`, `total_vehicles_obs`, `ev_share_adj`, `ev_share`, `ev_imputed_share` (missing when there are no EVs), `ev_daily_miles_obs`, `geocode_stable`, `fleet_flag`
  - past and future EV counts: `ev_count_adj_lag1q`, `ev_count_adj_lag4q`, `ev_share_adj_lag4q`; for h = 1 and 4: `target_ev_count_next{h}q`, `target_ev_change_next{h}q`, `target_quarter_next{h}q`, `target_usable_next{h}q`
  - chargers open at the start of the quarter (step 6): `stn_n_sites`, `stn_ports_total`, `stn_ports_open_to_all`, `stn_ports_dc_open_to_all`, `stn_power_kw_open_to_all`, `before_main_listing_batch`
  - jobs for the year (step 4): `jobs_year`, `jobs_carried_forward`, `jobs_total`, `jobs_retail`, `jobs_food_lodging`, `jobs_office`, `jobs_health`, `jobs_education`, `job_density_km2`, `jobs_reporting_shift`, and the 2020–24 averages `*_avg_2020_2024`, `job_density_avg_km2`
  - fixed features: `land_km2`, `water_only`, `pop2020`, `homes2020`; Census survey (step 3) `population`, `households`, `housing_units`, `pop_density_km2`, `renter_share`, `single_unit_share`, `small_multiunit_share`, `large_multiunit_share`, `no_vehicle_share`, `median_income`, `income_source`, `income_imputed`, `income_topcoded`, `income_cv`, `zero_population`, `group_quarters_only` (margins of error stay in `acs_bg.parquet`); buildings (step 5) `n_properties`, `n_residential`, `n_commercial`, `n_industrial`, `n_public`, `n_public_housing`, `n_parking_garages`, `floor_area_commercial_sqft`, `floor_area_office_sqft`, `floor_area_retail_food_sqft`, `floor_area_commercial_sqft_per_km2`, `n_commercial_per_km2`, `owner_occupied_share`; EJ (step 7) `is_ej`, `ej_criteria`, `ej_minority`, `ej_income`, `ej_english_isolation`, `ej_criteria_count`, `ej_too_few_residents`
  - model flags: `max_vehicles_per_household`, `model_block_group`, `model_exclusion_reason`, `include_in_model`
- `bg_static.gpkg` (step 10): one row per block group (581) with its outline, for maps and the optimization: demand point, all fixed features and model flags above, chargers today (`stn_now_*`, from step 6), everything in `reach_bg.parquet` (step 9), and EV counts in 2024Q4 (last reliable block-group quarter) and 2026Q4.
- `mvc_zip_quarter.parquet` (step 2): one row per ZIP, quarter and fuel class, for decision D11 (2025–26 used at the ZIP level). Columns: `zip`, `date`, `quarter`, `fuel`, `zip_count` (Boston vehicles with that ZIP, blank ZIPs spread proportionally), `bg_located_in_zip` (located vehicles in Boston block groups, split by area into ZIPs), `bg_adj_in_zip` (the same for the adjusted counts), `zip_factor`, `zip_has_own_baseline`, `fleet_zip`, `geocode_stable`. Postal ZIPs and Census ZIP areas do not line up exactly, so compare a ZIP's change over time (relative to its 2020–24 level), not its count against block-group sums.
- `qa/`: per-step QA summaries and charts.

## Decisions to resolve in analysis
1. Forecast horizon (1 or 4 quarters ahead; step 10 builds both) and the year of demand for the optimization.
2. Public charging dependence and energy-per-mile assumptions.
3. Whether the initial optimization uses only municipal parking lots or also curbside sites.
4. Walking distance, effective charger capacity, costs, and optional minimum service for EJ block groups.
5. Fleet block groups are left out of the block-group model (D19); the demand step still needs a rule for them (exclude, or use their residents only).

## Decision: how to use the vehicle census across 2020–2026 (2026-11-30)
**Read this before building forecasts or demand inputs from `mvc_bg_quarter.parquet`.**

Since early 2025, MassDOT assigns no block group to newly bought or re-registered vehicles, although it still assigns their ZIP code. So **2025–26 block-group values are estimates**: each ZIP's real total, split across its block groups in proportion to older vehicles. The ZIP totals themselves are real. See the geocoding caveat above for the evidence.

1. **Block-group level: use 2020-Q1 to 2024-Q4 only** (`geocode_stable == True`). Train and validate block-group forecasts on these 20 quarters.
2. **Do not train or score on 2025–26 block-group values** (`ev_count_adj` after 2024; see `ev_imputed_share`). Those values come from an allocation assumption, so a model would be rewarded for matching it.
3. **Use 2025–26 at the ZIP and city level:**
   - **Out-of-sample check:** forecast from 2024 to 2025–26, sum the block-group forecasts to ZIPs with `bg_to_zcta.parquet`, and compare with actual ZIP totals, also built by summing `ev_count_adj` to ZIPs. Summed that way, `ev_count_adj` follows each ZIP's real quarter-to-quarter change from the ZIP snapshot, net of the static ZIP/ZCTA mismatch. The exception is ZIP 02128, where the airport fleet is excluded.
   - **Calibration:** scale each ZIP's block-group forecast so it matches the observed 2026 ZIP total.
4. **Optimization demand should use the ZIP-calibrated forecast**, which reflects 2026 levels. Boston EVs grew about 40% from 2024-Q4 to 2026-Q4, so 2024 counts would understate current demand.

Use `ev_count_adj` as the count throughout. Through 2024 it is within a few percent of observed, and it excludes the Logan Airport rental fleet. `_obs` and `_adj_city` are for sensitivity checks only.

## Data caveats

The AFDC export is a current snapshot of public, available stations in all of Massachusetts, not a historical station panel. The `restricted_access` field distinguishes publicly accessible stations from sites limited to patrons such as hotel guests or retail customers. The file was retrieved with records confirmed through 2026-11-22 (`snapshot` in the step 6 outputs). Keep these stations separate from proposed city-owned candidate sites.

The City Property Audit covers owned or rented city property. Step 8 turns it into candidate lots by name rules (D17), but it remains a screening source only; ownership, parcel use, lease status, site geometry, electrical capacity, and installation feasibility need review before optimization.
