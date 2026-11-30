# Data dictionary and initial decisions

## Spatial unit
The proposal's refined approach uses Census block groups. The common geography is 2020-vintage block groups: the MVC, ACS 2024, LODES8, and TIGER 2024 all use it and join on the 12-digit GEOID. The EJ layer uses 2010 block groups (field `GEOID10`) despite its 2020 name; map it through `census_bg2020_bg2010_relationship_ma.txt` before joining. The Buildings Inventory carries 2010 census tracts and parcel IDs, so place buildings through parcel polygons where possible.

## Target
Confirm the MassDOT zero-emission category and its vehicle definition before treating it as battery-electric vehicles. Keep hybrid counts separate until their charging requirements are known.

## ACS fields in the starter extract
- `B01003_001E`: total population. Divide by TIGER `ALAND` for population density.
- `B19013_001E`: median household income estimate. Negative values are Census annotation codes (not computable or suppressed) and must be treated as missing.
- `B25003_001E`, `B25003_003E`: total occupied housing units and renter-occupied housing units. Derive renter share with documented missing/suppression handling.
- `B25024_*E`: housing units by structure type. Retain estimates and margins of error as needed; do not assume building type identifies an EV owner's home charging access.
- `B25044_001E`, `B25044_003E`, `B25044_010E`: occupied housing units by vehicles available: total, owner-occupied with no vehicle, and renter-occupied with no vehicle. Replaces `B08201`, which is published only down to tract level and returns nulls for block groups.

The ACS five-year estimates pool responses over five years. The selected 2024 vintage represents 2020-2024 and is not a separate annual observation for each year.

## Other feature fields
- LODES8 WAC `C000`: total jobs by workplace census block; sum by the first 12 digits of `w_geocode` for block-group job counts.
- Buildings Inventory `use_class`, `building_typology`, `lu`, `units_res`, `units_com`, `units_mixed`, `gross_area`: inputs for residential and commercial building concentration. `own_occ` flags owner-occupied properties.
- TIGER `ALAND`: land area in square meters, the denominator for density features.

## Decisions to resolve in analysis
1. Forecast year and target timing, considering the available quarterly MVC observations.
2. Public charging dependence and energy-per-mile assumptions.
3. Whether the initial optimization uses only municipal parking lots or also curbside sites.
4. Walking distance, effective charger capacity, costs, and optional minimum service for EJ block groups.
## Data caveats

The AFDC export is a current snapshot of public, available stations in all of Massachusetts, not a historical station panel. The `restricted_access` field distinguishes publicly accessible stations from sites limited to patrons such as hotel guests or retail customers. Record retrieval date and keep these stations separate from proposed city-owned candidate sites.

The City Property Audit covers owned or rented city property. It is a screening source only; ownership, parcel use, lease status, site geometry, electrical capacity, and installation feasibility need review before optimization.
