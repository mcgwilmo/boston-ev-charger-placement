param([string]$CensusApiKey = $env:CENSUS_API_KEY, [string]$NlrApiKey = $env:NLR_API_KEY)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

# Fill missing keys from an untracked .env file at the repo root (KEY=value lines; # for comments).
# Parameters and environment variables take precedence over .env.
$envFile = Join-Path $root '.env'
if (Test-Path -LiteralPath $envFile) {
    $dotenv = @{}
    foreach ($line in Get-Content -LiteralPath $envFile) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $dotenv[$Matches[1]] = $Matches[2].Trim('"', "'")
        }
    }
    if ([string]::IsNullOrWhiteSpace($CensusApiKey)) { $CensusApiKey = $dotenv['CENSUS_API_KEY'] }
    if ([string]::IsNullOrWhiteSpace($NlrApiKey)) { $NlrApiKey = $dotenv['NLR_API_KEY'] }
}
$raw = Join-Path $root 'data/raw'
New-Item -ItemType Directory -Force -Path $raw | Out-Null

# MassDOT Massachusetts Vehicle Census block-group snapshot.
$mvcUrl = 'https://www.arcgis.com/sharing/rest/content/items/4bf69d191aaf4be68d024819366256a4/data'
$mvcPath = Join-Path $raw 'massdot_mvc_snapshot_block_group.csv'
if (-not (Test-Path -LiteralPath $mvcPath)) {
    Invoke-WebRequest -Uri $mvcUrl -OutFile $mvcPath
}

# MassDOT Vehicle Census ZIP-code snapshot (same vehicles, located by ZIP code; includes VEHICLEUSE).
# Far fewer blank locations than the block-group layer; used to localize un-geocoded vehicles.
$mvcZipPath = Join-Path $raw 'massdot_mvc_snapshot_zip_code.csv'
if (-not (Test-Path -LiteralPath $mvcZipPath)) {
    Invoke-WebRequest -Uri 'https://www.arcgis.com/sharing/rest/content/items/f4c2bfbcff9a44cda83a7a1c8e366d6d/data' -OutFile $mvcZipPath -UseBasicParsing
}

# MassGIS 2020 EJ block groups, filtered to Boston and exported as GeoJSON.
$ejUrl = 'https://services6.arcgis.com/euKKjtGUuDiy24vy/ArcGIS/rest/services/srpedd_exp_2020ejbg/FeatureServer/10/query?where=MUNICIPALI%3D%27Boston%27&outFields=GEOID10,EJ,EJ_CRITERI&returnGeometry=true&outSR=4326&f=geojson'
$ejPath = Join-Path $raw 'massgis_2020_ej_boston.geojson'
if (-not (Test-Path -LiteralPath $ejPath)) {
    Invoke-WebRequest -Uri $ejUrl -OutFile $ejPath
}

# 2024 ACS 5-year Detailed Tables (2020-2024), Suffolk County, MA (025), block groups.
# The Census API now requires an API key. Get one from https://api.census.gov/data/key_signup.html
# Set CENSUS_API_KEY in the current PowerShell session or pass -CensusApiKey.
if ([string]::IsNullOrWhiteSpace($CensusApiKey)) {
    Write-Warning 'Skipped ACS download: set CENSUS_API_KEY or pass -CensusApiKey.'
} else {
    $vars = @('NAME','B01003_001E','B19013_001E','B25003_001E','B25003_003E','B25024_001E','B25024_002E','B25024_003E','B25024_004E','B25024_005E','B25024_006E','B25024_007E','B25024_008E','B25024_009E','B25024_010E','B25024_011E','B25044_001E','B25044_003E','B25044_010E') -join ','
    # B08201 (household size by vehicles) is published only down to tract level and returns nulls for block groups.
    # B25044 (tenure by vehicles available) is available for block groups: total, owner no-vehicle, renter no-vehicle.
    function Save-AcsJson([string]$Variables, [string]$Geography, [string]$Path) {
        # Saves one ACS 2024 5-year API request for Suffolk County. The key is not stored in the file.
        if (Test-Path -LiteralPath $Path) { return }
        $url = 'https://api.census.gov/data/2024/acs/acs5?get=' + [uri]::EscapeDataString($Variables) + '&for=' + $Geography + '&in=state:25%20county:025&key=' + [uri]::EscapeDataString($CensusApiKey)
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing
        if ($response.Content.TrimStart().StartsWith('[')) {
            $response.Content | Set-Content -LiteralPath $Path -Encoding utf8
        } else {
            throw 'Census API returned a non-JSON response. Check that the key is valid.'
        }
    }
    Save-AcsJson $vars 'block%20group:*' (Join-Path $raw 'acs_2024_suffolk_block_groups.json')

    # Margins of error (90% confidence) for the same block-group estimates: the "_M" twin of each
    # "_E" variable. Block-group estimates are based on small samples, so these show how noisy each value is.
    $moeVars = (($vars -split ',') | Where-Object { $_ -ne 'NAME' } | ForEach-Object { $_ -replace 'E$', 'M' }) -join ','
    Save-AcsJson $moeVars 'block%20group:*' (Join-Path $raw 'acs_2024_suffolk_block_groups_moe.json')

    # Median household income for whole census tracts (each tract holds a few block groups). The Census
    # Bureau withholds block-group median income where too few households were sampled; the tract value fills those gaps.
    Save-AcsJson 'B19013_001E,B19013_001M' 'tract:*' (Join-Path $raw 'acs_2024_suffolk_tracts_income.json')
}

# Current public, available EV charging stations in Massachusetts from the official NLR/AFDC API.
# The documented DEMO_KEY is used for a first download; it has lower rate limits than a registered key.
if ([string]::IsNullOrWhiteSpace($NlrApiKey)) { $NlrApiKey = 'DEMO_KEY' }
$stationsUrl = 'https://developer.nlr.gov/api/alt-fuel-stations/v1.geojson?api_key=' + [uri]::EscapeDataString($NlrApiKey) + '&state=MA&fuel_type=ELEC&access=public&status=E&limit=all'
$stationsPath = Join-Path $raw 'afdc_public_ev_stations_ma.geojson'
if (-not (Test-Path -LiteralPath $stationsPath)) {
    Invoke-WebRequest -Uri $stationsUrl -OutFile $stationsPath
}
function Export-ArcGisLayer([string]$LayerUrl, [string]$OutputPath, [string]$OutFields = '*', [string]$ExtraQuery = '', [string]$Where = '1=1') {
    if (Test-Path -LiteralPath $OutputPath) { return }
    $features = [System.Collections.Generic.List[object]]::new()
    $offset = 0
    $pageSize = 2000
    do {
        $url = $LayerUrl + '/query?where=' + [uri]::EscapeDataString($Where) + '&outFields=' + [uri]::EscapeDataString($OutFields) + '&returnGeometry=true&outSR=4326&f=geojson' + $ExtraQuery + '&resultOffset=' + $offset + '&resultRecordCount=' + $pageSize
        $page = Invoke-RestMethod -Uri $url
        if ($page.type -ne 'FeatureCollection') { throw "ArcGIS query did not return GeoJSON for $LayerUrl" }
        foreach ($feature in $page.features) { $features.Add($feature) }
        $received = $page.features.Count
        $offset += $received
    } while ($received -eq $pageSize)
    $collection = [ordered]@{ type = 'FeatureCollection'; features = $features }
    $collection | ConvertTo-Json -Depth 100 -Compress | Set-Content -LiteralPath $OutputPath -Encoding utf8
}

# City of Boston 2026 property audit and current parking-meter locations.
Export-ArcGisLayer 'https://services.arcgis.com/sFnw0xNflSi8J0uh/ArcGIS/rest/services/City_Property_Audit_January_2026/FeatureServer/0' (Join-Path $raw 'boston_city_property_audit_2026.geojson')
Export-ArcGisLayer 'https://gisportal.boston.gov/arcgis/rest/services/Infrastructure/OpenData/MapServer/9' (Join-Path $raw 'boston_parking_meters.geojson')
# Boston Transportation Department's own layer of the city's municipal parking lots, with lot numbers and
# space counts (the authoritative list; the property audit has no land-use field).
Export-ArcGisLayer 'https://gis.boston.gov/arcgis/rest/services/BTD/Cartegraph_BTD_readonly/FeatureServer/35' (Join-Path $raw 'boston_municipal_parking_lots.geojson') 'lotnumber,addressnumber,street,neighborhood,ward,numberofspaces,ownedby,surfacetype,retired'

# Census 2020 ZIP Code Tabulation Areas intersecting a box around Boston (TIGERweb).
# Used to link block groups to the ZIP codes in the Vehicle Census ZIP snapshot.
$bostonBox = [uri]::EscapeDataString('-71.20,42.22,-70.90,42.40')
Export-ArcGisLayer 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/7' (Join-Path $raw 'census_2020_zcta_boston_area.geojson') 'ZCTA5,AREALAND' ('&geometry=' + $bostonBox + '&geometryType=esriGeometryEnvelope&inSR=4326&spatialRel=esriSpatialRelIntersects&geometryPrecision=6')

# Official MassGIS 2020 Environmental Justice block groups (2020 census geography), Suffolk County.
# The layer lists only block groups that meet at least one EJ criterion; a block group split by a town
# boundary can appear once per town (SPLIT_FOR_MUNI = 'Y').
Export-ArcGisLayer 'https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/EJ2020/FeatureServer/0' (Join-Path $raw 'massgis_ej2020_suffolk.geojson') 'GEOID,SPLIT_FOR_MUNI,MUNICIPALITY,TOTAL_POP,PCT_MINORITY,LIMENGHHPCT,BG_MHHI,BG_MHHI_PCT_MAHHI,BG_MHHI_IS_2019,MUNI_MHHI,EJ,EJ_CRITERIA,EJ_CRITERIA_COUNT,EJ_CRIT_DESC' '&geometryPrecision=6' "GEOID LIKE '25025%'"

function Save-Download([string]$Url, [string]$OutputPath) {
    if (-not (Test-Path -LiteralPath $OutputPath)) {
        Invoke-WebRequest -Uri $Url -OutFile $OutputPath -UseBasicParsing
    }
}

# Census TIGER/Line block groups for Massachusetts. 2024 boundaries match the 2020-vintage
# geography used by ACS 2024 and LODES8; 2010 boundaries are kept to resolve older GEOIDs.
# ALAND (square meters) gives land area for density features.
Save-Download 'https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_25_bg.zip' (Join-Path $raw 'tiger_2024_ma_block_groups.zip')
Save-Download 'https://www2.census.gov/geo/tiger/TIGER2010/BG/2010/tl_2010_25_bg10.zip' (Join-Path $raw 'tiger_2010_ma_block_groups.zip')

# Census TIGER/Line places for Massachusetts; Boston city is PLACEFP 07000 (GEOID 2507000).
Save-Download 'https://www2.census.gov/geo/tiger/TIGER2024/PLACE/tl_2024_25_place.zip' (Join-Path $raw 'tiger_2024_ma_places.zip')

# Census 2020-to-2010 block-group relationship file, filtered from the national file to Massachusetts
# (2020 GEOIDs starting with 25). Used to map any 2010-vintage block-group IDs onto 2020 geography.
$relPath = Join-Path $raw 'census_bg2020_bg2010_relationship_ma.txt'
if (-not (Test-Path -LiteralPath $relPath)) {
    $relTemp = Join-Path ([System.IO.Path]::GetTempPath()) 'tab20_blkgrp20_blkgrp10_natl.txt'
    Invoke-WebRequest -Uri 'https://www2.census.gov/geo/docs/maps-data/data/rel2020/blkgrp/tab20_blkgrp20_blkgrp10_natl.txt' -OutFile $relTemp -UseBasicParsing
    $lines = [System.IO.File]::ReadLines($relTemp)
    $kept = [System.Collections.Generic.List[string]]::new()
    $isHeader = $true
    foreach ($line in $lines) {
        if ($isHeader) { $kept.Add($line.TrimStart([char]0xFEFF)); $isHeader = $false; continue }
        if ($line -match '^\d+\|25') { $kept.Add($line) }
    }
    [System.IO.File]::WriteAllLines($relPath, $kept)
    Remove-Item -LiteralPath $relTemp
}

# LEHD LODES8 Workplace Area Characteristics, all jobs (S000/JT00), by 2020 census block.
# The first 12 digits of w_geocode are the block-group GEOID. Years cover the MVC panel through the latest release.
foreach ($year in 2020..2024) {
    Save-Download "https://lehd.ces.census.gov/data/lodes/LODES8/ma/wac/ma_wac_S000_JT00_$year.csv.gz" (Join-Path $raw "lodes8_ma_wac_S000_JT00_$year.csv.gz")
}

# Boston Buildings Inventory (Analyze Boston, Feb 2020 snapshot) plus its field definitions.
# Rows carry a 2010 census tract and parcel ID (pid_long) but no coordinates; join to parcels below to place them.
# The owner_list column (property owner names) is dropped so personal names never land in the repo.
$buildingsPath = Join-Path $raw 'boston_buildings_inventory_2020.csv'
if (-not (Test-Path -LiteralPath $buildingsPath)) {
    $buildingsTemp = Join-Path ([System.IO.Path]::GetTempPath()) 'building_inventory_021020.csv'
    Invoke-WebRequest -Uri 'https://data.boston.gov/dataset/f2a82340-1f9c-49fb-a60b-b5655c9a7931/resource/391a32e6-d4bb-48d3-a990-cb35a5768a40/download/building_inventory_021020.csv' -OutFile $buildingsTemp -UseBasicParsing
    Import-Csv -LiteralPath $buildingsTemp |
        Select-Object -Property * -ExcludeProperty owner_list |
        Export-Csv -LiteralPath $buildingsPath -NoTypeInformation -Encoding UTF8
    Remove-Item -LiteralPath $buildingsTemp
}
Save-Download 'https://data.boston.gov/dataset/f2a82340-1f9c-49fb-a60b-b5655c9a7931/resource/a57ac742-1175-40f7-9789-a9e68aad7de3/download/fields-definitions.csv' (Join-Path $raw 'boston_buildings_inventory_fields.csv')

# Boston 2025 parcel polygons (parcel ID only, coordinates rounded to ~0.1 m) for locating buildings.
Export-ArcGisLayer 'https://gisportal.boston.gov/arcgis/rest/services/Parcels/Parcels25/MapServer/0' (Join-Path $raw 'boston_parcels_2025.geojson') 'map_par_id' '&geometryPrecision=6'
Get-ChildItem -LiteralPath $raw | Select-Object Name,Length,LastWriteTime


