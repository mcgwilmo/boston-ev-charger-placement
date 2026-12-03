# Big decisions

Made while preparing the data (Alex, 2026-11-30). Most are one setting in `src/processing/config.py`: change it
and rerun `run_all.py`. Raise anything you disagree with in an issue.

## Already decided

| decision | why | setting |
|---|---|---|
| **Forecast EVs, not chargers** (the proposal predicted chargers), then turn EVs into charger need | Today's chargers mostly show where businesses chose to build, and the station list has no history | |
| **Neighborhood = 2020 Census block group**; Boston = the 581 block groups at least half inside the city | The finest level all sources share | `BOSTON_OVERLAP_MIN` |
| **Quarterly, 2020Q1–2026Q4** (the proposal said yearly, 2021–25) | 4 times as many time points | |
| **Train and test on 2020–24 only**; 2025–26 only as ZIP-code totals | Since 2025 the state no longer places new cars in block groups, so block-group counts after 2024 are our estimates | `MVC_GEOCODE_STABLE_THROUGH` |
| **"EV" = battery EVs + plug-in hybrids** | Both need charging; the state data cannot separate them | `EV_FUEL_CLASSES` |
| **EV counts corrected ZIP by ZIP** (`ev_count_adj`) for cars the state did not place in a block group | Keeps Logan Airport's rental fleet out of residents' counts | |
| **25 block groups left out of the model** (1.3% of residents): under 50 residents, dorms only, or fleets | Their EV counts are not residents' cars | `MODEL_*` |
| **Income, population and housing from the Census survey (2020–24)**, the same in every quarter (the proposal used other sources) | Same source and finer areas for every feature | |
| **Jobs: use the 2020–24 averages** | Large employers appear to move when they change their reported address | |
| **Chargers "open to all"** leave out Tesla-only, residents-only and fleet stations; the history is an undercount | A typical driver cannot use them; closed stations are missing | |
| **Candidate sites: 58 city lots and 734 metered curb faces**, at most 20 ports per lot and 4 per curb face | Police, fire and public-works lots are not public; metered curbs are the only public curb list | `LOT_MAX_PORTS`, `CURB_MAX_PORTS` |
| **Walking distance = 1.30 × straight line** from where residents live; **400 m (5 minutes) is the base case**, 200 and 800 m for comparison | 1.30 measured on 3,026 real walking routes; 400 m is Boston's own goal | `WALK_*` |
| **Validation: test on 2023, then 2024** | Tests on years the model has not seen | `VALIDATION_TEST_YEARS` |

## Step 2 decisions (David, 2026-12-02)

Values and sources: [`step2_method.md`](step2_method.md). Settings: `src/step2/assumptions.py`.

| decision | why |
|---|---|
| **Plan for late 2027**; late 2025 as a check | Chargers built in 2027 serve 2027 drivers; the 2025 forecast rests on firmer data |
| **Ports from charging sessions**, not energy alone | A public Level 2 port is limited by time occupied; energy sets how often each car plugs in |
| **Public share of charging set by housing type** (1 unit, 2–9 units, 10+ units) | Ties need to the lack of home charging in apartments, the proposal's core argument |
| **Existing ports count at 50%** for residents (tested at 25% and 100%) | Visitors and commuters use public ports too |
| **Environmental justice: flag in step 2, optional minimum service in step 3** using `ej_income` | Keeps demand estimates honest; `is_ej` covers 82% of block groups, `ej_income` 29% |
| **Excluded block groups stay unscored** (answers open item 5: left out) | Their EV counts are not residents' cars |

## Still open (the team decides)

1. Forecast one quarter or one year ahead.
2. ~~Share of EVs that rely on public charging, energy per mile, and EVs one port serves per day.~~ Set for
   step 2 (above).
3. Installation cost per port (lot, garage, curb) and budget levels.
4. Whether to add residential curbs, which no public list covers.
5. ~~How the demand step treats fleet block groups (left out, or residents only).~~ Left out (above).
6. Whether environmental justice areas get a minimum level of service. Step 2 flags them; step 3 decides.
