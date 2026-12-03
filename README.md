# Boston EV Charger Placement

Where should Boston add public charging ports, given projected EV ownership, limited home charging, candidate
sites and a budget?

## Next steps: pick yours

The data is ready in `data/final/` (CSV files; no code needed to open them). Each guide is one page: the files
to use, a recipe, what is already decided, and what you decide.

| step | guide | main table |
|---|---|---|
| 1. Forecast EVs per block group | [`docs/step1_forecast.md`](docs/step1_forecast.md) | `panel_bg_quarter.csv` |
| 2. Unmet demand (ports needed minus ports nearby) | [`docs/step2_unmet_demand.md`](docs/step2_unmet_demand.md); built: [`docs/step2_method.md`](docs/step2_method.md) | `block_groups.csv` → `step2_demand_bg.csv` |
| 3. Choose sites and ports (optimization) | [`docs/step3_optimization.md`](docs/step3_optimization.md) | `candidate_sites.csv`, `distances_*.csv` |

Read ID columns as text: `pd.read_csv(path, dtype={"GEOID": str})`.

Big decisions already made, and what the team still has to decide: [`docs/decisions.md`](docs/decisions.md).

## Forecasts and review maps

- [Final forecasting notebook](boston_ev_annual_change.ipynb) compares annual-change and count models with recent growth. Run it from the repo root with the prepared panel in data/final.
- [Yearly comparison maps (PDF)](docs/annual_q4_comparison_atlas.pdf) cover 2020–2027 Q4, followed by a 2021–2026 average map.
- [Step 2 primary forecast (2025 Q4)](data/final/step2_forecasts_2025q4.csv) starts from the stable 2024 Q4 block-group counts.
- [Step 2 scenario (2027 Q4)](data/final/step2_scenario_2027q4.csv) starts from the estimated 2026 Q4 block-group counts.

[Fitted models and portable parameters](models/ev_forecast/) are available for reuse. Raw-count Lasso is the default Step 2 forecast.

Both forecast CSVs cover 556 modeled block groups and include Elastic Net, Lasso, and recent-growth forecasts. Join them to block_groups.csv on GEOID as text. These are forecast exports from the modeling workflow.

## Rebuilding the data (optional)

The tables are already committed. To rebuild them from the source files in `data/raw/` (about a minute):

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python src\processing\run_all.py
```

Mac/Linux commands and how to download fresh sources: [`docs/reference/rebuilding.md`](docs/reference/rebuilding.md).

## Reference (only if you need details)

- [`docs/reference/columns.md`](docs/reference/columns.md): every column of every table
- [`docs/reference/processed_data_dictionary.md`](docs/reference/processed_data_dictionary.md): the intermediate files in `data/processed/`
- [`data/README.md`](data/README.md): data sources

Do not commit API keys or personal information.
