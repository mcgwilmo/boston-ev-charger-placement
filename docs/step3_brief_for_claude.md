# Brief for Claude: build step 3 (charger site optimization)

Give this file to Claude at the start of a session in your copy of this repo. It explains the project, what
steps 1 and 2 produced, and what step 3 must do.

## Context

MIT 15.780 class project (team of four): where should Boston add public EV charging ports, given forecast
EV ownership, limited home charging, candidate sites and a budget? Assumptions are allowed if they are
stated and explained.

1. **Step 1 (done, on `main`):** EV forecast per census block group (581 in Boston, 556 modeled).
2. **Step 2 (done, branch `step2-unmet-demand`):** public Level 2 ports needed per block group.
3. **Step 3 (your task):** a mixed-integer program choosing where to add ports and how many, to minimize
   unmet demand within a budget.

**Before anything else:** `git fetch && git switch step2-unmet-demand`, then work on a new branch from it
(e.g. `step3-optimization`). Do not commit to `main`. Read, in order: `docs/step3_optimization.md` (the
team's model sketch), `docs/step2_method.md` (especially "Notes for step 3"), `docs/decisions.md`.
Read ID columns as text: `pd.read_csv(path, dtype={"GEOID": str})`.

## Inputs (all in `data/final/`)

| file | what to use |
|---|---|
| `step2_demand_bg.csv` | Demand `d_b = ports_needed` (base); `ports_needed_low`/`_high` for bounds; `ports_needed_2025q4` as a check. Rows with `model_block_group == False` are blank: leave them out. Flags: `ej_income`, `is_ej`. |
| `candidate_sites.csv` | 792 sites: `site_id`, `tier` (1 = municipal lots, 2–3 other city lots, 4 = metered curbs), `cost_class` (`surface_lot`, `garage`, `curb`), `max_ports` (20 per lot, 4 per curb), `existing_ports_on_site`. |
| `distances_bg_site.csv` | Block group to candidate site pairs within a 1,600 m walk: `walk_m_est`. |
| `distances_bg_station.csv` | Block group to existing station pairs within 1,600 m. Use rows with `open_to_all == True`; capacity is `ports_open_to_all`. Keep stations just outside Boston (`in_boston == False`): they serve residents near the border. |
| `step2_parameters.json` | `existing_port_credit` (0.5 base) and the other step 2 values. |

Units: `ports_needed` is in **port-equivalents** (weekly public charging sessions ÷ 20 sessions per port).
One new port supplies 1. An existing station supplies `ports_open_to_all × existing_port_credit`.

## Model (from the team's sketch)

Sets: block groups `b`, candidate sites `s`, existing stations `e`. A pair is usable only if
`walk_m_est ≤ L` (walking limit, base 400 m).

- `x_s` integer in `[0, max_ports_s]`: new ports at site `s`. Optional binary `z_s` if a fixed cost per site
  is used (`x_s ≤ max_ports_s · z_s`).
- `y_bs ≥ 0`, `y_be ≥ 0`: capacity of site `s` / station `e` assigned to block group `b` (usable pairs only).
- `u_b ≥ 0`: unmet demand.
- Demand: `Σ_s y_bs + Σ_e y_be + u_b = d_b`.
- Capacity: `Σ_b y_bs ≤ x_s`; `Σ_b y_be ≤ credit · ports_open_to_all_e`.
- Budget: `Σ_s cost_per_port(cost_class_s) · x_s (+ fixed_cost · z_s) ≤ B`.
- Objective: minimize `Σ_b u_b`.

The assignment variables are what stop one port being counted in full for several neighborhoods. Size is
small (about 29,000 usable pairs at most), so PuLP with CBC or HiGHS, or whatever solver the class uses
(e.g. JuMP or Gurobi), should solve each scenario in seconds to minutes.

## Decisions to confirm with the user before building

Present each as a few options with a recommended answer and a short rationale, then let the user choose.

1. **Installation cost per port** for a surface lot, a garage and a curb (needs a cited source), and
   whether to add a fixed cost per site.
2. **Budget levels.** For scale: the city plans 250 curbside chargers over two years.
3. **Scenarios:** site tiers (tier 1 only; tiers 1–3; all including curbs), walking limit (200/400/800 m),
   budgets, demand bounds (low/base/high).
4. **Environmental justice:** whether to add minimum service for `ej_income` block groups (29% of block
   groups; `is_ej` covers 82%, too broad to target). Make it feasible: apply it only where capacity can be
   reached, or as a penalty in the objective.
5. **Residential curbs:** whether to add any, since no public list covers them (the candidates are metered
   business streets).

## Things that will trip you up

- **Do not use the `gap_*` columns as demand.** They subtract nearby ports per neighborhood and so count
  shared stations several times. The model must subtract existing capacity itself through `y_be`.
- **Much demand is unreachable at 400 m:** 74% of block groups with a shortfall, and 32 of the 50 worst,
  have no candidate site within 400 m. Report unreachable demand separately from demand left unmet for lack
  of budget, and compare 800 m.
- **Existing chargers at candidate sites** (`existing_ports_on_site`) are already among the existing
  stations: do not add them again.
- **Low-income areas** hold 29% of residents but 15% of base demand gap, because fewer EVs are forecast
  there. A pure demand objective will favour richer areas; say so in the results.
- Sites are not checked for electrical capacity or layout.

## What done looks like

- Code in `src/step3/` with all assumptions in one settings file, as step 2 does in
  `src/step2/assumptions.py`; runs from the repo root with one command.
- Outputs in `data/final/`: chosen sites and ports per scenario, and unmet demand per block group per
  scenario.
- A scenario table: ports added, money spent, demand covered (%), unmet demand split into unreachable vs
  over budget, share going to `ej_income` areas.
- A short stability check: which sites are chosen in most scenarios (robust picks) and which depend on the
  assumptions.
- Checks: every solve optimal or within a stated gap; budget and `max_ports` respected; assigned capacity
  never exceeds what a site or station has; with a budget of 0 the unmet demand equals the demand left after
  existing stations.
- `docs/step3_method.md` in the style of `docs/step2_method.md`, and the step 3 decisions added to
  `docs/decisions.md`.
