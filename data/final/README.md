# Shared tables

Everything the next steps need, as CSV. Which table each step uses, and how: the step guides linked from the
main README. Every column: `docs/reference/columns.md`. Read ID columns (`GEOID`, `ZCTA5`, `zip`, `parcels`) as
text.

| table | one row is | step |
|---|---|---|
| `panel_bg_quarter.csv` | a block group in a quarter, 2020Q1–2026Q4 | 1 |
| `zip_quarter.csv` | a ZIP code, quarter and fuel type (real totals) | 1 |
| `bg_to_zip.csv` | a block group and a ZIP area it overlaps | 1 |
| `block_groups.csv` | a block group: fixed features, chargers today, what is within a walk | 2, 3 |
| `candidate_sites.csv` | a place a charger could go | 3 |
| `distances_bg_site.csv` | a block group and a candidate site within a 1,600 m walk | 3 |
| `distances_bg_station.csv` | a block group and an existing station site within a 1,600 m walk | 3 |
| `step2_demand_bg.csv` | a block group: ports needed (base, low, high, 2025) and gaps | 3 |
| `step2_scenario_summary.csv` | a step 2 scenario: citywide totals and ranking stability | 3 |

These files are rewritten by `src/processing/run_all.py`; commit them again only when they change. The
`step2_*` files are written by `src/step2/unmet_demand.py` instead (method: `docs/step2_method.md`).

Step 3's prototype optimizer reads `step2_demand_bg.csv`, `candidate_sites.csv`, and both distance tables.
Run `python3 optimize_sites.py` from the repository root. It writes the selected sites and ports to
`step3_selected_sites.csv`, unmet demand by modeled block group to `step3_unmet_demand_bg.csv`, and a map to
`step3_optimization_map.png`. The initial settings are documented at the top of the script. It uses
`gurobipy` and requires an unrestricted academic or commercial Gurobi license; a size-limited license
may not be able to solve the full model.
