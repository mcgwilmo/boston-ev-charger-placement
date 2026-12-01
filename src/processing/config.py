"""Shared paths, constants, and analysis parameters for the processing scripts.

Judgment calls live here as named parameters so they can be changed in one place
and every downstream output regenerated with `python src/processing/run_all.py`.
Record any change to a big decision in docs/decisions.md.
"""
from pathlib import Path

# --- Paths -------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
RAW = REPO_ROOT / "data" / "raw"
PROCESSED = REPO_ROOT / "data" / "processed"
QA = PROCESSED / "qa"
# The final modeling table is committed to Git (as CSV) so teammates can use it without rerunning the pipeline.
FINAL = REPO_ROOT / "data" / "final"

# --- Coordinate reference systems ---------------------------------------------
CRS_STORAGE = "EPSG:4326"   # WGS84 lon/lat, used for saved files
CRS_METRIC = "EPSG:26986"   # Massachusetts State Plane (meters), used for all distance/area math

# --- Geography -----------------------------------------------------------------
STATE_FIPS = "25"
SUFFOLK_COUNTY_FIPS = "025"
BOSTON_PLACE_GEOID = "2507000"

# A 2020 block group counts as Boston if at least this share of its land area
# lies inside the Boston city boundary (decision #1: block groups within city limits).
BOSTON_OVERLAP_MIN = 0.5

# --- Vehicle census ------------------------------------------------------------
# Decision #2: EVs = battery EVs + plug-in hybrids. Evidence shows the MVC "Zero-Emission"
# class already contains both, and "Hybrid" is conventional (non-plug-in) hybrids only.
# Statewide MVC vs AFDC/Experian registrations (AFDC counts are "through" the year):
#   MVC 2022-01-01: Zero-Emission 49,056  | AFDC 2021 BEV+PHEV 52,700  (BEV alone 30,500)
#                   Hybrid 136,209        | AFDC 2021 HEV 138,800      (HEV+PHEV 161,000)
#   MVC 2024-01-01: Zero-Emission 104,421 | AFDC 2023 BEV+PHEV 117,600 (BEV alone 73,800)
#                   Hybrid 193,710        | AFDC 2023 HEV 187,300      (HEV+PHEV 231,100)
#   MVC 2025-01-01: Zero-Emission 139,203 | AFDC 2024 BEV+PHEV 143,300 (BEV alone 91,100)
#                   Hybrid 242,409        | AFDC 2024 HEV 212,900      (HEV+PHEV 265,100)
# So the EV target is the Zero-Emission class alone; no share of "Hybrid" is added.
EV_FUEL_CLASSES = ["Zero-Emission"]

# Share of plug-in vehicles (BEV + PHEV) that are PHEVs in Massachusetts, from AFDC:
# 2021 0.42, 2023 0.37, 2024 0.36. The MVC cannot split BEV from PHEV, so this is for the
# demand-conversion step later (PHEVs use less public charging). Sensitivity-test it.
PHEV_SHARE_OF_PLUGINS = 0.37

# Short names for the MVC fuel classes, used in column names.
FUEL_CLASS_NAMES = {"Not Advanced": "ice", "Hybrid": "hybrid", "Zero-Emission": "zev"}

# Name of Boston in the MVC MUNICIPALITY field. For located vehicles, MUNICIPALITY agrees
# with the block-group location 99.6% of the time, so it gives Boston totals that include
# vehicles with no block group (used to rescale block-group counts).
MVC_BOSTON_LABEL = "BOSTON"

# Last quarter before MVC block-group geocoding degrades. From 2025-Q1 the share of vehicles
# with a blank block group climbs to 40-65%, so located Boston counts fall even though the
# Boston-labeled totals keep rising. Quarters after this are flagged `geocode_stable = False`.
MVC_GEOCODE_STABLE_THROUGH = "2024-10-01"

# ZIP-based adjustment for un-geocoded vehicles (see 02_mvc.py). For each ZIP and fuel class,
# the ratio of the ZIP snapshot's Boston count to the located block-group count in that ZIP is
# compared with its average over the geocode-stable quarters; the change (s) scales the
# block-group counts. Static mismatches between USPS ZIPs and Census ZCTAs cancel in the ratio.
# A ZIP uses its own baseline only if its located count summed over the stable quarters is at
# least MVC_ZIP_MIN_BASELINE; otherwise it uses the pooled ratio of all non-fleet ZIPs.
MVC_ZIP_MIN_BASELINE = 200

# ZIPs whose un-geocoded vehicles are fleets, not residents. In 02128 (East Boston, includes
# Logan Airport) the ZIP-to-located EV ratio climbs from 1.7 to 17.5 during 2022-2023, the
# un-geocoded EVs average about 50 miles/day, and Not Advanced vehicles run ~1.8x located in
# every quarter: consistent with rental fleets garaged at the airport. These ZIPs get the pooled
# non-fleet ratio, so their fleet vehicles are not spread onto residential block groups.
MVC_FLEET_ZIPS = ["02128"]

# A block group is flagged as a possible fleet location if any quarter has at least this many
# EVs or an EV quarter-over-quarter change of at least this size.
FLEET_EV_COUNT_MIN = 100
FLEET_EV_JUMP_MIN = 50

# --- Jobs (LEHD LODES8 workplace data) --------------------------------------------
LODES_YEARS = list(range(2020, 2025))  # 2024 is the latest release

# Job counts by industry kept as separate columns (LODES column -> our name). These mark places
# people drive to and park, which matters for where public chargers get used.
LODES_SECTORS = {
    "CNS07": "jobs_retail",
    "CNS18": "jobs_food_lodging",      # accommodation and food services
    "CNS10": "jobs_office",            # finance and insurance (summed with CNS12 below)
    "CNS12": "jobs_office",            # professional, scientific and technical services
    "CNS16": "jobs_health",            # health care and social assistance
    "CNS15": "jobs_education",         # educational services
}

# A block group's job count can jump by thousands in one year when a large employer changes the
# address it reports (for example 7,845 health-care jobs leave one block group in 2022 and 7,841
# appear in another). A change is flagged as a likely reporting shift when it is at least JOBS_SHIFT_MIN
# jobs AND at least JOBS_SHIFT_MIN_SHARE of the block group's jobs the year before (so ordinary growth in
# a block group with 60,000 jobs is not flagged).
JOBS_SHIFT_MIN = 3000
JOBS_SHIFT_MIN_SHARE = 0.25

# --- Buildings (Boston Buildings Inventory, Feb 2020) -------------------------------
# Assessor descriptions of residential buildings where people live in group quarters (dorms, nursing
# homes) rather than in homes. The Census does not count these as housing units, so their unit count is 0.
GROUP_QUARTERS_DESCRIPTIONS = ["Dormitory", "Residence Hall", "Nursing Home", "Elderly Home"]

# Assessor description for extra structures on a house lot (sheds, detached garages). These rows have no
# floor area and contain no homes.
ACCESSORY_DESCRIPTION = "Add'l Res Improvement"

# Assessor descriptions of public housing. These are tax-exempt and mostly filed as public property with
# no unit count, so their homes are estimated from living area like other apartment buildings.
PUBLIC_HOUSING_DESCRIPTIONS = ["Boston Housing Auth"]

# Unit-count range implied by each building type, used to keep estimated unit counts plausible.
TYPOLOGY_UNIT_RANGE = {
    "Single-Family": (1, 1), "Multi-Family (2 units)": (2, 2), "Multi-Family (3 units)": (3, 3),
    "Multi-Family (4-6 units)": (4, 6), "Multi-Family (7-30 units)": (7, 30),
    "Multi-Family (31-99 units)": (31, 99), "Multi-Family (>= 100 units)": (100, None),
}

# --- Existing charging stations (DOE AFDC, current snapshot) -------------------------
# Stations just outside the city still serve Boston drivers, so the point file keeps stations up to this
# distance outside the Boston block groups (they are flagged `in_boston = False`). Must cover the longest
# reach used anywhere (STATION_NEARBY_M, and the largest WALK_DISTANCES_M as a straight line), or block groups
# on the city line would miss stations just across it.
STATION_BUFFER_M = 1000

# ChargePoint lists each charging post as its own "station", so one garage can be 10+ records. Records
# within this distance of each other are grouped into one site.
STATION_SITE_RADIUS_M = 25

# Radius around each block group's demand point (see step 1) for counting nearby ports (inside or outside Boston).
STATION_NEARBY_M = 1000

# Stations listed as public that most drivers cannot simply use. Facility types: residents-only apartment
# buildings and a union fleet garage. Access-text phrases: taxi/ride-app/limo lots at Logan that need prior
# approval, and hotel chargers open to Teslas only.
LIMITED_ACCESS_FACILITY_TYPES = ["MULTI_UNIT_DWELLING", "FLEET_GARAGE"]
LIMITED_ACCESS_PHRASES = ["obtain approval", "Teslas only"]

# Power per port when a station does not report it: the Boston median of the reported values
# (Level 2 about 6.5 kW, fast chargers about 75 kW) is filled in by the script, not fixed here.

# An open date shared by at least this many Boston records at several different sites is a listing
# batch (stations added to the database together), so their true opening may be earlier.
STATION_BATCH_MIN_RECORDS = 20
STATION_BATCH_MIN_SITES = 5

# --- Candidate sites (City Property Audit Jan 2026; parking meters) ---------------------
# The audit has no land-use field, so parking lots are found by name. Matching is case-insensitive.
LOT_NAME_PATTERN = r"parking|\blots?\b|garage"
# Tier 1: public municipal parking run by the Transportation Department.
LOT_TIER1_PATTERN = r"^Municipal Lot$|^Lafayette Garage$"
# Tier 2: parking lots at public-facing city buildings (libraries, schools, city archives), held by these
# departments: library, schools, property management.
LOT_TIER2_CUSTODY = ["BPL", "BPS", "PMD"]
# Tier 3: lots of other public agencies (Water and Sewer Commission, Public Health Commission), for a
# separate scenario only.
LOT_TIER3_OWNERS = ["BWSC", "BPHC"]
# Name matches that are not usable parking lots: grass areas, playgrounds, stairs, plazas, maintenance
# yards, the tow lot, and parcels that are mostly a building or a sports field.
LOT_EXCLUDE_PATTERN = (r"grass|tot lot|stairs|plaza|salt shed|tow lot|ball field|sports areas|part of building|"
                       r"building,|building &|temp parking")
# Police, fire and public-works lots hold service vehicles and are not open to the public.
LOT_EXCLUDE_CUSTODY = ["BPD", "BFD", "PWD"]

# Parcels of the same lot are merged when they are within this distance of each other.
LOT_MERGE_DISTANCE_M = 3
# Municipal lots use the space counts in the Transportation Department's lot layer. Other lots' spaces are
# estimated as lot area / LOT_SQFT_PER_SPACE: 375 is the median for the 32 municipal lots (city space counts
# vs their outlines; middle half 320-470), higher than the textbook 300-350 because real lots include
# landscaping, sidewalks and odd shapes. Ports per lot are capped at LOT_MAX_PORTS. Both are assumptions to vary.
LOT_SQFT_PER_SPACE = 375
# A property-audit "Municipal Lot" parcel within this distance of a lot in the city's lot layer is the same lot.
LOT_CITY_LIST_MATCH_M = 3
LOT_MAX_PORTS = 20
LOT_MIN_SPACES = 2

# Curbside: meters are one per space. Ports per block face are capped at CURB_MAX_PORTS (assumption).
CURB_MAX_PORTS = 4
# Meters on boundary streets fall just outside the Boston block groups (the line runs along the street);
# meters within this distance are assigned to the nearest Boston block group.
CURB_SNAP_DISTANCE_M = 50

# A candidate within this distance of an existing station is flagged as already having a charger on site.
CANDIDATE_STATION_ON_SITE_M = 30

# --- Distances (step 9) ---------------------------------------------------------------------------------
# Distances are straight lines, but people walk along streets. Measured on OpenStreetMap for 3,033 block
# group-to-site pairs (data/raw/osm_walking_route_sample.csv, made by src/checks/walking_route_sample.py), the
# walk is a median 1.30 times the straight line (middle half 1.21-1.40). A walking distance W is therefore
# counted as a straight-line distance of W / WALK_DETOUR_FACTOR.
WALK_DETOUR_FACTOR = 1.30

# Walking distances (meters along streets) for counting chargers and candidate sites "within reach" of a block
# group: about 2.5, 5 and 10 minutes on foot. The base case is 400 m, Boston's goal of every resident within a
# 5-minute walk of a public charger (Recharge Boston); 200 m is near the California Energy Commission's
# one-eighth mile, and 800 m (10 minutes) is a looser check.
WALK_DISTANCES_M = [200, 400, 800]
WALK_BASE_M = 400

# Decision #4: keep the panel quarterly (MVC quarter start dates, e.g. 2026-10-01).
TIME_GRAIN = "quarter"

# --- Final table (step 10) ------------------------------------------------------------------------------
# Forecast horizons, in quarters ahead, for which step 10 builds future EV counts (targets). Features are
# measured at quarter t; the target is the EV count at t + h. Which horizon the model uses is still open.
TARGET_HORIZONS_Q = [1, 4]

# Rolling validation: for each test year, train on rows whose target quarter is before that year and
# test on rows whose target quarter falls in it. Only block-group targets through 2024-Q4 are usable.
VALIDATION_TEST_YEARS = [2023, 2024]

# Block groups left out of block-group modeling (they stay in the table, flagged):
# - fewer than this many residents (2020 Census), because EV counts there are not households' cars;
MODEL_MIN_POPULATION = 50
# - no households (everyone lives in dorms or other group housing), because every housing feature (renter
#   share, housing type, income, households without a car) is undefined there;
MODEL_EXCLUDE_NO_HOUSEHOLDS = True
# - fleet block groups (`fleet_flag`, step 2): cars registered at one business address, not residents' cars.
MODEL_EXCLUDE_FLEET = True
# - block groups with far more vehicles than households in any quarter through 2024: rental or business
#   fleets that `fleet_flag` misses because they hold few EVs (Logan Airport: up to 77 vehicles per household).
#   Typical Boston block groups have about 1 vehicle per household; the 99th percentile is 3.5.
MODEL_MAX_VEHICLES_PER_HOUSEHOLD = 10

# The distance tables shared in data/final/ keep only block group-to-site pairs within this estimated walk
# (meters), twice the longest walking limit in WALK_DISTANCES_M, so the files stay small enough for Git (about
# 1.4 MB instead of 27 MB). The complete tables stay in data/processed/.
FINAL_MAX_WALK_M = 1600


def ensure_dirs() -> None:
    """Create output folders if they do not exist."""
    PROCESSED.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
    FINAL.mkdir(parents=True, exist_ok=True)
