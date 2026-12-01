"""Definitions of every column in data/final/panel_bg_quarter.csv.

Step 10 writes these into the column table of docs/reference/columns.md and stops with an error if the table and
this list ever disagree (a column without a definition, or a definition for a column that no longer exists).
When you add, rename or remove a column in 10_panel.py, update this list.

Each entry: (column, meaning, units, source step, how often it changes, role).
Roles:
  key     - identifies the row
  target  - what a model predicts; never use as a feature
  feature - can be used to predict
  alt     - an alternative version of another column, for sensitivity checks; do not use both together
  flag    - says which rows or block groups to use; not a feature
  info    - describes the data or how it was built; not a feature
"""

Q, Y, F = "every quarter", "every year", "fixed"

COLUMNS = [
    # --- Keys and time -------------------------------------------------------------------------------
    ("GEOID", "2020 Census block group ID (12 digits: state 25, county 025, tract, block group). Read as text.", "", "1", F, "key"),
    ("quarter", "Quarter of the row, e.g. 2020Q1.", "", "2", Q, "key"),
    ("quarter_start", "First day of the quarter (the vehicle census counts vehicles on this date).", "date", "2", Q, "key"),
    ("year", "Calendar year of the quarter.", "", "10", Q, "key"),
    ("quarter_index", "Quarters since 2020Q1 (0 = 2020Q1, 27 = 2026Q4); handy for trends.", "quarters", "10", Q, "feature"),

    # --- Vehicle census ------------------------------------------------------------------------------
    ("ev_count_adj", "EVs (battery electric plus plug-in hybrid) registered in the block group, corrected for vehicles the state did not place in a block group (ZIP-based correction). The main EV measure. After 2024Q4 it is an estimate (see caveats).", "vehicles", "2", Q, "feature"),
    ("ev_count_obs", "EVs the state placed in this block group, with no correction. Undercounts from 2022, badly after 2024.", "vehicles", "2", Q, "alt"),
    ("ev_count_adj_city", "EVs corrected with a single citywide factor instead of ZIP by ZIP (first version; spreads airport rental fleets onto homes in 2022-24).", "vehicles", "2", Q, "alt"),
    ("total_vehicles_adj", "All registered vehicles (gas, hybrid and EV), corrected the same way as ev_count_adj.", "vehicles", "2", Q, "feature"),
    ("total_vehicles_obs", "All registered vehicles the state placed in this block group, no correction.", "vehicles", "2", Q, "alt"),
    ("ev_share_adj", "ev_count_adj / total_vehicles_adj. Blank when the block group has no vehicles.", "share 0-1", "2", Q, "feature"),
    ("ev_share", "ev_count_obs / total_vehicles_obs (uncorrected). Biased low after 2024, because EVs lost their block group faster than other cars.", "share 0-1", "2", Q, "alt"),
    ("ev_imputed_share", "Share of ev_count_adj that comes from the correction rather than from vehicles the state placed here: 1 - ev_count_obs / ev_count_adj. Blank when there are no EVs.", "share 0-1", "2", Q, "info"),
    ("ev_daily_miles_obs", "Total estimated miles driven per day by all the EVs the state placed here (a total, not per vehicle; about 30 miles per EV).", "miles per day", "2", Q, "feature"),
    ("geocode_stable", "True for 2020Q1-2024Q4, when the state placed nearly all vehicles in a block group. Block-group counts after that are estimates.", "", "2", Q, "flag"),
    ("fleet_flag", "True for block groups with at least 100 EVs, or a jump of 50 EVs in one quarter, in 2020-24: likely fleets registered at a business address.", "", "2", F, "flag"),

    # --- Chargers open at the start of the quarter -----------------------------------------------------------
    ("stn_n_sites", "Charging sites inside the block group open at the start of the quarter (records within 25 m count as one site).", "sites", "6", Q, "feature"),
    ("stn_ports_total", "Charging ports inside the block group open at the start of the quarter, including ones most drivers cannot use.", "ports", "6", Q, "feature"),
    ("stn_ports_open_to_all", "Ports open at the start of the quarter that any driver can use (leaves out Tesla-only, residents-only, fleet and approval-only stations).", "ports", "6", Q, "feature"),
    ("stn_ports_dc_open_to_all", "Of those, fast-charging (DC) ports.", "ports", "6", Q, "feature"),
    ("stn_power_kw_open_to_all", "Total charging power of the ports open to all.", "kW", "6", Q, "feature"),
    ("before_main_listing_batch", "True for quarters up to 2021Q1. Many stations were added to the federal list on 2021-01-27, so charger counts before then are too low.", "", "6", Q, "flag"),

    # --- Jobs ----------------------------------------------------------------------------------------------
    ("jobs_year", "Year of the jobs data used for this row (2025 and 2026 rows use 2024, the latest published).", "year", "4", Y, "info"),
    ("jobs_carried_forward", "True when the jobs columns repeat 2024 because later years are not published yet.", "", "4", Y, "flag"),
    ("jobs_total", "Jobs located in the block group (all workplaces; self-employed not counted).", "jobs", "4", Y, "feature"),
    ("jobs_retail", "Retail jobs.", "jobs", "4", Y, "feature"),
    ("jobs_food_lodging", "Restaurant, bar and hotel jobs.", "jobs", "4", Y, "feature"),
    ("jobs_office", "Finance, insurance and professional-services jobs (typical office work).", "jobs", "4", Y, "feature"),
    ("jobs_health", "Health care and social assistance jobs.", "jobs", "4", Y, "feature"),
    ("jobs_education", "Education jobs.", "jobs", "4", Y, "feature"),
    ("job_density_km2", "jobs_total / land area. Blank for the water-only block group.", "jobs per km2", "4", Y, "feature"),
    ("jobs_reporting_shift", "True when jobs jumped or fell by at least 3,000 and 25% in one year, which is usually an employer changing the address it reports, not a real move. Prefer the 2020-24 averages.", "", "4", Y, "flag"),

    # --- Fixed: geography and 2020 Census --------------------------------------------------------------------
    ("land_km2", "Land area (water excluded).", "km2", "1", F, "feature"),
    ("water_only", "True for the one block group with no land (harbor water).", "", "1", F, "flag"),
    ("pop2020", "Residents counted in the 2020 Census.", "people", "1", F, "feature"),
    ("homes2020", "Homes (housing units) counted in the 2020 Census.", "homes", "1", F, "feature"),

    # --- Fixed: Census survey 2020-24 ------------------------------------------------------------------------
    ("population", "Residents, 2020-24 Census survey (American Community Survey) estimate.", "people", "3", F, "feature"),
    ("households", "Occupied homes (households), 2020-24 survey.", "households", "3", F, "feature"),
    ("housing_units", "All homes, occupied or not, 2020-24 survey.", "homes", "3", F, "feature"),
    ("pop_density_km2", "population / land area. Blank for the water-only block group.", "people per km2", "3", F, "feature"),
    ("renter_share", "Share of households that rent. Blank where there are no households.", "share 0-1", "3", F, "feature"),
    ("single_unit_share", "Share of homes in one-unit buildings (detached and row houses): a rough sign of driveway or garage access for home charging. Blank where there are no homes.", "share 0-1", "3", F, "feature"),
    ("small_multiunit_share", "Share of homes in buildings with 2-9 units.", "share 0-1", "3", F, "feature"),
    ("large_multiunit_share", "Share of homes in buildings with 10 or more units.", "share 0-1", "3", F, "feature"),
    ("no_vehicle_share", "Share of households with no car.", "share 0-1", "3", F, "feature"),
    ("median_income", "Median household income. Where the survey withheld it, filled from the census tract or neighboring block groups (see income_source); capped at 250,001.", "dollars per year", "3", F, "feature"),
    ("income_source", "Where median_income comes from: block_group (own estimate), tract, neighbors, or none_no_households.", "", "3", F, "info"),
    ("income_imputed", "True when median_income was filled from the tract or neighbors.", "", "3", F, "flag"),
    ("income_topcoded", "True when median_income is at the survey's cap (250,000 or more).", "", "3", F, "flag"),
    ("income_cv", "Uncertainty of the block group's own income estimate (standard error / estimate; above 0.30 means use with caution). Blank where income was filled or capped.", "ratio", "3", F, "info"),
    ("zero_population", "True when the survey finds no residents.", "", "3", F, "flag"),
    ("group_quarters_only", "True when residents live only in dorms, nursing homes or similar, with no households.", "", "3", F, "flag"),

    # --- Fixed: buildings (February 2020 inventory) ---------------------------------------------------------
    ("n_properties", "Properties listed in the February 2020 buildings inventory. Can be fractional where a property was split across block groups.", "properties", "5", F, "feature"),
    ("n_residential", "Residential properties.", "properties", "5", F, "feature"),
    ("n_commercial", "Commercial properties.", "properties", "5", F, "feature"),
    ("n_industrial", "Industrial properties.", "properties", "5", F, "feature"),
    ("n_public", "Properties the inventory classes as public or institutional.", "properties", "5", F, "feature"),
    ("n_public_housing", "Boston Housing Authority properties.", "properties", "5", F, "feature"),
    ("n_parking_garages", "Parking garages.", "garages", "5", F, "feature"),
    ("floor_area_commercial_sqft", "Floor area of commercial and industrial buildings.", "sq ft", "5", F, "feature"),
    ("floor_area_office_sqft", "Floor area of office buildings.", "sq ft", "5", F, "feature"),
    ("floor_area_retail_food_sqft", "Floor area of shops, restaurants and supermarkets.", "sq ft", "5", F, "feature"),
    ("floor_area_commercial_sqft_per_km2", "floor_area_commercial_sqft / land area. Blank for the water-only block group.", "sq ft per km2", "5", F, "feature"),
    ("n_commercial_per_km2", "n_commercial / land area. Blank for the water-only block group.", "properties per km2", "5", F, "feature"),
    ("owner_occupied_share", "Share of residential properties where the owner lives (0 where the inventory has no homes). renter_share is the better measure of home ownership.", "share 0-1", "5", F, "feature"),

    # --- Fixed: environmental justice ------------------------------------------------------------------------
    ("is_ej", "True if the state lists the block group as an environmental justice population (2020).", "", "7", F, "feature"),
    ("ej_criteria", "Criteria met: M = minority, I = income, E = English isolation (e.g. MI). Blank when not EJ.", "", "7", F, "info"),
    ("ej_minority", "Meets the minority criterion.", "", "7", F, "feature"),
    ("ej_income", "Meets the income criterion (median income at most 65% of the state's). A stricter EJ definition.", "", "7", F, "feature"),
    ("ej_english_isolation", "Meets the English-isolation criterion.", "", "7", F, "feature"),
    ("ej_criteria_count", "Number of criteria met (0-3).", "count", "7", F, "feature"),
    ("ej_too_few_residents", "True for non-EJ block groups with fewer than 50 residents, which the state does not judge.", "", "7", F, "flag"),

    # --- Fixed: 5-year job averages ----------------------------------------------------------------------------
    ("jobs_total_avg_2020_2024", "Average of jobs_total over 2020-24. Recommended over the yearly value, because it smooths employers' address changes.", "jobs", "4", F, "feature"),
    ("jobs_retail_avg_2020_2024", "Average retail jobs, 2020-24.", "jobs", "4", F, "feature"),
    ("jobs_food_lodging_avg_2020_2024", "Average restaurant, bar and hotel jobs, 2020-24.", "jobs", "4", F, "feature"),
    ("jobs_office_avg_2020_2024", "Average office jobs, 2020-24.", "jobs", "4", F, "feature"),
    ("jobs_health_avg_2020_2024", "Average health care jobs, 2020-24.", "jobs", "4", F, "feature"),
    ("jobs_education_avg_2020_2024", "Average education jobs, 2020-24.", "jobs", "4", F, "feature"),
    ("job_density_avg_km2", "jobs_total_avg_2020_2024 / land area. Blank for the water-only block group.", "jobs per km2", "4", F, "feature"),

    # --- Which block groups the model uses ------------------------------------------------------------------------
    ("max_vehicles_per_household", "Most vehicles per household in any quarter of 2020-24 (typical: about 1). Above 10 means a rental or business fleet. Blank where there are no households.", "vehicles per household", "10", F, "info"),
    ("model_exclusion_reason", "Why the block group is left out of the block-group model; blank when it is used.", "", "10", F, "info"),
    ("model_block_group", "True for the 556 block groups the block-group model should use.", "", "10", F, "flag"),

    # --- Past and future EV counts --------------------------------------------------------------------------------
    ("ev_count_adj_lag1q", "ev_count_adj one quarter earlier. Blank in 2020Q1.", "vehicles", "10", Q, "feature"),
    ("ev_count_adj_lag4q", "ev_count_adj four quarters (one year) earlier. Blank in 2020.", "vehicles", "10", Q, "feature"),
    ("ev_share_adj_lag4q", "ev_share_adj four quarters earlier. Blank in 2020.", "share 0-1", "10", Q, "feature"),
    ("target_ev_count_next1q", "ev_count_adj one quarter later: a value to predict. Blank in 2026Q4.", "vehicles", "10", Q, "target"),
    ("target_quarter_next1q", "The quarter that target_ev_count_next1q refers to.", "", "10", Q, "info"),
    ("target_ev_change_next1q", "target_ev_count_next1q - ev_count_adj: growth over the next quarter, an alternative value to predict.", "vehicles", "10", Q, "target"),
    ("target_usable_next1q", "True when the one-quarter-ahead target falls in 2020-24 (later block-group counts are estimates, so do not train or test on them).", "", "10", Q, "flag"),
    ("target_ev_count_next4q", "ev_count_adj four quarters (one year) later: a value to predict. Blank in 2026.", "vehicles", "10", Q, "target"),
    ("target_quarter_next4q", "The quarter that target_ev_count_next4q refers to.", "", "10", Q, "info"),
    ("target_ev_change_next4q", "target_ev_count_next4q - ev_count_adj: growth over the next year.", "vehicles", "10", Q, "target"),
    ("target_usable_next4q", "True when the one-year-ahead target falls in 2020-24.", "", "10", Q, "flag"),
    ("include_in_model", "True for rows to use in block-group modeling: a model block group and a quarter in 2020-24 (11,120 rows). Combine with target_usable_next1q or _next4q.", "", "10", Q, "flag"),
]
