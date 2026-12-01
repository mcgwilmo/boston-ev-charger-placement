# Step 1: Forecast EVs per block group

**Goal:** predict how many EVs each block group (a neighborhood of about 1,000 people) will have, and compare
with a simple baseline.

**Files:** `data/final/panel_bg_quarter.csv`: one row per block group per quarter, 2020Q1–2026Q4.

```python
import pandas as pd
df = pd.read_csv("data/final/panel_bg_quarter.csv", dtype={"GEOID": str})   # GEOID must be text
```

## Recipe

1. **Rows:** keep `include_in_model == True` (556 block groups × 2020–24).
2. **Target:** `target_ev_count_next4q` (one year ahead) or `target_ev_count_next1q` (one quarter ahead). Keep
   rows where `target_usable_next4q` (or `_next1q`) is True.
3. **Predictors:** the proposal's features are `ev_count_adj`, `n_residential`, `n_commercial_per_km2`,
   `median_income`, `pop_density_km2`, `job_density_avg_km2`, `stn_ports_open_to_all`. Other useful ones:
   `renter_share`, `single_unit_share`, `no_vehicle_share`, `ev_count_adj_lag4q`. Any column with role `feature`
   in `docs/reference/columns.md` is safe to use; never use `target_*` columns as predictors.
4. **Validation:** test on 2023 (train on targets in 2020–22), then on 2024 (train on targets in 2020–23), using
   `target_quarter_next4q`. Never split rows at random.
5. **Baseline ("recent growth continues"):** `ev_count_adj + (ev_count_adj - ev_count_adj_lag4q)`.
6. **Output for step 2:** the forecast for each block group. For today's level, forecast from the 2024Q4 rows
   and check the growth against real ZIP-code totals (`data/final/zip_quarter.csv`, `fuel == "zev"`, linked to
   block groups by `data/final/bg_to_zip.csv`). Shortcut: `ev_count_adj_2026Q4` in `block_groups.csv`.

## Already decided

- "EV" = battery EVs + plug-in hybrids (the state data cannot separate them).
- Block-group EV counts after 2024 are estimates (the state stopped placing new cars in block groups), so the
  model trains and tests on 2020–24 only. ZIP totals are real through 2026.
- 25 block groups are left out: fewer than 50 residents, dorms only, or fleets such as Logan Airport
  (`model_exclusion_reason`).
- We forecast EVs, not chargers as in the proposal: today's chargers mostly show where businesses chose to
  build, and stations that closed are missing from the federal list.

## You decide

- One quarter or one year ahead.
- Which regression (the proposal says regularized regression).
