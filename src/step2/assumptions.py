"""Step 2 assumptions: every number that turns EVs into charging ports lives here.

Each value has a base case and a low/high range. "Low" and "high" mean low or high
*demand* for public ports, so for port capacity and existing-port credit the
direction is reversed. Sources and evidence strength are in docs/step2_method.md.
Change a value here and rerun `python src/step2/unmet_demand.py`.
"""

# --- Which forecast ------------------------------------------------------------
# Decision 1: plan for late 2027; late 2025 is the conservative check.
FORECAST_FILES = {
    "2027Q4": "step2_scenario_2027q4.csv",   # base horizon (origin counts estimated)
    "2025Q4": "step2_forecasts_2025q4.csv",  # check (origin counts observed)
}
BASE_HORIZON = "2027Q4"
FORECAST_COLUMN = "raw_count_Lasso"  # the repo's default step 1 model

# --- Assumptions (base, low-demand end, high-demand end) -------------------------
ASSUMPTIONS = {
    # Decision 3: share of a car's charging energy that comes from public chargers,
    # by the building type of the owner's home (ACS shares in block_groups.csv).
    # Evidence: thin. NREL (2021) finds under 25% of apartment residents have or
    # could get a plug at their parking; garages mostly do. Exact values are ours.
    "public_share_single_unit": {"base": 0.15, "low": 0.10, "high": 0.25},
    "public_share_small_multi": {"base": 0.50, "low": 0.35, "high": 0.65},  # 2-9 units
    "public_share_large_multi": {"base": 0.75, "low": 0.60, "high": 0.90},  # 10+ units

    # Electricity per mile at the charger, year-round in Boston.
    # Evidence: medium. EPA ratings ~0.24-0.46 kWh/mi for midsize EVs (more for SUVs),
    # AAA (2026) -36% efficiency at 20F, plus charging losses.
    "kwh_per_mile": {"base": 0.35, "low": 0.30, "high": 0.40},

    # Public charging need of a plug-in hybrid relative to a battery EV.
    # Evidence: thin (our assumption: small battery, part of driving on gas).
    "phev_relative_need": {"base": 0.50, "low": 0.30, "high": 0.70},

    # Sessions one public Level 2 port handles per week.
    # Evidence: medium. NYC DOT curbside pilot (2023): busy chargers >120 sessions/month
    # (~28/week); system plugged in 34% of the time with ~3 h median sessions (~19/week).
    "sessions_per_port_week": {"base": 20, "low": 28, "high": 14},

    # Decision 4: share of an existing public port's capacity available to residents
    # (visitors and commuters use the rest). Our assumption, not sourced.
    "existing_port_credit": {"base": 0.50, "low": 1.00, "high": 0.25},
}

# --- Fixed inputs (not varied) ----------------------------------------------------
# Energy delivered per public Level 2 session: NYC pilot, 996,500 kWh / 49,250 sessions.
KWH_PER_SESSION = 20.2
# Share of plug-ins that are plug-in hybrids in Massachusetts (src/processing/config.py).
PHEV_SHARE = 0.37
# Miles per EV per day: computed from the panel (2024, citywide) in unmet_demand.py.
MILES_YEAR = 2024

# Walking limits reported (meters). 400 m is Boston's goal and the base case.
WALK_LIMITS = [200, 400, 800]
BASE_WALK = 400
