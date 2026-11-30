# Data files

The listed raw snapshots are committed so all teammates can use the same source versions. Generated processed outputs stay out of Git. Run `src/download_public_data.ps1` to retrieve the public datasets; it skips any file already present in `raw/`, so delete a file to re-download it.

## API keys

ACS retrieval requires a Census API key; request one at https://api.census.gov/data/key_signup.html. The script reads keys from a `.env` file at the repository root, which is ignored by Git:

```
CENSUS_API_KEY=your_key_here
NLR_API_KEY=
```

A `-CensusApiKey` / `-NlrApiKey` parameter or a `$env:CENSUS_API_KEY` / `$env:NLR_API_KEY` session variable takes precedence over `.env`. Never commit a key. The AFDC/NLR download uses the documented `DEMO_KEY` when `NLR_API_KEY` is empty; a registered key from https://developer.nlr.gov/signup/ is only needed for repeated queries.

## Downloaded locally on 2026-11-22

- `raw/massdot_mvc_snapshot_block_group.csv` — MassDOT MVC block-group snapshot (42.5 MB). The source has quarterly records from 2020-01-01 through 2026-10-01 and fuel classes `Hybrid`, `Not Advanced`, and `Zero-Emission`. Confirm the exact Zero-Emission definition before treating it as battery-electric vehicles.
- `raw/afdc_public_ev_stations_ma.geojson` — 4,653 currently available, public EV charging stations in Massachusetts from the official NLR/DOE AFDC API (14.6 MB). The query filters `fuel_type=ELEC`, `access=public`, `status=E`; retain `restricted_access` because public stations can still be restricted to patrons of a host business. This is a current snapshot, not historical station coverage.
- `raw/massgis_2020_ej_boston.geojson` — 428 Boston features from the MassGIS 2020 EJ layer (1.3 MB).
- `raw/boston_city_property_audit_2026.geojson` — 2,910 features from the January 2026 City Property Audit (3.5 MB). The source includes city-owned or rented properties; determine which entries are municipal lots that can be candidates.
- `raw/boston_parking_meters.geojson` — 6,955 current parking-meter features (7.2 MB). These are a possible curbside screening layer, not an inventory of locations cleared for charger installation.

## Pending

- `raw/acs_2024_suffolk_block_groups.json` — 2024 ACS 5-year extract; waiting for a Census API key. The 2020-2024 estimate period overlaps MVC quarters and is not an annual observation. Suffolk County includes areas outside Boston; use an explicit city boundary to filter its block groups.

