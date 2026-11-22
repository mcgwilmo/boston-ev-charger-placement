# Data files

Raw downloads are kept out of Git. Run `src/download_public_data.ps1` to retrieve the public datasets. ACS retrieval requires a Census API key because Census API queries now require one; request one at https://api.census.gov/data/key_signup.html, then set `$env:CENSUS_API_KEY` in PowerShell before running the script. Never commit the key.

## Downloaded locally on 2026-11-22

- `raw/massdot_mvc_snapshot_block_group.csv` — MassDOT MVC block-group snapshot (42.5 MB). The source has quarterly records from 2020-01-01 through 2026-10-01 and fuel classes `Hybrid`, `Not Advanced`, and `Zero-Emission`. Confirm the exact Zero-Emission definition before treating it as battery-electric vehicles.
- `raw/massgis_2020_ej_boston.geojson` — 428 Boston block-group features from the MassGIS 2020 EJ layer (1.3 MB).
- `raw/boston_city_property_audit_2026.geojson` — 2,910 features from the January 2026 City Property Audit (3.5 MB). The source includes city-owned or rented properties; determine which entries are municipal lots that can be candidates.
- `raw/boston_parking_meters.geojson` — 6,955 current parking-meter features (7.2 MB). These are a possible curbside screening layer, not an inventory of locations cleared for charger installation.

## Pending

- `raw/acs_2024_suffolk_block_groups.json` — 2024 ACS 5-year extract; waiting for a Census API key. The 2020-2024 estimate period overlaps MVC quarters and is not an annual observation.
- DOE AFDC stations export — use the official data download form, selecting electric stations in Massachusetts and appropriate public access/status filters. The form requests contact information and acceptance of the download terms; do not put that information in Git.
