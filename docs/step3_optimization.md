# Step 3: Choose sites and ports (optimization)

**Goal:** choose where to add chargers and how many ports at each site, to cover as much of step 2's demand as
possible within a budget.

**Files** (all in `data/final/`):
- `candidate_sites.csv`: 792 places chargers could go (58 city lots, 734 metered curb faces), with `max_ports`,
  `cost_class`, `tier`, `lon`, `lat`.
- `distances_bg_site.csv`: block group to candidate site, `walk_m_est` (meters).
- `distances_bg_station.csv`: block group to existing station site, with its `ports_open_to_all`.
- `block_groups.csv`: demand point and environmental justice flags.

## Model sketch (mixed-integer)

- **Decide:** ports `x[s]` at each site, a whole number from 0 to `max_ports`.
- **Coverage:** a site serves a block group only if `walk_m_est` ≤ the walking limit (400 m base case).
- **No double counting:** each port's capacity is split among the block groups it serves (assignment
  variables), and existing stations' ports count first.
- **Budget:** sum of cost per port (by `cost_class`) × `x[s]` ≤ budget.
- **Objective:** minimize unmet demand.

## Scenarios to compare

- Sites: municipal lots only (`tier == 1`), all city lots (tiers 1–3), lots plus curbs (tier 4).
- Walking limit: 200, 400, 800 m.
- Budget levels, and `max_ports` higher or lower.

## Already decided

- Candidates are city lots (police, fire and public-works lots excluded) and metered curbs.
- At most 20 ports per lot and 4 per curb face; spaces estimated at 375 sq ft where the city does not list them.
- The distance files keep pairs within a 1,600 m walk, twice the longest limit above.

## You decide (not in the data; cite a source)

- Installation cost per port for a surface lot, a garage and a curb.
- Budget levels. For scale: the city plans 250 curbside chargers over two years.

## Watch out

- Metered curbs are on business streets. The city's own curbside chargers go on residential streets, which no
  list covers.
- Sites are not checked for electrical capacity or layout; `existing_ports_on_site` shows chargers already there.
