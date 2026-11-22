# Data files

Raw downloads are kept out of Git. Run `src/download_public_data.ps1` to retrieve the MassDOT MVC snapshot and Boston EJ layer. ACS retrieval requires a Census API key because Census API queries now require one; request one at https://api.census.gov/data/key_signup.html, then set `$env:CENSUS_API_KEY` in PowerShell before running the script. Never commit the key.

## Current local files

- `raw/massdot_mvc_snapshot_block_group.csv` — MassDOT MVC block-group snapshot, downloaded 2026-11-22 (42.5 MB).
- `raw/massgis_2020_ej_boston.geojson` — 2020 EJ-designated Boston block groups, queried from the MassGIS layer, downloaded 2026-11-22 (1.3 MB).

## Pending

- `raw/acs_2024_suffolk_block_groups.json` — 2024 ACS 5-year extract; waiting for a Census API key.
- DOE AFDC stations export — use the official data download form, selecting electric stations in Massachusetts and appropriate public access/status filters. The form requests contact information and acceptance of the download terms; do not put that information in Git.
- Boston City Owned Property and Parking Meters — identify current official dataset downloads and retrieve after reviewing candidate geometry and terms.
