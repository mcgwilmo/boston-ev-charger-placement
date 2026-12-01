"""Shared paths, constants, and analysis parameters for the processing scripts.

Judgment calls live here as named parameters so they can be changed in one place
and every downstream output regenerated with `python src/processing/run_all.py`.
Record any change to a parameter in docs/data_dictionary_and_decisions.md.
"""
from pathlib import Path

# --- Paths -------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
RAW = REPO_ROOT / "data" / "raw"
PROCESSED = REPO_ROOT / "data" / "processed"
QA = PROCESSED / "qa"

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
# distance outside the Boston block groups (they are flagged `in_boston = False`).
STATION_BUFFER_M = 1000

# ChargePoint lists each charging post as its own "station", so one garage can be 10+ records. Records
# within this distance of each other are grouped into one site.
STATION_SITE_RADIUS_M = 25

# Radius around each block group's representative point for counting nearby ports (inside or outside Boston).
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

# Decision #4: keep the panel quarterly (MVC quarter start dates, e.g. 2026-10-01).
TIME_GRAIN = "quarter"


def ensure_dirs() -> None:
    """Create output folders if they do not exist."""
    PROCESSED.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
