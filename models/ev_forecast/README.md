# Fitted EV forecast models

For Step 2, start with the raw-count Lasso column in the [2025 Q4 forecast](../../data/final/step2_forecasts_2025q4.csv).
The [2027 Q4 export](../../data/final/step2_scenario_2027q4.csv) is a scenario from estimated 2026 Q4 block-group counts.
The two CSVs already contain forecast counts. Join them to [block_groups.csv](../../data/final/block_groups.csv)
on GEOID as text. Use the 556 groups with model_block_group set to True. The other 25 groups were excluded from
forecasting and should be treated as unscored.

## Performance and model choice

The strongest model on block-group MAE among the published forecast columns was raw-count Lasso. The annual-change
Lasso was effectively tied in the broader experiment (both round to 2.62). Raw-count Ridge had the lowest pooled RMSE
of the three packaged regressions.

| Method | 2024 MAE | 2024 RMSE |
|---|---:|---:|
| Raw-count Lasso | 2.62 | 4.10 |
| Annual-change Elastic Net | 2.63 | 4.12 |
| Raw-count Ridge | 2.63 | 4.09 |
| Recent growth | 3.20 | 4.67 |

Scores use 2,224 matched block-group quarters. The comparison is retrospective and uses some feature vintages
released after their historical forecast origins. The packaged models are production refits on all 8,896 eligible
examples through the 2024 Q4 target, so the scores describe their holdout predecessors.

## Apply the fitted models

The [parameters file](parameters.json) lists the ordered feature names, imputation medians, scaling means and
scales, regression coefficients, intercepts, and regularization settings. To score without scikit-learn,
fill missing feature values with the listed medians and standardize each feature as (value − mean) / scale.
Add the intercept to the sum of standardized values times their coefficients. For annual-change Elastic Net,
add the original EV count, ev_count_adj. Floor the final forecast at zero. Forecasts are expected counts and
can be fractional.

For Python, install the [recorded dependencies](requirements.txt) in a virtual environment and load a trusted
.joblib file from this folder. Run this example from the repository root:

~~~python
import joblib
import pandas as pd

bundle = joblib.load("models/ev_forecast/raw_count_Lasso.joblib")
rows = pd.read_csv("data/final/panel_bg_quarter.csv", dtype={"GEOID": str})
origin = rows.loc[rows["quarter"].eq("2024Q4") & rows["model_block_group"]].copy()
estimate = bundle["estimator"].predict(origin[bundle["features"]])
if bundle["target"] == "annual_change":
    estimate += origin["ev_count_adj"].to_numpy()
origin["forecast_ev_count"] = estimate.clip(min=0)
~~~

The model horizon is four quarters. Recent growth is a formula rather than a fitted pipeline:
max(0, 2 × current adjusted EV count − adjusted EV count four quarters earlier).
