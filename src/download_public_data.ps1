# Downloads every raw input into data/raw/ and records each download in data/raw/download_manifest.csv.
#
# Files that already exist are skipped. To download fresh copies, name them with -Refresh, for example
#   .\src\download_public_data.ps1 -Refresh massdot_mvc_snapshot_block_group.csv,massdot_mvc_snapshot_zip_code.csv
# or refresh everything with -Refresh all. A fresh copy is written to a temporary file first and only replaces
# the old file once the download has succeeded, so a failed download leaves the old file in place.
param(
    [string]$CensusApiKey = $env:CENSUS_API_KEY,
    [string]$NlrApiKey = $env:NLR_API_KEY,
    [string[]]$Refresh = @()
)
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

# --- Download bookkeeping --------------------------------------------------------------------------
# The manifest has one row per raw file: when it was downloaded, its size, and where it came from.
# Sources never include API keys.
$manifestPath = Join-Path $raw 'download_manifest.csv'
$manifest = @{}
if (Test-Path -LiteralPath $manifestPath) {
    foreach ($row in Import-Csv -LiteralPath $manifestPath) { $manifest[$row.file] = $row }
}

function Save-Manifest {
    $manifest.Values | Sort-Object file |
        Select-Object file, downloaded_on, size_bytes, source, note |
        Export-Csv -LiteralPath $manifestPath -NoTypeInformation -Encoding UTF8
}

function Invoke-Fetch([string]$Path, [string]$Source, [scriptblock]$Fetch) {
    # Runs $Fetch (which writes to the temporary path it is given) when the file is missing or named in
    # -Refresh, then moves the result into place and records it in the manifest.
    $name = Split-Path -Leaf $Path
    $wanted = ($Refresh -contains 'all') -or ($Refresh -contains $name)
    if ((Test-Path -LiteralPath $Path) -and -not $wanted) { return }
    $tmp = "$Path.download"
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp }
    & $Fetch $tmp
    if (-not (Test-Path -LiteralPath $tmp)) { throw "Download of $name produced no file" }
    Move-Item -LiteralPath $tmp -Destination $Path -Force
    $manifest[$name] = [pscustomobject]@{
        file = $name
        downloaded_on = (Get-Date).ToString('yyyy-MM-dd')
        size_bytes = (Get-Item -LiteralPath $Path).Length
        source = $Source
        note = ''
    }
    Save-Manifest
    Write-Host "Downloaded $name"
}

function Save-Download([string]$Url, [string]$OutputPath) {
    Invoke-Fetch $OutputPath $Url { param($out) Invoke-WebRequest -Uri $Url -OutFile $out -UseBasicParsing }.GetNewClosure()
}

function Export-ArcGisLayer([string]$LayerUrl, [string]$OutputPath, [string]$OutFields = '*', [string]$ExtraQuery = '', [string]$Where = '1=1', [string]$ReturnGeometry = 'true') {
    # Pages through an ArcGIS REST layer and saves all features as one GeoJSON file in WGS84.
    # With -ReturnGeometry 'false' only the attribute table is saved (each feature's geometry is null).
    $source = "$LayerUrl (where: $Where; fields: $OutFields)"
    if ($ReturnGeometry -ne 'true') { $source = "$LayerUrl (where: $Where; fields: $OutFields; no geometry)" }
    Invoke-Fetch $OutputPath $source {
        param($out)
        $features = [System.Collections.Generic.List[object]]::new()
        $offset = 0
        $pageSize = 2000
        do {
            $url = $LayerUrl + '/query?where=' + [uri]::EscapeDataString($Where) + '&outFields=' + [uri]::EscapeDataString($OutFields) + '&returnGeometry=' + $ReturnGeometry + '&outSR=4326&f=geojson' + $ExtraQuery + '&resultOffset=' + $offset + '&resultRecordCount=' + $pageSize
            $page = Invoke-RestMethod -Uri $url
            if ($page.type -ne 'FeatureCollection') { throw "ArcGIS query did not return GeoJSON for $LayerUrl" }
            foreach ($feature in $page.features) { $features.Add($feature) }
            $received = $page.features.Count
            $offset += $received
        } while ($received -eq $pageSize)
        $collection = [ordered]@{ type = 'FeatureCollection'; features = $features }
        $collection | ConvertTo-Json -Depth 100 -Compress | Set-Content -LiteralPath $out -Encoding utf8
    }.GetNewClosure()
}

# --- MassDOT Massachusetts Vehicle Census --------------------------------------------------------------
# Block-group snapshot.
Save-Download 'https://www.arcgis.com/sharing/rest/content/items/4bf69d191aaf4be68d024819366256a4/data' (Join-Path $raw 'massdot_mvc_snapshot_block_group.csv')
# ZIP-code snapshot (same vehicles, located by ZIP code; includes VEHICLEUSE).
# Far fewer blank locations than the block-group layer; used to localize un-geocoded vehicles.
Save-Download 'https://www.arcgis.com/sharing/rest/content/items/f4c2bfbcff9a44cda83a7a1c8e366d6d/data' (Join-Path $raw 'massdot_mvc_snapshot_zip_code.csv')

# --- Environmental justice ---------------------------------------------------------------------------------
# Earlier copy of an EJ layer (a regional planning agency's export, 2010 block groups). Superseded by the
# official layer below and kept only for the comparison in step 7.
Save-Download 'https://services6.arcgis.com/euKKjtGUuDiy24vy/ArcGIS/rest/services/srpedd_exp_2020ejbg/FeatureServer/10/query?where=MUNICIPALI%3D%27Boston%27&outFields=GEOID10,EJ,EJ_CRITERI&returnGeometry=true&outSR=4326&f=geojson' (Join-Path $raw 'massgis_2020_ej_boston.geojson')
# Official MassGIS 2020 Environmental Justice block groups (2020 census geography), Suffolk County.
# The layer lists only block groups that meet at least one EJ criterion; a block group split by a town
# boundary can appear once per town (SPLIT_FOR_MUNI = 'Y').
Export-ArcGisLayer 'https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/EJ2020/FeatureServer/0' (Join-Path $raw 'massgis_ej2020_suffolk.geojson') 'GEOID,SPLIT_FOR_MUNI,MUNICIPALITY,TOTAL_POP,PCT_MINORITY,LIMENGHHPCT,BG_MHHI,BG_MHHI_PCT_MAHHI,BG_MHHI_IS_2019,MUNI_MHHI,EJ,EJ_CRITERIA,EJ_CRITERIA_COUNT,EJ_CRIT_DESC' '&geometryPrecision=6' "GEOID LIKE '25025%'"

# --- 2024 ACS 5-year Detailed Tables (2020-2024), Suffolk County, MA (025) ---------------------------------
# The Census API requires an API key. Get one from https://api.census.gov/data/key_signup.html
# Set CENSUS_API_KEY in the current PowerShell session, in .env, or pass -CensusApiKey.
if ([string]::IsNullOrWhiteSpace($CensusApiKey)) {
    Write-Warning 'Skipped ACS download: set CENSUS_API_KEY or pass -CensusApiKey.'
} else {
    $vars = @('NAME','B01003_001E','B19013_001E','B25003_001E','B25003_003E','B25024_001E','B25024_002E','B25024_003E','B25024_004E','B25024_005E','B25024_006E','B25024_007E','B25024_008E','B25024_009E','B25024_010E','B25024_011E','B25044_001E','B25044_003E','B25044_010E') -join ','
    # B08201 (household size by vehicles) is published only down to tract level and returns nulls for block groups.
    # B25044 (tenure by vehicles available) is available for block groups: total, owner no-vehicle, renter no-vehicle.
    function Save-AcsJson([string]$Variables, [string]$Geography, [string]$Path) {
        # Saves one ACS 2024 5-year API request for Suffolk County. The key is not stored in the file or the manifest.
        $source = "https://api.census.gov/data/2024/acs/acs5 (get: $Variables; for: $([uri]::UnescapeDataString($Geography)); in: state 25 county 025)"
        $key = $CensusApiKey
        Invoke-Fetch $Path $source {
            param($out)
            $url = 'https://api.census.gov/data/2024/acs/acs5?get=' + [uri]::EscapeDataString($Variables) + '&for=' + $Geography + '&in=state:25%20county:025&key=' + [uri]::EscapeDataString($key)
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing
            if (-not $response.Content.TrimStart().StartsWith('[')) { throw 'Census API returned a non-JSON response. Check that the key is valid.' }
            $response.Content | Set-Content -LiteralPath $out -Encoding utf8
        }.GetNewClosure()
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

# --- Existing charging stations ------------------------------------------------------------------------------
# Current public, available EV charging stations in Massachusetts from the official NLR/AFDC API.
# The documented DEMO_KEY is used when no key is set; it has lower rate limits than a registered key.
if ([string]::IsNullOrWhiteSpace($NlrApiKey)) { $NlrApiKey = 'DEMO_KEY' }
$stationsQuery = 'state=MA&fuel_type=ELEC&access=public&status=E&limit=all'
$nlrKey = $NlrApiKey
Invoke-Fetch (Join-Path $raw 'afdc_public_ev_stations_ma.geojson') "https://developer.nlr.gov/api/alt-fuel-stations/v1.geojson ($stationsQuery)" {
    param($out)
    Invoke-WebRequest -Uri ('https://developer.nlr.gov/api/alt-fuel-stations/v1.geojson?api_key=' + [uri]::EscapeDataString($nlrKey) + '&' + $stationsQuery) -OutFile $out
}.GetNewClosure()

# --- City of Boston: candidate sites ----------------------------------------------------------------------------
# 2026 property audit and current parking-meter locations.
Export-ArcGisLayer 'https://services.arcgis.com/sFnw0xNflSi8J0uh/ArcGIS/rest/services/City_Property_Audit_January_2026/FeatureServer/0' (Join-Path $raw 'boston_city_property_audit_2026.geojson')
Export-ArcGisLayer 'https://gisportal.boston.gov/arcgis/rest/services/Infrastructure/OpenData/MapServer/9' (Join-Path $raw 'boston_parking_meters.geojson')
# Boston Transportation Department's own layer of the city's municipal parking lots, with lot numbers and
# space counts (the authoritative list; the property audit has no land-use field).
Export-ArcGisLayer 'https://gis.boston.gov/arcgis/rest/services/BTD/Cartegraph_BTD_readonly/FeatureServer/35' (Join-Path $raw 'boston_municipal_parking_lots.geojson') 'lotnumber,addressnumber,street,neighborhood,ward,numberofspaces,ownedby,surfacetype,retired'

# --- Census geography --------------------------------------------------------------------------------------------
# 2020 ZIP Code Tabulation Areas intersecting a box around Boston (TIGERweb).
# Used to link block groups to the ZIP codes in the Vehicle Census ZIP snapshot.
$bostonBox = [uri]::EscapeDataString('-71.20,42.22,-70.90,42.40')
Export-ArcGisLayer 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/PUMA_TAD_TAZ_UGA_ZCTA/MapServer/7' (Join-Path $raw 'census_2020_zcta_boston_area.geojson') 'ZCTA5,AREALAND' ('&geometry=' + $bostonBox + '&geometryType=esriGeometryEnvelope&inSR=4326&spatialRel=esriSpatialRelIntersects&geometryPrecision=6')

# 2020 Census blocks in Suffolk County (TIGERweb): population and homes from the 2020 Census count, plus each
# block's internal point. No outlines are needed. Used to place each block group's demand point where its residents live.
Export-ArcGisLayer 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/12' (Join-Path $raw 'census_2020_blocks_suffolk.geojson') 'GEOID,POP100,HU100,AREALAND,INTPTLAT,INTPTLON' '' "STATE='25' AND COUNTY='025'" 'false'

# TIGER/Line block groups for Massachusetts. 2024 boundaries match the 2020-vintage geography used by
# ACS 2024 and LODES8; 2010 boundaries are kept to resolve older GEOIDs. ALAND (square meters) gives land area.
Save-Download 'https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_25_bg.zip' (Join-Path $raw 'tiger_2024_ma_block_groups.zip')
Save-Download 'https://www2.census.gov/geo/tiger/TIGER2010/BG/2010/tl_2010_25_bg10.zip' (Join-Path $raw 'tiger_2010_ma_block_groups.zip')

# TIGER/Line places for Massachusetts; Boston city is PLACEFP 07000 (GEOID 2507000).
Save-Download 'https://www2.census.gov/geo/tiger/TIGER2024/PLACE/tl_2024_25_place.zip' (Join-Path $raw 'tiger_2024_ma_places.zip')

# 2020-to-2010 block-group relationship file, filtered from the national file to Massachusetts
# (2020 GEOIDs starting with 25). Used to map any 2010-vintage block-group IDs onto 2020 geography.
$relUrl = 'https://www2.census.gov/geo/docs/maps-data/data/rel2020/blkgrp/tab20_blkgrp20_blkgrp10_natl.txt'
Invoke-Fetch (Join-Path $raw 'census_bg2020_bg2010_relationship_ma.txt') "$relUrl (Massachusetts rows only)" {
    param($out)
    $relTemp = Join-Path ([System.IO.Path]::GetTempPath()) 'tab20_blkgrp20_blkgrp10_natl.txt'
    Invoke-WebRequest -Uri $relUrl -OutFile $relTemp -UseBasicParsing
    $kept = [System.Collections.Generic.List[string]]::new()
    $isHeader = $true
    foreach ($line in [System.IO.File]::ReadLines($relTemp)) {
        if ($isHeader) { $kept.Add($line.TrimStart([char]0xFEFF)); $isHeader = $false; continue }
        if ($line -match '^\d+\|25') { $kept.Add($line) }
    }
    [System.IO.File]::WriteAllLines($out, $kept)
    Remove-Item -LiteralPath $relTemp
}.GetNewClosure()

# --- Jobs: LEHD LODES8 Workplace Area Characteristics, all jobs (S000/JT00), by 2020 census block -----------------
# The first 12 digits of w_geocode are the block-group GEOID. Years cover the MVC panel through the latest release.
foreach ($year in 2020..2024) {
    Save-Download "https://lehd.ces.census.gov/data/lodes/LODES8/ma/wac/ma_wac_S000_JT00_$year.csv.gz" (Join-Path $raw "lodes8_ma_wac_S000_JT00_$year.csv.gz")
}

# --- Buildings --------------------------------------------------------------------------------------------------------
# Boston Buildings Inventory (Analyze Boston, Feb 2020 snapshot) plus its field definitions.
# Rows carry a 2010 census tract and parcel ID (pid_long) but no coordinates; join to parcels below to place them.
# The owner_list column (property owner names) is dropped so personal names never land in the repo.
$buildingsUrl = 'https://data.boston.gov/dataset/f2a82340-1f9c-49fb-a60b-b5655c9a7931/resource/391a32e6-d4bb-48d3-a990-cb35a5768a40/download/building_inventory_021020.csv'
Invoke-Fetch (Join-Path $raw 'boston_buildings_inventory_2020.csv') "$buildingsUrl (owner_list column removed)" {
    param($out)
    $buildingsTemp = Join-Path ([System.IO.Path]::GetTempPath()) 'building_inventory_021020.csv'
    Invoke-WebRequest -Uri $buildingsUrl -OutFile $buildingsTemp -UseBasicParsing
    Import-Csv -LiteralPath $buildingsTemp |
        Select-Object -Property * -ExcludeProperty owner_list |
        Export-Csv -LiteralPath $out -NoTypeInformation -Encoding UTF8
    Remove-Item -LiteralPath $buildingsTemp
}.GetNewClosure()
Save-Download 'https://data.boston.gov/dataset/f2a82340-1f9c-49fb-a60b-b5655c9a7931/resource/a57ac742-1175-40f7-9789-a9e68aad7de3/download/fields-definitions.csv' (Join-Path $raw 'boston_buildings_inventory_fields.csv')

# Boston 2025 parcel polygons (parcel ID only, coordinates rounded to ~0.1 m) for locating buildings.
Export-ArcGisLayer 'https://gisportal.boston.gov/arcgis/rest/services/Parcels/Parcels25/MapServer/0' (Join-Path $raw 'boston_parcels_2025.geojson') 'map_par_id' '&geometryPrecision=6'

# Files in data/raw with no manifest row (downloaded before the manifest existed) are listed so they can be added.
$missing = Get-ChildItem -LiteralPath $raw -File | Where-Object { $_.Name -ne 'download_manifest.csv' -and -not $manifest.ContainsKey($_.Name) }
if ($missing) { Write-Warning ("No manifest row for: " + (($missing | ForEach-Object Name) -join ', ')) }
Import-Csv -LiteralPath $manifestPath | Format-Table file, downloaded_on, size_bytes -AutoSize | Out-String | Write-Host
