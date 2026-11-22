param([string]$CensusApiKey = $env:CENSUS_API_KEY)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$raw = Join-Path $root 'data/raw'
New-Item -ItemType Directory -Force -Path $raw | Out-Null

# MassDOT Massachusetts Vehicle Census block-group snapshot.
$mvcUrl = 'https://www.arcgis.com/sharing/rest/content/items/4bf69d191aaf4be68d024819366256a4/data'
$mvcPath = Join-Path $raw 'massdot_mvc_snapshot_block_group.csv'
if (-not (Test-Path -LiteralPath $mvcPath)) {
    Invoke-WebRequest -Uri $mvcUrl -OutFile $mvcPath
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
    $vars = @('NAME','B19013_001E','B25003_001E','B25003_003E','B25024_001E','B25024_002E','B25024_003E','B25024_004E','B25024_005E','B25024_006E','B25024_007E','B25024_008E','B25024_009E','B25024_010E','B25024_011E','B08201_001E','B08201_002E') -join ','
    $acsUrl = 'https://api.census.gov/data/2024/acs/acs5?get=' + [uri]::EscapeDataString($vars) + '&for=block%20group:*&in=state:25%20county:025&key=' + [uri]::EscapeDataString($CensusApiKey)
    $acsPath = Join-Path $raw 'acs_2024_suffolk_block_groups.json'
    if (-not (Test-Path -LiteralPath $acsPath)) {
        $response = Invoke-WebRequest -Uri $acsUrl
        if ($response.Content.TrimStart().StartsWith('[')) {
            $response.Content | Set-Content -LiteralPath $acsPath -Encoding utf8
        } else {
            throw 'Census API returned a non-JSON response. Check that the key is valid.'
        }
    }
}

Get-ChildItem -LiteralPath $raw | Select-Object Name,Length,LastWriteTime
