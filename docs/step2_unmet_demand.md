# Step 2: Unmet demand per block group

**Goal:** for each block group, the charging ports its residents need minus the ports already within a short
walk. This "gap" is the demand the optimization tries to cover.

**Files:** [2025 Q4 forecast](../data/final/step2_forecasts_2025q4.csv) (use the raw_count_Lasso column), and `data/final/block_groups.csv` (one row per block group, 581).

Join on GEOID as text. The forecasts cover 556 modeled block groups. Keep the 25 excluded groups unscored.
Use the [2027 Q4 scenario](../data/final/step2_scenario_2027q4.csv) if the analysis calls for a later horizon, with estimated 2026 Q4 origin counts.

## Recipe

1. **EVs:** the step 1 forecast (shortcut: `ev_count_adj_2026Q4`).
2. **EVs that need public charging:** EVs × a share you choose. Residents who rent or live in big apartment
   buildings rarely have a driveway charger: use `renter_share`, `single_unit_share`, `large_multiunit_share`.
3. **Energy needed:** about 30 miles per EV per day (`ev_daily_miles_obs / ev_count_obs` in the panel) × energy
   per mile. Plug-in hybrids are about 37% of EVs and charge less (`PHEV_SHARE_OF_PLUGINS` in
   `src/processing/config.py`).
4. **Ports needed** = energy needed ÷ what one port delivers per day.
5. **Ports already there:** `ports_open_to_all_walk_400m` (within a 5-minute walk; `_200m` and `_800m` too).
6. **Gap** = ports needed − ports already there (0 if negative).

## Already decided

- Walking distance = 1.30 × the straight line from where residents live (measured on real walking routes).
- 400 m (5 minutes) is the base case: Boston's own goal for every resident.
- "Open to all" leaves out Tesla-only, residents-only and fleet chargers.

## You decide (not in the data; cite a source)

- Share of EVs that rely on public charging.
- Energy per mile (kWh per mile) and what one port delivers per day.
- Whether environmental justice areas get a minimum level of service (`is_ej`, `ej_income`).

## Watch out

A station near the edge of a block group also serves its neighbors. Step 2's gap is for ranking and maps; the
optimization (step 3) uses the pair tables so the same ports are not counted twice.
