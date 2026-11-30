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

# Decision #4: keep the panel quarterly (MVC quarter start dates, e.g. 2026-10-01).
TIME_GRAIN = "quarter"


def ensure_dirs() -> None:
    """Create output folders if they do not exist."""
    PROCESSED.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
