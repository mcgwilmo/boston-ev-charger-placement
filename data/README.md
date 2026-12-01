# Data sources and files

## Sources

Every source used, what it is for, and what is committed. All raw files are in `raw/`, so the tables can be
rebuilt without downloading anything (`docs/reference/rebuilding.md`).

| Source | Use | Acquisition/status |
|---|---|---|
| [MassDOT Massachusetts Vehicle Census, block-group snapshot](https://geo-massdot.opendata.arcgis.com/datasets/4bf69d191aaf4be68d024819366256a4) | EV counts and estimated daily mileage by fuel class | Raw snapshot committed in `data/raw/` |
| [MassDOT Vehicle Census, ZIP-code snapshot](https://www.arcgis.com/home/item.html?id=f4c2bfbcff9a44cda83a7a1c8e366d6d) and [Census 2020 ZCTAs (TIGERweb)](https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/7) | Same vehicles located by ZIP code. Used to correct block-group counts for vehicles with no block group, and to identify fleets | ZIP snapshot and the ZCTAs around Boston committed in `data/raw/` |
| [U.S. Census ACS 5-year API](https://api.census.gov/data/2024/acs/acs5.html) | Population, income, tenure, housing structure, and vehicle availability | 2024 Suffolk County block-group estimates, their margins of error, and tract-level median income (to fill block groups where income is withheld), committed in `data/raw/` |
| [DOE AFDC / NLR stations API](https://developer.nlr.gov/docs/transportation/alt-fuel-stations-v1/all/) | Existing stations, access, operational status, charging ports | Current public and available Massachusetts EV stations committed in `data/raw/` |
| [MassGIS 2020 Environmental Justice populations](https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/EJ2020/FeatureServer/0) | EJ block-group comparison | Suffolk County EJ block groups (2020 geography) committed in `data/raw/` |
| [Boston City Property Audit (Jan 2026)](https://services.arcgis.com/sFnw0xNflSi8J0uh/ArcGIS/rest/services/City_Property_Audit_January_2026/FeatureServer/0) and [Parking Meters](https://gisportal.boston.gov/arcgis/rest/services/Infrastructure/OpenData/MapServer/9) | Candidate municipal properties and possible curbside locations | Both committed in `data/raw/`. Audit includes owned or rented property; parking meters are a location proxy, not proof of EV installation eligibility. |
| [Boston Transportation Department municipal parking lots](https://gis.boston.gov/arcgis/rest/services/BTD/Cartegraph_BTD_readonly/FeatureServer/35) | The city's own list of municipal lots, with space counts: the main candidate sites | 36 lots committed in `data/raw/` |
| [LEHD LODES8 Workplace Area Characteristics](https://lehd.ces.census.gov/data/lodes/LODES8/ma/wac/) | Jobs by workplace census block (job density) | Massachusetts files for 2020-2024 committed in `data/raw/` |
| [Boston Buildings Inventory](https://data.boston.gov/dataset/boston-buildings-inventory) and [Parcels 2025](https://data.boston.gov/dataset/parcels-2025) | Residential and commercial building counts; parcel polygons to locate buildings | Feb 2020 inventory (owner names removed) and 2025 parcel polygons committed in `data/raw/` |
| [Census 2020 blocks (TIGERweb)](https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/12) | 2020 population and homes per census block, to place each block group's demand point where its residents live | Suffolk County blocks (counts and internal points, no outlines) committed in `data/raw/` |
| [Census TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) and [2020-2010 block-group relationship file](https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.html) | Block-group boundaries and land area, Boston city boundary, 2010-to-2020 block-group matching | 2024 and 2010 Massachusetts block groups, 2024 places, and the Massachusetts rows of the relationship file committed in `data/raw/` |
| [OpenStreetMap walking routes](https://routing.openstreetmap.de/) (public router, foot profile) | Real walking distances for a sample of block group-to-site pairs, to measure how much longer a walk is than a straight line (1.30) | 3,033 pairs committed in `data/raw/`, made by `src/checks/walking_route_sample.py` |

ACS five-year estimates overlap across release years, so adjacent vintages are not independent annual measurements. The 2024 ACS vintage represents 2020-2024. Suffolk County includes municipalities outside Boston, so the analysis must later spatially filter to the chosen Boston boundary.

## Where the data lives

- `raw/`: source snapshots, committed so every teammate uses the same versions. `raw/download_manifest.csv`
  records each file's download date, size and source (URL and query; API keys are never stored). Files
  downloaded before the manifest existed (2026-11-30) carry the date from the project log and a note saying so.
- `processed/`: outputs of each processing step, not committed (`run_all.py` makes them). Described in
  `docs/reference/processed_data_dictionary.md`.
- `final/`: the shared tables, one set per step of the proposal, committed. Start with the main README.

To download fresh copies of the sources, run `src/download_public_data.ps1` (details in `docs/reference/rebuilding.md`).
It skips files already in `raw/`; use `-Refresh <file names>` (or `-Refresh all`) to replace them.

## API keys

ACS retrieval requires a Census API key; request one at https://api.census.gov/data/key_signup.html. The script reads keys from a `.env` file at the repository root, which is ignored by Git:

```
CENSUS_API_KEY=your_key_here
NLR_API_KEY=
```

A `-CensusApiKey` / `-NlrApiKey` parameter or a `$env:CENSUS_API_KEY` / `$env:NLR_API_KEY` session variable takes precedence over `.env`. Never commit a key. The AFDC/NLR download uses the documented `DEMO_KEY` when `NLR_API_KEY` is empty; a registered key from https://developer.nlr.gov/signup/ is only needed for repeated queries.

## Raw files (download dates are in `raw/download_manifest.csv`)

- `raw/massdot_mvc_snapshot_block_group.csv` — MassDOT MVC block-group snapshot (42.5 MB). The source has quarterly records from 2020-01-01 through 2026-10-01 and fuel classes `Hybrid`, `Not Advanced`, and `Zero-Emission`. `Zero-Emission` includes battery EVs and plug-in hybrids; see `docs/reference/data_dictionary_and_decisions.md`. `BLOCKGROUP` uses 2020 Census block groups (all 672 Suffolk IDs match the 2024 ACS). `MUNICIPALITY` is the garaging municipality. Filter to Boston spatially using block groups, and use `MUNICIPALITY` only for city totals. Many vehicles have a blank `BLOCKGROUP`, increasingly so after 2024; see the geocoding caveat in the data dictionary.
- `raw/afdc_public_ev_stations_ma.geojson` — 4,653 currently available, public EV charging stations in Massachusetts from the official NLR/DOE AFDC API (14.6 MB). The query filters `fuel_type=ELEC`, `access=public`, `status=E`; retain `restricted_access` because public stations can still be restricted to patrons of a host business. This is a current snapshot, not historical station coverage.
- `raw/massgis_ej2020_suffolk.geojson` — official MassGIS 2020 Environmental Justice Populations layer (`AGOL/EJ2020` on the state map server), Suffolk County only: 548 block groups (0.9 MB). Uses 2020 block-group IDs (`GEOID`). Lists only EJ block groups; `EJ_CRITERIA` combines M (minority), I (income), E (English isolation).
- `raw/massgis_2020_ej_boston.geojson` — superseded; kept only for the comparison in step 7. 428 Boston features from a regional planning agency's copy of an EJ layer (1.3 MB). Despite the name, `GEOID10` holds 2010 block-group IDs and the shapes are 2010 block groups.
- `raw/boston_city_property_audit_2026.geojson` — 2,910 features from the January 2026 City Property Audit (3.5 MB). The source includes city-owned or rented properties; determine which entries are municipal lots that can be candidates.
- `raw/boston_municipal_parking_lots.geojson` — the Boston Transportation Department's layer of city-owned municipal parking lots (36 records, 32 with outlines; 1,375 spaces). Fields: `lotnumber`, address, `neighborhood`, `ward`, `numberofspaces`. The authoritative list of municipal lots for step 8.
- `raw/boston_parking_meters.geojson` — 6,955 current parking-meter features (7.2 MB). These are a possible curbside screening layer, not an inventory of locations cleared for charger installation.

- `raw/acs_2024_suffolk_block_groups.json` — 2024 ACS 5-year extract for 681 Suffolk County block groups (0.1 MB). The 2020-2024 estimate period overlaps MVC quarters and is not an annual observation. Suffolk County includes areas outside Boston; use the Boston place boundary to filter its block groups. Median income (`B19013_001E`) is a negative annotation code (e.g. `-666666666`) for 129 block groups; treat these as missing. Fields are listed in `docs/reference/data_dictionary_and_decisions.md`.
- `raw/acs_2024_suffolk_block_groups_moe.json` — margins of error for the same block groups and variables (each `_E` estimate has an `_M` twin; 0.1 MB). The true value lies within estimate ± margin with 90% confidence. Negative values are Census codes (e.g. `-222222222`, too few responses to compute a margin), not data.
- `raw/acs_2024_suffolk_tracts_income.json` — 2024 ACS 5-year median household income and its margin of error for the 235 Suffolk County census tracts (a tract holds a few block groups; 0.01 MB). Used to fill block groups whose own median income is withheld.
- `raw/tiger_2024_ma_block_groups.zip` — Census TIGER/Line 2024 Massachusetts block-group shapefile (8.8 MB). 2020-vintage geography matching ACS 2024, LODES8, and the MVC. `ALAND` is land area in square meters, for density features.
- `raw/tiger_2010_ma_block_groups.zip` — Census TIGER/Line 2010 Massachusetts block-group shapefile (7.8 MB), for 2010-vintage sources such as the Buildings Inventory's census tracts.
- `raw/tiger_2024_ma_places.zip` — Census TIGER/Line 2024 Massachusetts places (1.2 MB). Boston is `GEOID` `2507000`.
- `raw/census_bg2020_bg2010_relationship_ma.txt` — Census 2020-to-2010 block-group relationship file (0.9 MB), pipe-delimited, filtered from the national file to rows whose 2020 block group is in Massachusetts. `AREALAND_PART` supports area-weighted allocation between vintages.
- `raw/lodes8_ma_wac_S000_JT00_{2020..2024}.csv.gz` — LEHD LODES8 Workplace Area Characteristics, all jobs (about 1.2 MB each). One row per 2020 census block with jobs; the first 12 digits of `w_geocode` are the block-group GEOID and `C000` is total jobs. 2024 is the latest release.
- `raw/boston_buildings_inventory_2020.csv` and `raw/boston_buildings_inventory_fields.csv` — Analyze Boston Buildings Inventory (February 2020 snapshot, 98,930 rows, 65 MB) and its field definitions. The download script drops the `owner_list` column so owner names are not stored; `own_occ` (owner-occupied Y/N) is kept. Rows have no coordinates: join `pid_long` to the parcels' `map_par_id`. `pid_long` lost its leading zero for wards 01–09, so pad it to 10 digits first (99.1% then match, against 70% as stored); fall back to `census_tract_number` (2010 tract) otherwise. A single snapshot, so building features do not vary by year.
- `raw/boston_parcels_2025.geojson` — Boston 2025 parcel polygons (98,510 features, 43 MB) with `map_par_id` only, coordinates rounded to six decimal places. Used to locate buildings, not as a candidate-site layer.
- `raw/massdot_mvc_snapshot_zip_code.csv` — MassDOT MVC ZIP-code snapshot (10.4 MB): the same vehicles and quarters as the block-group file, located by `ZIPCODE`, with a `VEHICLEUSE` field (Passenger, Commercial, Municipal, State). `DAILYVMT` is a row total. About 1% of Boston vehicles have a blank ZIP after 2024, vs 50–65% with a blank block group. Used in `02_mvc.py` to correct block-group counts.
- `raw/census_2020_blocks_suffolk.geojson` — 2020 Census blocks in Suffolk County from TIGERweb (7,280 blocks, 1.2 MB), with no outlines: `GEOID` (15 digits; the first 12 are the block group), `POP100` (2020 population), `HU100` (2020 homes), `AREALAND`, and the block's internal point (`INTPTLAT`, `INTPTLON`). The populations sum to the official Suffolk total (797,936). Used in step 1 to place each block group's demand point where its residents live.
- `raw/osm_walking_route_sample.csv` — walking distances along streets from OpenStreetMap (public router at routing.openstreetmap.de, foot profile) for 3,033 pairs: 57 block groups' demand points to every candidate site and open station site within 1,200 m in a straight line (0.2 MB). Columns: `GEOID`, `kind`, `dest`, `straight_m`, `walk_m`, how far each end was moved to the nearest path (`snap_origin_m`, `snap_dest_m`), and `harbor_pair` (East Boston to elsewhere; the router reaches these by ferry). Made by `src/checks/walking_route_sample.py` from the processed outputs, not by the download script; it sets `WALK_DETOUR_FACTOR`.
- `raw/census_2020_zcta_boston_area.geojson` — Census 2020 ZIP Code Tabulation Areas intersecting a box around Boston, from TIGERweb (71 features, 0.7 MB; fields `ZCTA5`, `AREALAND`). ZCTAs approximate USPS ZIP codes and are used to link block groups to ZIPs.
