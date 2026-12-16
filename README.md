# GridShift AI

**Earth & Environmental Intelligence · CS351 Artificial Intelligence · GIKI**

GridShift estimates the hourly carbon intensity of Great Britain’s electricity grid and schedules a flexible, constant-power workload within a user’s availability. A forecast is useful only if the selected window performs well when the actual grid outcome becomes known. The project evaluates that downstream decision as well as the forecast error.

**Start with [HANDOFF.md](HANDOFF.md)** for setup, the reproducible demo, and current verification evidence. [START_HERE.md](START_HERE.md) is the short entry point, and [HOW_TO_USE.md](HOW_TO_USE.md) is a plain-English guide to running and clicking through the app. The project is published on GitHub with CI, scheduled/triggered retraining and image publishing all passing; host deployment is the remaining step. The project includes a trained release and its report. The raw snapshot is optional for serving and needed for exact retraining.

## Dashboard at a glance

After following [START_HERE.md](START_HERE.md), open the dashboard at [localhost:8501](http://127.0.0.1:8501) and choose a page from the sidebar:

| Page | What to explore |
|---|---|
| Schedule a job | Enter an electricity job and find a cleaner time to run it. |
| Live grid | Explore grid carbon intensity and recent history. |
| Model insights | Review model performance and the supporting analyses. |
| System health | Inspect data quality, model drift and training status. |

For a first walkthrough, keep **Data source → Demo data (recommended)** selected to use the saved real observations included with the project. Dashboard times are in **UTC**. See [HOW_TO_USE.md](HOW_TO_USE.md) for the full interface guide.

## Results from the included release

Training ran on real observations with a fixed seed of 351. Model choice used validation scores. The final test period was July through December 2025.

| Decision | Selected model | Test result | Comparison |
|---|---|---:|---:|
| Next-hour category | Random forest, 15 trees, max depth 6 | Macro F1 0.9015, accuracy 0.8999 | Last category F1 0.8927, majority 0.1288 |
| Next-hour carbon intensity | Ridge, alpha 1 | MAE 5.747, RMSE 7.697, R² 0.9807 | Persistence MAE 8.358 |
| Next 24 hours | Direct multi-output Ridge, alpha 5 | MAE 27.555, RMSE 36.198 | Persistence MAE 36.120, previous day 37.830 |
| Flexible 12 kWh workload at 4 kW | Forecast-ranked continuous window | 329.11 g lower realized emissions on average | 480 better, 107 worse and 146 ties in 733 replays |

Errors are in gCO₂/kWh. Scheduling differences use average carbon intensity, so they estimate a difference between operating times. Actual avoided emissions require a marginal emissions model. Overlapping 24-hour windows at six-hour strides are statistically dependent.

## Data and reproducibility

The primary dataset is the NESO Historic GB Generation Mix, resource `f93d1835-75bc-43e5-84ad-12472b180a98`, provided under the NESO Open Data Licence. See the [dataset and data dictionary](https://www.neso.energy/data-portal/historic-generation-mix/historic_gb_generation_mix). The national provider API supplies separate live data and forecasts. [Carbon Intensity API documentation](https://carbon-intensity.github.io/api-definitions/).

The NESO snapshot covers 1 January 2009 to the present and is re-downloaded on every scheduled training run. The model uses a **rolling, expanding window**: all hours from 1 January 2023 up to the newest observation, with the most recent year held out as the test set and the 180 days before that as the validation set (about a two-year training window) (all chronological, no shuffling — see `src/config.py`). Each daily retrain advances these windows and ingests the latest data, so recent months are included rather than discarded. One row-order inversion in the source is corrected by timestamp alignment; duplicates, missing half-hours, off-grid readings and out-of-range values are audited and quarantined. The exact coverage, row counts and split boundaries for the live release are recorded in `reports/metrics/audit.json` and `reports/metrics/metrics.json` (shown on the dashboard's System health page), because they change with each retrain. The headline test results come from a **walk-forward (rolling-origin) backtest** over the full test year (`src/walkforward.py`): the selected models are refit day-by-day on only the data available up to each cutoff, scored forward, and reported overall and split by winter/summer, with a per-day scheduler backtest versus running immediately and versus the oracle (see the dashboard's Model insights → "Walk-forward (test year)").

`data/raw/df_fuel_ckan.csv` is checked first. If absent, `python -m scripts.download_data` fetches the official resource. Use `--refresh` to validate a download before replacing the local snapshot. A later provider revision can produce different metrics. The complete hash, schema, column quantiles, intervals and correlation matrix are in [audit.json](reports/metrics/audit.json).

## Project map

| Location | Contents |
|---|---|
| `src/data.py`, `src/features.py` | Real-data ingestion, auditing, hourly aggregation, gap handling and temporal splits |
| `src/estimators.py`, `src/learning.py`, `src/evaluation.py` | Scaled Ridge, softmax, bootstrap forests, rolling-origin validation and metrics |
| `src/exploration.py`, `src/recommendation.py` | PCA, K-means, Apriori, historical analogue retrieval via the service, scheduling and backtesting |
| `src/service.py`, `src/live.py` | Immutable inference context, verified artifacts, live requests and explicit historical replay |
| `api/`, `dashboard/` | FastAPI, Swagger, four Streamlit pages and lightweight replay viewer |
| `flows/`, `scripts/`, `tests/` | Prefect flow, local training and scheduling commands, portable suite and FastAPI tests |
| `models/`, `reports/`, `notebooks/` | Accepted version, JSON/CSV evidence, figures and four reusable notebooks |
| `docs/`, `.github/workflows/` | Original PDFs, project report, explanations, CI, retraining and deployment |

## REST interface

| Method and path | Input or result |
|---|---|
| GET `/health`, `/models`, `/monitoring` | Model readiness (503 if unavailable), manifest, feature names, category thresholds, audit and drift |
| GET `/grid/current`, `/forecast` | Mode `replay` or `live`. Optional explicit UTC replay origin. Every result carries dates and source |
| GET `/grid/history`, `/grid/official` | Historical observations with optional exclusive end, or a separate official current/forecast payload |
| GET `/metrics`, `/analytics/{kind}` | Model scores, or `pca`, `clusters` and `associations` |
| POST `/predict/classification`, `/predict/regression` | JSON with a replay `origin` or complete numeric `features` using names from `/models` |
| POST `/predict/batch` | Multipart UTF-8 CSV field named `file`, with an `origin` column or all numeric feature columns, max 1 MB / 1,000 rows |
| POST `/recommend/schedule`, GET `/recommend/analogs` | Energy, power and UTC constraints, or five training profiles with their observed 24-hour trajectories |

```powershell
$workload = @{energy_kwh=12; power_kw=4; earliest='2025-12-31T00:00:00Z'; deadline='2026-01-01T00:00:00Z'} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/recommend/schedule -Method Post -ContentType application/json -Body $workload
```

## Models, workflows and limitations

A clean Python 3.11 environment is the target for the pinned full-stack dependencies. The latest laptop run used Python 3.11.9. The numeric implementation uses NumPy and writes plain JSON coefficients and compressed numeric arrays. Scaling uses scikit-learn StandardScaler when installed and its training-mean/population-variance equivalent in the offline execution path. The model parameters, forecast and scoring logic are shared across both paths.

The local runner and Prefect call the same training functions. A versioned directory retains the dataset hash, fitted models, scaler statistics, exact metric values and figures. The service loads and checks its accepted version once. Times are UTC, power is MW, energy is kWh in the scheduler, and power is assumed constant during operation. Data publication delays, demand response, electricity prices, weather forecasts and equipment controls are outside the measured experiment. The H+24 test MAE reached 34.60 gCO₂/kWh.

**Automation and release safety.** `train.yml` retrains **daily** (03:00 UTC), on training-code changes, and on manual dispatch. Each scheduled run re-downloads the latest NESO data (`--refresh`), retrains, and — only if every acceptance gate passes — promotes the new model and **commits it back to the repository**, so the repo's model stays current automatically. Any running API picks up a newly promoted model within ~15 seconds by re-checking the active-model pointer (hot-reload, `api/main.py`), so updates reach users without a restart. Because promotion is gated, a worse or badly-drifted candidate is rejected and the previous model keeps serving. A `drift_stable` gate blocks a release when more than a third of features drift, measured as the held-out test window against the matching calendar months of training (PSI, 0.25 alert). Model selection picks whichever candidate scores best on validation with the simple baselines registered too, so a strong baseline can legitimately be selected; the chosen algorithm per task is recorded in the release manifest. Automated ML testing uses PSI drift plus the pytest suite (data integrity, leakage, performance gates) as the open-source equivalent of DeepChecks. `cd.yml` builds and publishes the GHCR image and then deploys it on the GitHub hosted runner — pulling the digest, bringing up `compose.release.yml`, health-checking both services and recording the pull-to-ready time — so deployment and its speed are verified in CI.

**Known limitations.** The dashboard's live drift panel compares the most recent 168 hours and is inherently noisy on that small a sample, so it is for inspection, not gating (the release gate uses the six-month window instead). Model selection is purely validation-driven, so on some data a persistence baseline can be selected over the learned model for a task (the manifest records which); the richer models remain implemented and evaluated either way. The CI deployment is ephemeral — a persistent public host is optional future work, so "updates reach everyone" currently means any running instance and the committed repo model, not a permanent public URL. There is no recorded successful live-provider response or browser walkthrough yet.

[Project report](docs/GridShift_AI_Report.pdf) · [Methodology](docs/methodology.md) · [Architecture](docs/architecture.md) · [Deployment and configuration](docs/deployment.md) · [Verification log](PROGRESS.md) · [Requirements coverage](PROJECT_SPEC.md).
