# Step 2 method: from EVs to ports needed

What was built for step 2, the assumptions behind it, and how step 3 should use it. The recipe this follows
is in [`step2_unmet_demand.md`](step2_unmet_demand.md); the decisions it settles are logged in
[`decisions.md`](decisions.md).

**Run:** `python src/step2/unmet_demand.py` from the repo root (about a second). All assumptions are in
[`src/step2/assumptions.py`](../src/step2/assumptions.py).

**Outputs** (`data/final/`):

| file | one row is | use |
|---|---|---|
| `step2_demand_bg.csv` | a block group (581; the 25 excluded ones are blank) | base case, low/high bounds, 2025 check, gaps at 200/400/800 m |
| `step2_scenario_summary.csv` | a scenario | citywide totals, plus how stable the ranking is |
| `step2_parameters.json` | | the exact values used in the last run |

## The calculation

For each block group, per week:

1. **EVs:** step 1 forecast for late 2027 (`raw_count_Lasso`). Late 2025 is reported as a check.
2. **Battery-EV equivalents:** EVs × (63% battery EVs + 37% plug-in hybrids × hybrid relative need).
3. **Public charging energy:** × the public share for the block group's housing mix × 27.4 miles per day ×
   kWh per mile × 7.
4. **Public sessions:** ÷ 20.2 kWh per session.
5. **Ports needed:** ÷ sessions one port handles per week.
6. **Gap:** ports needed − existing open-to-all ports within a 400 m walk × resident credit (0 if negative).

Why sessions and not just electricity: a public Level 2 port is limited by how long cars occupy it, not by
how much power it can deliver. Energy sets how often each car must plug in; port time sets how many cars one
port can serve.

## Assumptions

"Low" and "high" are the ends that give low or high demand for new ports.

| assumption | base | low – high | evidence | why this value |
|---|---|---|---|---|
| Public share of charging, 1-unit homes | 15% | 10–25% | thin | Most have a driveway or garage; they use public chargers mainly while out |
| Public share, 2–9 unit buildings | 50% | 35–65% | thin | Boston's triple-deckers: some driveways, many on-street |
| Public share, 10+ unit buildings | 75% | 60–90% | thin | Under 25% of apartment residents can plug in at home (NREL); some charge at work |
| kWh per mile at the charger | 0.35 | 0.30–0.40 | medium | EPA ratings, plus Boston winters and charging losses |
| Plug-in hybrid need vs battery EV | 50% | 30–70% | thin | Small battery, part of driving on gas; our assumption |
| Sessions per port per week | 20 | 28–14 | medium | NYC curbside pilot: ~19/week system-wide, ~28 at busy chargers |
| Existing port capacity available to residents | 50% | 100–25% | assumption | Visitors and commuters use public ports too |
| kWh per session (fixed) | 20.2 | | medium | NYC pilot: 996,500 kWh / 49,250 sessions |
| Miles per EV per day (fixed) | 27.4 | | strong | State per-vehicle estimates, Boston, 2024 (panel) |
| Plug-in hybrid share (fixed) | 37% | | strong | AFDC, Massachusetts (`src/processing/config.py`) |

Public share by housing type has no direct source for Boston: the direction is well supported, the exact
numbers are ours. The UK DfT survey was checked but had only 45 drivers without off-street parking.

## Results (late 2027, base case)

| | base | low bound | high bound | late 2025 |
|---|---:|---:|---:|---:|
| EVs forecast | 13,642 | 13,642 | 13,642 | 10,193 |
| Public ports needed, citywide | 876 | 361 | 2,010 | 674 |
| Existing ports credited to residents (of 1,881 in Boston) | 941 | 1,881 | 470 | 941 |
| Block groups with a gap over half a port | 306 | 167 | 442 | 285 |
| Top 50 gaps shared with the base case | 50 | 44 | 42 | 40 |

- **Citywide, supply roughly matches demand; the shortfall is about location.** Two-thirds of block groups
  have no public port within a 400 m walk.
- **Totals are uncertain, the ranking much less so.** The bounds move every assumption to one end at once,
  so they are wide (roughly 0.4× to 2.3× the base). Yet 42–44 of the 50 worst gaps stay in the top 50, and
  one-at-a-time changes keep 45–50. Sessions per port is the assumption that moves totals most.
- **Per block group the numbers are small:** median 1.2 ports needed, largest 12.5.

## Notes for step 3

- **Use `ports_needed`, not the gap.** Give each existing station `ports_open_to_all × existing_port_credit`
  capacity (0.5 in the base case) and let the assignment variables share it, as the step 3 guide describes.
  Summing `gap_*` columns double counts stations shared by neighbours.
- **Most gaps have no candidate site within 400 m:** 74% of block groups with a gap, and 32 of the 50 worst.
  At the 400 m limit a large share of demand cannot be served at any budget; compare 800 m, or add sites.
- **Environmental justice:** low-income EJ block groups hold 29% of residents but 15% of the base gap, because
  fewer EVs are forecast there. A demand-only objective will favour richer areas; the planned step 3 scenario
  with minimum service in EJ areas should use `ej_income` (29% of block groups), since `is_ej` covers 82%.
- **Worth a look:** 250250804011 grew from 3 to 40 EVs in 2022–24 (89 estimated in 2026) with 608
  households; it is not fleet-flagged but ranks second.

## Sources

- NYC DOT, *Curbside Level 2 EV Charging Pilot: Evaluation Report* (May 2023):
  https://www.nyc.gov/html/dot/downloads/pdf/curbside-level-2-charging-pilot-evaluation-report.pdf
- Ge et al., NREL, *There's No Place Like Home* (2021), via DOE Fact of the Week #1219:
  https://www.energy.gov/cmei/vehicles/articles/fotw-1219-january-3-2022-residential-parking-options-and-access-electricity
- DOE Fact of the Week #1374, model year 2024 EV efficiency: https://www.energy.gov/node/4847708
- AAA, temperature impacts on EV efficiency (2026):
  https://newsroom.aaa.com/2026/05/aaa-study-reveals-temperature-impacts-on-ev-and-hybrid-performance-efficiency-and-costs
- BCG, *What EV drivers expect from charging stations* (2023):
  https://www.bcg.com/publications/2023/what-ev-drivers-expect-from-charging-stations-for-electric-cars
- UK DfT, *EV driver survey* (2022), checked but not used for values:
  https://assets.publishing.service.gov.uk/media/628f5603d3bf7f037097bd73/dft-ev-driver-survey-summary-report.pdf
- EV WATTS, *Public Charging Station Peak Demand* (typical public Level 2 power 6.6–7.2 kW):
  https://clearesult.com/sites/default/files/2024-05/EV%20Watts%20Whitepaper_Idle%20Charging%20Analysis_Final.pdf

The NREL, AAA, BCG and DOE efficiency figures were taken from summaries; the NYC report and UK survey were
read in full. Check the summarized ones against the originals before citing them in the final report.
