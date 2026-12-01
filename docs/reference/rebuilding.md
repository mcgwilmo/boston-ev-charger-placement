# Rebuilding the data from scratch

Everything in `data/final/` and `data/processed/` is rebuilt from the source files in `data/raw/`, which are
committed. No API keys or downloads are needed, only Python. The rebuild gives exactly the committed tables.

## What you need

- Git, and about 1 GB of free disk space.
- Python 3.12. The easiest way is [uv](https://docs.astral.sh/uv/), which installs Python for you; or install
  Python 3.12 from python.org.
- Internet access once, to install the Python packages.

## Steps

**1. Get the repository**

```
git clone git@github.com:mcgwilmo/boston-ev-charger-placement.git
cd boston-ev-charger-placement
```

**2. Install the Python packages** (once). `requirements.txt` pins the exact versions the tables were made
with, so everyone gets the same results.

Windows (PowerShell):
```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

Mac or Linux:
```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Without uv: `py -3.12 -m venv .venv` (Windows) or `python3.12 -m venv .venv` (Mac/Linux), then
`.venv\Scripts\pip install -r requirements.txt` or `.venv/bin/pip install -r requirements.txt`.

**3. Run every step**

```powershell
.venv\Scripts\python src\processing\run_all.py      # Windows
.venv/bin/python src/processing/run_all.py          # Mac or Linux
```

It runs steps 1–10 and the final checks in order (about a minute on a laptop) and prints each step's summary. What each
step does is in the docstring at the top of each script in `src/processing/`.

**4. Confirm it worked**

- The last line printed is `All steps finished.` If any step or check fails, the run stops there with an error
  that names the problem.
- `data/processed/qa/99_checks.md` lists the final checks, all marked `pass`.
- `git status` shows no change in `data/final/`: the rebuilt tables are identical to the committed ones.

## Downloading fresh source data (optional)

Only needed to update the sources, not to rebuild. Run `src/download_public_data.ps1` in PowerShell (Windows
PowerShell 5.1 or PowerShell 7, which also runs on Mac). It downloads only files missing from `data/raw/`; name
files with `-Refresh` (or use `-Refresh all`) to replace existing ones. A new copy replaces the old one only
after it downloads completely.

```powershell
.\src\download_public_data.ps1                         # keys from .env or $env:
.\src\download_public_data.ps1 -CensusApiKey <key>     # or pass keys directly (-NlrApiKey for AFDC)
.\src\download_public_data.ps1 -Refresh massdot_mvc_snapshot_block_group.csv,massdot_mvc_snapshot_zip_code.csv
```

- The Census survey download needs a free Census API key (setup in `data/README.md`). Without one, that file
  is skipped with a warning and the rest still download.
- A full download from an empty `data/raw/` saves about 200 MB; the parcel map (about 50 requests) takes several
  minutes.
- Every download is recorded in `data/raw/download_manifest.csv` (file, date, size, source URL; never a key).
- Some files are processed before saving, so they differ from the source:
  - Map layers (EJ, property audit, parking meters, parcels) are paged through the ArcGIS service and saved as
    GeoJSON in longitude and latitude. Parcels keep only `map_par_id`, with coordinates rounded to six decimals.
  - The Census block-group relationship file is cut from the national file to Massachusetts.
  - The buildings inventory drops `owner_list` (owner names) and quotes every field.
  - The Census survey response is checked to be data before saving, so a bad key fails instead of saving an
    error page. The key is never stored.
- After a refresh, the tables will change: review `git diff --stat data/raw`, rerun `run_all.py`, check the QA
  reports, then commit the new raw files and tables together.
