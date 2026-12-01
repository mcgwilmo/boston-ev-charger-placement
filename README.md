# Boston EV Charger Placement

Group project for estimating where additional public EV charging capacity could best serve Boston residents.

## Project question
Where should Boston add public charging ports, given projected neighborhood EV ownership, limited home-charging access, candidate sites, and an installation budget?

## Working analysis plan
1. Build a block-group panel of Massachusetts Vehicle Census observations and ACS neighborhood characteristics.
2. Forecast EV ownership with regularized/count regression and compare it with a recent-trend baseline using rolling time splits.
3. Convert projected ownership into public charging demand under explicit, sensitivity-tested assumptions about home charging and daily mileage.
4. Compare current station capacity with demand, then optimize municipal parking-lot candidates first; treat curbside sites as an extension after feasibility checks.
5. Report demand served and unmet by site, with an environmental-justice service comparison and sensitivity analysis.

The source proposal does not directly measure household charging access or charging-session demand. Those quantities must remain modeled assumptions, not observed facts. A listed property or meter location is only a candidate, not evidence of installation feasibility.

## Data sources

| Source | Use | Acquisition/status |
|---|---|---|
| [MassDOT Massachusetts Vehicle Census, block-group snapshot](https://geo-massdot.opendata.arcgis.com/datasets/4bf69d191aaf4be68d024819366256a4) | EV counts and estimated daily mileage by fuel class | Raw snapshot committed in `data/raw/` |
| [MassDOT Vehicle Census, ZIP-code snapshot](https://www.arcgis.com/home/item.html?id=f4c2bfbcff9a44cda83a7a1c8e366d6d) and [Census 2020 ZCTAs (TIGERweb)](https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/7) | Same vehicles located by ZIP code. Used to correct block-group counts for vehicles with no block group, and to identify fleets | ZIP snapshot and the ZCTAs around Boston committed in `data/raw/` |
| [U.S. Census ACS 5-year API](https://api.census.gov/data/2024/acs/acs5.html) | Population, income, tenure, housing structure, and vehicle availability | 2024 Suffolk County block-group estimates, their margins of error, and tract-level median income (to fill block groups where income is withheld), committed in `data/raw/` |
| [DOE AFDC / NLR stations API](https://developer.nlr.gov/docs/transportation/alt-fuel-stations-v1/all/) | Existing stations, access, operational status, charging ports | Current public and available Massachusetts EV stations committed in `data/raw/` |
| [MassGIS 2020 Environmental Justice populations](https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/EJ2020/FeatureServer/0) | EJ block-group comparison | Suffolk County EJ block groups (2020 geography) committed in `data/raw/` |
| [Boston City Property Audit (Jan 2026)](https://services.arcgis.com/sFnw0xNflSi8J0uh/ArcGIS/rest/services/City_Property_Audit_January_2026/FeatureServer/0) and [Parking Meters](https://gisportal.boston.gov/arcgis/rest/services/Infrastructure/OpenData/MapServer/9) | Candidate municipal properties and possible curbside locations | Both committed in `data/raw/`. Audit includes owned or rented property; parking meters are a location proxy, not proof of EV installation eligibility. |
| [LEHD LODES8 Workplace Area Characteristics](https://lehd.ces.census.gov/data/lodes/LODES8/ma/wac/) | Jobs by workplace census block (job density) | Massachusetts files for 2020-2024 committed in `data/raw/` |
| [Boston Buildings Inventory](https://data.boston.gov/dataset/boston-buildings-inventory) and [Parcels 2025](https://data.boston.gov/dataset/parcels-2025) | Residential and commercial building counts; parcel polygons to locate buildings | Feb 2020 inventory (owner names removed) and 2025 parcel polygons committed in `data/raw/` |
| [Census 2020 blocks (TIGERweb)](https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/12) | 2020 population and homes per census block, to place each block group's demand point where its residents live | Suffolk County blocks (counts and internal points, no outlines) committed in `data/raw/` |
| [Census TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) and [2020-2010 block-group relationship file](https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.html) | Block-group boundaries and land area, Boston city boundary, 2010-to-2020 block-group matching | 2024 and 2010 Massachusetts block groups, 2024 places, and the Massachusetts rows of the relationship file committed in `data/raw/` |

ACS five-year estimates overlap across release years, so adjacent vintages are not independent annual measurements. The 2024 ACS vintage represents 2020-2024. Suffolk County includes municipalities outside Boston, so the analysis must later spatially filter to the chosen Boston boundary.

## Repository layout

- `data/raw/` source snapshots shared with the team
- `data/processed/` reproducible outputs, intentionally not tracked
- `data/final/` the final modeling table, `panel_bg_quarter.csv` (about 10 MB), committed so teammates can use it without rerunning the pipeline. **Start with `data/final/README.md`**: how to load and use the table, caveats, and every column's meaning, units and role. Read the block-group ID as text, or its leading zeros are lost: `pd.read_csv("data/final/panel_bg_quarter.csv", dtype={"GEOID": str})`. It is regenerated by `run_all.py`; commit it again only when its contents change, because each committed version adds about 10 MB to the repository's history.
- `src/` acquisition and analysis code
- `docs/` decisions and assumptions (`data_dictionary_and_decisions.md`) and what every processed file and column means (`processed_data_dictionary.md`)

## Reproducing downloads

Run `src/download_public_data.ps1` from PowerShell. It downloads only source files missing from `data/raw/`. To download a fresh copy of files that are already there, name them with `-Refresh` (or use `-Refresh all`); the new copy replaces the old one only after it downloads successfully. ACS retrieval needs a Census API key (see `data/README.md` for setup through an untracked `.env` file).

Every download is recorded in `data/raw/download_manifest.csv`: file name, download date, size in bytes, and source (URL and query, never an API key). The checked-in files are dated snapshots, so after a refresh, review what changed (`git diff --stat data/raw`) and rerun the processing before committing.

```powershell
.\src\download_public_data.ps1                         # keys from .env or $env:
.\src\download_public_data.ps1 -CensusApiKey <key>     # or pass keys directly (-NlrApiKey for AFDC)
.\src\download_public_data.ps1 -Refresh massdot_mvc_snapshot_block_group.csv,massdot_mvc_snapshot_zip_code.csv
```

- Works in Windows PowerShell 5.1 and PowerShell 7; no other software is required.
- A full run from an empty `data/raw/` saves about 200 MB. The parcel export (about 50 paged ArcGIS requests) takes several minutes.
- Without a Census key, the ACS step is skipped with a warning and the rest of the downloads still run.
- Some files are processed before saving, so they differ from the raw source:
  - ArcGIS layers (EJ, property audit, parking meters, parcels) are paged through the REST API and saved as GeoJSON in WGS84 (EPSG:4326). Parcels keep only `map_par_id`, with coordinates rounded to six decimals.
  - The Census block-group relationship file is filtered from the national file to Massachusetts.
  - The Buildings Inventory drops the `owner_list` column (owner names) and is rewritten with every field quoted.
  - ACS is checked to be a JSON response before saving, so an invalid key fails instead of saving an error page. The key is not stored in the saved file.

## Processing setup

Processing code is Python 3.12 in `src/processing/`. Create the environment once from the repository root:

```powershell
uv venv --python 3.12 .venv                 # or: py -3.12 -m venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

`requirements.txt` pins the exact package versions the outputs were produced with (pandas 3.1, geopandas 1.2 and so on), so every teammate gets the same results. If you upgrade a package, rerun `run_all.py`, check the QA files, and update the pins.

If the repository sits in a Dropbox folder, mark `.venv` as ignored before installing so Dropbox does not sync it: `Set-Content -Path .venv -Stream com.dropbox.ignored -Value 1`. `.venv/` is gitignored.

- `src/processing/config.py` holds paths, CRS constants, and analysis parameters (Boston overlap rule, EV fuel classes, PHEV share of plug-ins). Change parameters there, not inside step scripts.
- Step scripts are numbered (`01_*.py`, `02_*.py`, ...) and write to `data/processed/` (not tracked). `.venv\Scripts\python src\processing\run_all.py` reruns all steps in order. Processed outputs and their caveats are listed in `docs/data_dictionary_and_decisions.md`.
  - `01_geography.py`: Boston block groups, each with a demand point (the population-weighted center of its 2020 Census blocks, used for all distances), the 2010→2020 crosswalk, and the block group → ZIP (ZCTA) crosswalk
  - `02_mvc.py`: zero-filled block group × quarter vehicle panel, plus ZIP-code totals by quarter (`mvc_zip_quarter.parquet`). **Important:** block-group EV counts after 2024-Q4 are estimates, because MassDOT stopped assigning block groups to new registrations. Train block-group models on 2020–2024 only, and use 2025–26 at the ZIP or city level. See "Decision: how to use the vehicle census" in `docs/data_dictionary_and_decisions.md`.
  - `03_acs.py`: one row per Boston block group with population density, renter share, housing types, share of households with no car, and median income, each with its margin of error. These survey values cover 2020–2024 as a whole, so they stay the same in every quarter. Missing income is filled from the census tract or neighboring block groups (`income_source` says which).
  - `04_lodes.py`: jobs located in each Boston block group for each year 2020–2024, in total and for retail, food and lodging, office, health care and education, plus jobs per km² of land. Some large employers appear to move between block groups when they change the address they report, so the file flags those jumps and also gives each block group's 2020–24 average, which is the recommended input.
  - `05_buildings.py`: property counts by use, commercial, office and retail floor area, parking garages, and estimated homes for each Boston block group, from the February 2020 Buildings Inventory placed on the parcel map. Use the Census survey (`acs_bg.parquet`) rather than this file for home counts and housing type; see decision D14 in the data dictionary.
  - `06_stations.py`: existing public charging stations in and within 1 km of Boston (point file), with ports, power in kW, sites, and flags for stations most drivers cannot use (Tesla-only, residents-only); totals per block group now, within 1 km, and at the start of each quarter (a lower bound, because closed stations are missing). See decision D15.
  - `07_ej.py`: which Boston block groups are environmental justice (EJ) areas, with one column per state criterion (minority, income, English isolation), from the official MassGIS 2020 layer. See decision D16.
  - `08_candidates.py`: candidate sites for new chargers: the city's municipal parking lots (from the Transportation Department's lot list) and other city lots from the Property Audit, sorted into tiers, and curbside block faces from parking meters, each with an assumed maximum number of ports and any chargers already on site. See decision D17.
  - `09_distances.py`: distances from every block group's demand point to every candidate site and every existing station site (straight line, plus an estimated walk = 1.30 × straight line, measured on real walking routes), and what lies within a 200, 400 and 800 m walk of each block group (ports open to all, candidate sites and their maximum ports). The base case is a 400 m walk, Boston's goal of every resident within 5 minutes' walk of a charger. See decision D18.
  - `10_panel.py`: the final tables. `data/final/panel_bg_quarter.csv` has one row per block group per quarter with everything above that changes over time or stays fixed, past EV counts, future EV counts to predict (1 and 4 quarters ahead), and flags for which block groups and rows the model should use. `bg_static.gpkg` has one row per block group with its outline, fixed features, chargers today and what is within a walk, for maps and the optimization. See decision D19.
  - `99_checks.py` (step 11, runs last): checks that the steps agree with each other (same 581 block groups everywhere, totals carried correctly between steps), compares results with published figures (Boston's 2020 population, statewide EV registrations, Boston payroll jobs), and checks that every output file and column is documented. It writes `qa/99_checks.md` and stops `run_all.py` with an error if any check fails.
- `src/checks/walking_route_sample.py` (run by hand, not by `run_all.py`): fetches real walking distances from the public OpenStreetMap router for a sample of block groups, to check the 1.30 detour factor. Its output is committed as `data/raw/osm_walking_route_sample.csv`.
- Distances and areas are computed in EPSG:26986 (Massachusetts State Plane, meters); saved geometries use EPSG:4326. Block-group, block, and parcel IDs are kept as strings.

## Team workflow

Use issues for questions and tasks, and pull requests for analysis changes. The listed public source snapshots are committed so every teammate starts from the same data. Do not commit API keys or personal information.





