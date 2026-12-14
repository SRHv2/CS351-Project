# GridShift AI handoff

**CS351 Artificial Intelligence · Earth & Environmental Intelligence · 7 December 2026**

**Status.** The shipped historical replay, model release and scheduler are ready for local review. The latest recorded local suite passed **43 of 43 tests**. FastAPI served a schedule over localhost, the Streamlit process started, and the Prefect verification run promoted a model and preserved it during a controlled failure. The project is published on GitHub: `ci.yml` passes automatically on push (lint, tests, and a `docker compose up --build --wait` with health checks on a hosted runner) and `cd.yml` built and published the container image to GHCR. `train.yml` now retrains automatically **daily** (and on training-code changes): it re-downloads the latest NESO data, retrains on a rolling window, and on a fully gated pass commits the accepted model back to the repository and emails on success. A running API hot-reloads a newly promoted model within ~15 seconds (`api/main.py`). `cd.yml` also deploys and health-checks the published image on the GitHub hosted runner and records its deploy time. A saved browser-driven walkthrough against the two running services and a successful fresh provider response are still needed; a persistent public host is the only optional item that remains.

**Quickest demo.** Extract the ZIP, open the extracted project folder in VS Code, and open a PowerShell terminal. Open [GridShift_Replay.html](GridShift_Replay.html) in your browser for the standalone historical replay. For the full demo, create the Python 3.11 environment and run FastAPI and Streamlit in separate terminals as shown below. The saved model powers the full historical demo without the raw CSV or provider credentials.

## 1. Run the full local demo

### Check the folder and set up Python

The VS Code Explorer should show `HANDOFF.md`, `requirements.txt`, `api/`, `dashboard/` and `models/` at the same level. If Explorer shows only a nested `GridShift-AI` folder, open that inner folder using **File → Open Folder**.

```powershell
Get-Location
Test-Path .\requirements.txt
Test-Path .\api\main.py
Test-Path .\dashboard\app.py
Get-Content .\models\active.json
```

Expect three `True` results and `"version": "20261204T153633Z-e4cf6209"`. Use **64-bit CPython 3.11**. The existing installation was verified with 3.11.9. If you need the Windows x64 installer and launcher, see the [Python 3.11.9 release page](https://www.python.org/downloads/release/python-3119/).

```powershell
py -3.11 --version
py -3.11 -m venv .venv311
.\.venv311\Scripts\python.exe -c "import sys; print(sys.version); print(sys.executable)"
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
.\.venv311\Scripts\python.exe -m pip check
```

If the launcher reports no installed Python but a standard per-user 3.11 install already exists, check it directly and use it to create the environment. For a custom installation, substitute its actual `python.exe` path.

```powershell
$base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
Test-Path $base
& $base --version
& $base -m venv .venv311
```

After creation, run the same pip commands above. In VS Code, install the Microsoft Python extension if needed, press **Ctrl+Shift+P**, choose **Python: Select Interpreter**, and select `.venv311\Scripts\python.exe`. Use **Enter interpreter path** if it is absent from the list. The commands below invoke the environment directly and work without `Activate.ps1`. [VS Code interpreter guide](https://code.visualstudio.com/docs/python/environments).

### Start the API and dashboard

Use separate PowerShell terminals rooted at the extracted folder. Leave both processes running.

**Terminal 1 · API**

```powershell
.\.venv311\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 · Dashboard**

```powershell
$env:GRIDSHIFT_API = 'http://127.0.0.1:8000'
.\.venv311\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats=false
```

| URL | Successful result |
|---|---|
| [Dashboard](http://127.0.0.1:8501) | GridShift AI opens with Grid overview, Energy scheduler, ML laboratory, and MLOps monitoring. |
| [Streamlit health](http://127.0.0.1:8501/_stcore/health) | HTTP 200 and `ok`. This confirms the UI server is up. Submit a job to check its API connection. |
| [FastAPI docs](http://127.0.0.1:8000/docs) | Swagger lists endpoints, including `POST /recommend/schedule`. Swagger assets may need browser access to their CDN. [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) is served directly by FastAPI. |
| [API readiness](http://127.0.0.1:8000/health) | HTTP 200 with `{"status":"ready","version":"20261204T153633Z-e4cf6209"}` for this ZIP. A 503 means the accepted bundle didn't load. |
| [Forecast](http://127.0.0.1:8000/forecast) | HTTP 200 with `source: Historical replay`, an origin, and 24 UTC hourly intervals. |

On a first Streamlit launch, if the terminal displays an optional email prompt, press **Enter** with the field blank. To stop either process, press **Ctrl+C** in its terminal. To restart, repeat its launch command. Restart the API after a model promotion because it loads the accepted release at startup.

| Setting | When it is needed |
|---|---|
| Local replay, live observation requests, and tests | No application credentials. Live observations and first-time package installation need outbound network access. |
| `GRIDSHIFT_API` | Optional for local Streamlit. Defaults to `http://127.0.0.1:8000`. Set it in the dashboard process if the API uses a different port or host. |
| `GRIDSHIFT_MODELS`, `GRIDSHIFT_REPORTS` | Optional overrides. Defaults are `models/` and `reports/` inside the extracted project. Leave unset for the shipped release. Use absolute paths if configuring an isolated training run. |
| `PREFECT_API_URL` | Set only when using a separate Prefect server, for example `http://127.0.0.1:4200/api`. The isolated verification command creates its own test server. |
| `EMAIL_USER` / `EMAIL_PASSWORD` / `EMAIL_TO` | Optional email (Gmail SMTP) notifications for training success/failure. Use a Gmail App Password, not the account password. Local status works without them. Store secrets outside the ZIP and Git. |
| GitHub, GHCR, and hosting | Phase 2 account permissions and settings are listed below. None are needed for the local demo. |

### Walk through the historical scheduler

1. Open **Energy scheduler** and select **Historical replay** in the sidebar. The forecast origin should be **31 December 2025 at 00:00 UTC**.
2. Enter **12 kWh**, **4 kW**, **24 hours maximum duration** and an allowed window of **0 to 24 hours after forecast origin**. Click **Find lowest-carbon window**.
3. Expect **02:00–05:00 UTC** on 31 December 2025, a three-hour run estimated at **1,584.81 g CO₂**. The earliest feasible run is **00:00–03:00 UTC** at **1,609.99 g CO₂**. The estimated difference is **25.18 g lower**. The result should show three alternative windows and the 24-hour forecast chart.
4. Try **3 kWh at 2 kW** for a 90-minute job. Then shorten the allowed window to **0–1 hours** and submit again. An infeasible-request message should appear. Visit **ML laboratory** for held-out metrics and **MLOps monitoring** for the model version, drift and run status.

Confirm the same recommendation directly against FastAPI in a third terminal.

```powershell
$body = @{
  energy_kwh = 12
  power_kw = 4
  earliest = '2025-12-31T00:00:00Z'
  deadline = '2026-01-01T00:00:00Z'
  mode = 'replay'
} | ConvertTo-Json
$result = Invoke-RestMethod 'http://127.0.0.1:8000/recommend/schedule' -Method Post -ContentType 'application/json' -Body $body
$result.recommended
$result.earliest_feasible
$result.savings_g
$result.alternatives
```

You can reproduce the same calculation without a server with `.\.venv311\Scripts\python.exe -m scripts.schedule --energy 12 --power 4 --from-hour 0 --until-hour 24`. The standalone HTML is a packaged replay. When the sidebar requests live data, the API checks whether recent NESO observations are fresh and complete enough to form features. It labels a successful live result and includes the forecast origin and observation age. If the provider fails or the data is stale, it explicitly returns a historical replay and reason. The separate official provider forecast is available via [the official forecast endpoint](http://127.0.0.1:8000/grid/official?kind=forecast). An HTTP 200 from `forecast?mode=live` can still carry replay, so inspect `source` and `fallback_reason`.

### Run checks, get the dataset, and verify Prefect

Run from the project root. The first three checks use the shipped bundle and test fixtures. Node.js is optional for the one browser-replay arithmetic test. Without it, pytest reports that test as skipped.

```powershell
.\.venv311\Scripts\python.exe -m ruff check api dashboard flows scripts src tests
.\.venv311\Scripts\python.exe -m pytest -q -rs
.\.venv311\Scripts\python.exe -m scripts.smoke_test
```

The raw CSV is needed to retrain, rerun the source-data audit, or run Prefect verification. It is optional for both historical demos and the installed web app. If it was omitted, download the official NESO dataset before training. The downloader saves to `data/raw/df_fuel_ckan.csv` and keeps an existing file unless you add `--refresh`. A newer provider snapshot may differ from the archived one. Use the shipped snapshot if you want the original data hash.

```powershell
.\.venv311\Scripts\python.exe -m scripts.download_data
Get-FileHash .\data\raw\df_fuel_ckan.csv -Algorithm SHA256
.\.venv311\Scripts\python.exe -m scripts.verify_prefect
```

Original snapshot SHA-256 is `b2692858a0355d518094d8d1faae1a13cd9d10f81348ac81f33885b1b6eaa47d`. The isolated Prefect check creates `data/cache/prefect-review-*/verification.json`, records a success and a deliberate failure, checks for three acquisition attempts and confirms the main pointer is preserved. The deliberate failure is expected. Trust the command's final exit and verification record. For intentional training and promotion into the main registry, use `.\.venv311\Scripts\python.exe -m flows.training_flow`. See [Prefect server and scheduling instructions](docs/deployment.md#prefect) for the separate server and daily flow.

### Troubleshooting

| Symptom | Likely cause | Exact fix |
|---|---|---|
| `py` missing or `No installed Python found` | Launcher absent, wrong interpreter or inaccessible launcher registration | Open a new PowerShell terminal after installing 64-bit Python 3.11. Run `py -3.11 --version` or use the explicit `$base` fallback above. Create a fresh `.venv311` from that interpreter. |
| `No module named uvicorn`, `streamlit` or `prefect` | Packages were installed into a different Python, or pip failed | Run `.\.venv311\Scripts\python.exe -c "import sys; print(sys.executable)"`. Then run `.\.venv311\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv311\Scripts\python.exe -m pip check`. |
| pip cannot resolve PyPI or reports no versions | Restricted network or index unavailable | Run `Resolve-DnsName pypi.org` and `Test-NetConnection pypi.org -Port 443`. Use an approved network with access. If given a complete matching Windows x64 Python 3.11 wheelhouse, run `.\.venv311\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse -r requirements.txt`. |
| Windows reports a missing file while unpacking or installing a deeply nested package | The extracted folder is under a long path | Extract again to a short writable path such as `C:\Projects\GridShift-AI`, then recreate `.venv311` there. |
| `Activate.ps1` is blocked | PowerShell script execution policy | Run the documented `.\.venv311\Scripts\python.exe` commands directly. |
| Address already in use | Another service owns the port | Run `Get-NetTCPConnection -LocalPort 8000,8501 -State Listen`. Stop your earlier process with Ctrl+C or change API to `--port 8001`, dashboard to `--server.port 8502`, and `GRIDSHIFT_API` to `http://127.0.0.1:8001`. |
| Connection refused, WinError 10013, or unreachable localhost | Missing server, or restricted terminal or network policy | Check both launch terminals, then run `Test-NetConnection 127.0.0.1 -Port 8000`. If a listener exists and the environment still rejects the connection, use an authorized local terminal where localhost is permitted. The CLI and standalone replay remain available. |
| Dashboard shows API unavailable | Uvicorn stopped, wrong endpoint or server not ready | Open [API readiness](http://127.0.0.1:8000/health). Start or restart Terminal 1, confirm status `ready`, then set `GRIDSHIFT_API` and restart Terminal 2. |
| API returns 503, missing file or checksum mismatch | Pointer or bundle missing, edited, or overridden | Run `Get-Content .\models\active.json`. Restore the exact pointer and complete matching bundle from the sender. Remove an unintended override with `Remove-Item Env:GRIDSHIFT_MODELS -ErrorAction SilentlyContinue`. Restart Uvicorn. |
| Live request shows stale or unavailable observations | Provider unavailable or insufficient fresh input | Select **Historical replay** for the fixed demo. Check `.\.venv311\Scripts\python.exe -m scripts.smoke_test` and `Invoke-RestMethod 'http://127.0.0.1:8000/forecast?mode=live'`. Read the source, origin, and fallback reason before presenting a result as live. |
| Prefect cannot reach its API or fails during training | Leftover Prefect URL, blocked loopback, missing CSV or invalid data | For isolated verification, start from a fresh terminal, clear unintended `PREFECT_API_URL` with `Remove-Item Env:PREFECT_API_URL -ErrorAction SilentlyContinue`, then run the dataset and verification commands above. If using a separate Prefect server, open [its health endpoint](http://127.0.0.1:4200/api/health). Inspect the run's printed directory and `verification.json`. |

## 2. What the project does and how it fits together

Electricity drawn at different hours can have different carbon intensity because the generation mix changes. GridShift predicts the next 24 hours for Great Britain and ranks feasible start times for a constant-power task. It multiplies each hour's predicted gCO₂/kWh by the energy used in that hour, including any fractional final hour. It then compares the recommended start with the earliest feasible start. The result estimates emissions using average grid intensity. It does not measure changes to marginal power generation.

- **Training.** `src/data.py` reads and validates the [NESO Historic GB Generation Mix](https://www.neso.energy/data-portal/historic-generation-mix/historic_gb_generation_mix), aligns timestamps, and aggregates complete half-hours to UTC hours. `src/features.py` makes past-only features and purges rows whose targets cross split boundaries. Transforms and thresholds use training data. Selection uses validation data. The final comparison uses held-out data.
- **Release.** The Prefect flow calls the same training stages as the direct Python runner. It acquires data, validates it, fits and evaluates candidates, generates figures and metrics, then gates promotion. An accepted version has a manifest and checksum-verified files. `models/active.json` points to the serving version; failed candidates leave that pointer intact.
- **Serving and review.** FastAPI loads the accepted bundle and exposes predictions, forecasts, scheduling, analytics and monitoring. Streamlit calls FastAPI over HTTP. Its four pages cover grid observations and mix, the scheduler, ML results and release/quality/drift information. Tests exercise features, validation, model selection, API contracts and UI interactions. See the [architecture diagrams](docs/architecture.md).

The modeling window is **1 January 2023 to 31 December 2025 UTC**. The audit selected **52,608 half-hours** and produced **26,304 complete hours**. One timestamp ordering issue was corrected. There were zero missing or duplicate half-hours in the modeled window. Training uses 2023–24, validation uses January–June 2025, and testing uses July–December 2025. The raw snapshot contains dates outside this window. [Data audit](reports/metrics/audit.json) · [Methodology](docs/methodology.md).

| ML task | What it contributes and where to read the implementation | Verified result or artifact |
|---|---|---|
| Classification | Predicts the next-hour carbon category. [learning.py](src/learning.py) · [estimators.py](src/estimators.py) | Random forest **0.9015 macro F1**, **89.99% accuracy**. Last-category baseline F1 **0.8927**, majority **0.1288**. |
| Regression | Estimates next-hour carbon intensity as a number. [learning.py](src/learning.py) | Ridge α=1 **5.747 MAE**, **7.697 RMSE**, **0.9807 R²**. Persistence MAE **8.358**. |
| Time-series forecasting | Predicts each of the next 24 hours and supplies the scheduler. [features.py](src/features.py) · [learning.py](src/learning.py) | Direct multi-output Ridge α=5 **27.555 MAE** and **36.198 RMSE**. Persistence MAE **36.120**, previous-day MAE **37.830**. |
| Dimensionality reduction | Makes grid-mix patterns easier to plot and inspect. [exploration.py](src/exploration.py) | The first two PCA components explain **45.95%** of training variance. |
| Clustering | Groups similar historical grid conditions. [exploration.py](src/exploration.py) | Six clusters selected among K=2–6. Validation silhouette **0.206**. |
| Association analysis | Finds co-occurring generation and carbon categories. [exploration.py](src/exploration.py) | **24 Apriori rules**. The leading low-wind/high-fossil rule for high carbon had **4.03 held-out lift**. |
| Recommendation | Ranks feasible starts and retrieves similar historical profiles. [recommendation.py](src/recommendation.py) · [service.py](src/service.py) | In **733** held-out replays for 12 kWh at 4 kW, **480** were better, **107** worse, and **146** tied against earliest start. Observed intensity implied **329.11 g lower on average**. |

MAE and RMSE above use gCO₂/kWh. Replays overlap and their results are dependent. The forecast chooses the start. The backtest uses actual recorded intensity after that choice to score it. [Metrics](reports/metrics/metrics.json) · [Analytics](reports/metrics/analytics.json) · [Backtest](reports/experiments/backtest.csv) · [Experiments](reports/experiments/experiments.csv).

### Folder map

| Folder | What's inside |
|---|---|
| [src/](src/), [flows/](flows/), [scripts/](scripts/) | Data, ML, artifact registry and inference, Prefect flow, and run/check/download commands |
| [api/](api/), [dashboard/](dashboard/) | FastAPI routes, Streamlit, and lightweight replay source |
| [tests/](tests/), [notebooks/](notebooks/) | Data, model, service and UI tests, and four teaching notebooks |
| [models/](models/), [reports/](reports/) | Active bundle, metrics and figures, experiment CSVs and execution evidence |
| [docs/](docs/), [.github/workflows/](.github/workflows/) | CS351 statement, project report, technical notes and GitHub workflows |

## 3. Requirements and current evidence

| CS351 item | Implementation and evidence | Remaining work |
|---|---|---|
| **Required** domain, problem and seven ML tasks | Earth & Environmental Intelligence. All seven tasks in the shared workflow as shown above. [Official statement](docs/project_requirements.pdf) · [Coverage matrix](PROJECT_SPEC.md). | Demonstrate the connected dashboard views in the final review. |
| **Required** FastAPI predictions and multiple input types | [API](api/main.py) supports JSON, numeric features and CSV uploads. Latest local logs show health/docs and scheduler over HTTP. The passing suite covers classification, regression, CSV validation, forecast and monitored release behavior. [Test summary](reports/tests.json). | Save the full browser-to-API demo and successful fresh live-provider evidence. Predictions and all acceptance checks can use replay. |
| **Required** Prefect workflow, error handling, retry and notifications | [Flow](flows/training_flow.py) and [recorded verification](reports/local-prefect-verification.json). Successful flow `b5a99e53-96e1-4e27-9a30-7b933f9eeb15` promoted isolated version `20261206T181202Z-ca54e4f3`. Controlled failure `e16371e6-64bb-4133-8f4f-9becd4ad008e` recorded three acquisition attempts and preserved the main pointer. | Local success/failure status is verified. To provide external notification evidence for the CS351 requirement, capture success and failure notifications through an approved test channel. Daily serving is configured, email notifications are wired, and a gated pass commits the model back. A scheduled-run receipt and email screenshots are still pending. |
| **Required** automated data, model and drift checks | [Tests](tests/) include schema, leakage, quality gates, replay, drift and UI-to-ASGI checks. PSI is used both for monitoring and as a release gate: [`drift_stable`](src/pipeline.py) compares the held-out test window against the matching calendar months of training and refuses a release when more than a third of features drift. [Test summary](reports/tests.json) records 43 passed, zero failures/errors/skips. | Save the GitHub run and its JUnit artifact. |
| **Required** experiments, comparisons and interpretation | Baselines and alternatives, 13 supervised candidates, 22 figures, learning curves and educational NumPy gradient descent. [Figures](reports/figures/) · [Model audit](reports/local-review-model-audit.txt). | Add measured CI/deployment timing and discuss Prefect reliability using the recorded retry/failure evidence. |
| **Required** Docker and GitHub CI/CD, source and deployment | Published on GitHub `main`. [CI](.github/workflows/ci.yml) passes on every push and builds/runs the containers on a hosted runner; [release](.github/workflows/cd.yml) built and pushed the image to GHCR; [training](.github/workflows/train.yml) retrains **daily**, on training-code changes, and on manual dispatch, committing the accepted model back. `cd.yml` then deploys the published image on the hosted runner, health-checks both services and records the pull-to-ready time. [Dockerfile](Dockerfile) targets Python 3.11. | Collect run/build evidence (Action URLs, image digest, build time, image size, recorded deploy time). A persistent public host is optional. |
| **Optional CS351 bonus** Docker Compose orchestration | [Local Compose](docker-compose.yml) covers API, Streamlit and optional Prefect server/training. [Release Compose](compose.release.yml) uses the approved image digest. There is no separate database service. | Verify the container topology and check with the instructor if the bonus specifically requires a database. |
| **Required** project report | [Report PDF](docs/GridShift_AI_Report.pdf), [architecture](docs/architecture.md), [methodology](docs/methodology.md), and [viva guide](docs/viva_guide.md). | The PDF's execution table predates the later Python 3.11 and Prefect runs. Use this handoff for current status, then incorporate the latest test, Prefect and Phase 2 receipts in the final submission report. |

**Evidence chronology.** [The earlier portable log](reports/local-review-tests.txt) recorded 34 passed and seven skipped in a restricted session. The later [test summary](reports/tests.json) supersedes that result for the laptop run. Existing `reports/local-api.out.log` and `reports/local-api.err.log` record `GET /health`, `GET /docs` and `POST /recommend/schedule` returning 200. `POST /schedule` is only the lightweight replay server route. The earlier 404 on that route was followed by a successful request to the correct FastAPI endpoint. `reports/local-streamlit.out.log` confirms the dashboard was listening on port 8501. [The dashboard test](tests/test_dashboard.py) sends requests through ASGI and covers all four views, a normal job, a fractional job, and an infeasible window. This is separate from a manual browser verification over the two running services. `reports/workflow.json` still shows the original direct training run because the successful Prefect verification used an isolated registry and report folder.

## 4. ZIP checklist

**Include**

- Root guides and configuration, including `HANDOFF.md`, `README.md`, `START_HERE.md`, `PROJECT_SPEC.md`, `PROGRESS.md`, `AGENTS.md`, `requirements.txt`, `pyproject.toml`, `GridShift_Replay.html`, `Dockerfile`, `docker-compose.yml` and `compose.release.yml`.
- Source directories `api/`, `dashboard/`, `src/`, `flows/`, `scripts/`, `tests/` and `notebooks/`. Include hidden project configuration `.streamlit/config.toml`, `.github/workflows/{ci,train,cd}.yml`, `.gitignore`, `.dockerignore` and the placeholder-only `.env.example`.
- **Keep [models/active.json](models/active.json) and the entire [models/20261204T153633Z-e4cf6209/](models/20261204T153633Z-e4cf6209/) directory together.** The API verifies its manifest and needs the data and artifact files, including `history.npz` and `analogs.npz`. Include `manifest.json`, `models.json`, `metrics.json`, `analytics.json`, `audit.json`, `backtest.csv`, `experiments.csv` and `figures/`. Keep names and file contents intact.
- `docs/`, `reports/metrics/`, `reports/experiments/`, `reports/figures/`, `reports/tests.json`, `reports/workflow.json`, `reports/local-review-release.json`, `reports/local-review-model-audit.txt`, `reports/local-review-tests.txt` and `reports/local-prefect-verification.json`. Monitoring displays the test and workflow records. Figures and reports let your friend review the experiments.
- **Optional for demo, recommended for exact retraining:** `data/raw/df_fuel_ckan.csv` (about 63 MB before compression). Serving reads the packaged history and model bundle. With the CSV omitted, retraining requires a network download or a separately supplied copy.

**Exclude**

- `.venv/`, `.venv311/` and other local environments. Recreate them after extraction.
- Local credentials, real `.env` or `.env.local` files, Streamlit secrets, webhook URLs, tokens, key files, private VS Code settings, and local provider configuration.
- `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.prefect/`, `data/cache/`, generated `data/processed/`, and disposable server logs such as `reports/local-*.log`. Keep the listed evidence files. Existing `.git/` metadata is optional and can be left out of the friend-to-friend ZIP. Create a clean Git repository later if the extracted folder has no `.git` directory.
- Any previous ZIP, installers or environment wheel caches. Look inside your archive before sending it and confirm the model pointer and its folder are under the same extracted project root.

## 5. Handoff verification

The handoff audit resolved 50 distinct relative file links across the three entry guides, parsed nine PowerShell blocks, checked every dependency pin against the installed Python 3.11.9 environment, and verified the active release checksums and its 22 figures. The latest recorded laptop test summary and Prefect record are linked in section 3.

I copied the app, configuration and shipped bundle into a separate temporary folder with spaces in its name. The copy had no raw CSV, existing Git metadata or project caches. I created a fresh virtual environment there. This session could not reach the package index, so I populated that test environment with a copy of the matching installed packages. In the copy, pip check and Ruff passed. The smoke test reproduced the 12 kWh schedule and three alternatives. A restricted pytest run passed **34 core tests** and skipped the one real-socket test on WinError 10013. The full pytest attempt stalled in this environment. A separate diagnostic showed Windows Python's asyncio event loop stalled while opening its internal loopback socket, and the API launch did not reach readiness here. A first Streamlit launch reached its optional email prompt. A fresh online dependency installation, a clean-copy browser walkthrough, and a fresh live-provider response remain unverified in this session. The prior successful local HTTP, full-suite and Prefect evidence still applies to the original laptop run.

## 6. Phase 2 ordered checklist

Phase 2 requires owner authorization. The budget is strictly **$0**. Verify the current account plan and quotas before using external resources. Use no paid upgrades or trials. If a free quota, permissions or capacity prevents completion, record the blocker and keep the local demo available.

### 1. Build and smoke-test the existing containers

**Exists.** The [Dockerfile](Dockerfile) targets Python 3.11. [Local Compose](docker-compose.yml) serves FastAPI and Streamlit and has a separate training profile. [Release Compose](compose.release.yml) expects an image reference in `GRIDSHIFT_IMAGE`. Earlier evidence covers Compose configuration only.

**Do.** Start the Docker Desktop Linux engine. Stop the local Python processes if they occupy ports 8000 or 8501. From the project root run:

```powershell
docker version
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
Invoke-RestMethod 'http://127.0.0.1:8000/health'
Invoke-RestMethod 'http://127.0.0.1:8501/_stcore/health'
```

Submit the historical scheduling request from section 1, then use `docker compose down`. To verify the containerized training profile, prepare the raw data, run `docker compose --profile training up -d --wait prefect` and `docker compose --profile training run --rm train`. This mounts the working model and report folders and may promote a new release. Use an isolated project copy for that check so the shipped pointer stays intact. Restart the API after promotion.

**Save.** Engine and Compose versions, build output, image ID and size, starting-to-ready durations, health responses and schedule evidence. Keep container training logs and its run ID if tested.

### 2. Prepare GitHub and push only after authorization

**Exists.** Local `main` with no commits or remote at audit time. The existing `.gitignore` excludes the raw CSV and standard caches. It is not a full list of everything safe to publish.

**Do.** Confirm the owner, repository name and visibility. Inspect `git status --short --ignored` and stage by allowlist after review. Keep the accepted bundle, workflow files, code and approved evidence. Review the supplied academic PDFs, student or instructor information, dataset attribution, raw and derived dataset licensing, and model artifacts before public release. Check tokens, `.env*`, IDE settings and server logs. Do not use `git add .` before this review. Check `git diff --cached --name-only` and `git diff --cached --stat`. Only after authorization and review, create the first commit, set the reviewed remote and push `main`.

**Save.** Approved visibility, repository URL and commit SHA. GitHub Free supports protected environment features on authorized public repositories. If the repository must stay private, verify account limits and use explicit manual approval where protected environments are unavailable. Do not change repository visibility or buy a plan to work around the restriction. [GitHub environment requirements](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments).

### 3. Run CI and the real-data training workflow

| File | Run and verify | Evidence to retain |
|---|---|---|
| [ci.yml](.github/workflows/ci.yml) | On an approved push or PR, confirm pins and lint, pytest, fixture data and model checks, saved-release smoke, container build and both health checks. It reads the accepted bundle already in Git. | Action URL and run ID, commit, JUnit artifact named `verification`, model version and health logs. |
| [train.yml](.github/workflows/train.yml) | **Real NESO training** runs **daily**, on training-code changes, and on manual dispatch; it `--refresh`es the latest data, runs real-data Prefect training, gates (including `drift_stable`), promotes and smoke-tests. On a gated pass it commits the accepted model + reports back to `main` (keeping the last 7 versions) and emails on success; `contents: write` is required. | Dataset hash, Prefect run ID/status, gate results, resulting manifest, metrics, the commit it pushes, and `real-data-release` artifact. |
| [cd.yml](.github/workflows/cd.yml) | After CI and model review, manually start **Publish and deploy approved image** from the default branch (deploy input defaults on). It repeats CI, publishes the image to GHCR, then deploys it on the hosted runner — pull, compose up, health-check both services, record pull-to-ready time, tear down. | CI and release run IDs, image digest, the package output, and the recorded deploy time from the run summary. |

The `cd.yml` publish job uses GitHub's automatic `GITHUB_TOKEN` with `packages: write`; its deploy job needs only `packages: read` and runs entirely on GitHub's hosted runner (no self-hosted runner, `production` environment or `ENABLE_GRIDSHIFT_DEPLOY` variable — those were removed). `train.yml` needs `contents: write` to commit the daily refreshed model, and its email secrets (`EMAIL_USER`, `EMAIL_PASSWORD`, `EMAIL_TO`) are optional. Check organization and package write policies. The hosted-runner deployment is ephemeral; a persistent public host (e.g. Render or a VPS pulling the GHCR digest) is optional future work — a private GHCR pull on such a host needs a read-only registry credential.

Use standard runners and confirm included usage, artifact retention and a budget that actually **stops** metered usage at $0 where available. Public standard-runner CI is included, subject to account policies. Private usage and artifact storage can consume allowances. Stop before any billable path. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Budget controls](https://docs.github.com/en/billing/how-tos/set-up-budgets).

### 4. Publish and pin the approved image

**Exists.** The release workflow tags `ghcr.io/<owner>/<repo>:<commit-sha>` and returns a digest. It does not implicitly import artifacts from a separate training run.

**Do.** Ensure the commit carries the intended active pointer and bundle. After authorized publication, check that the package exists with reviewed visibility. Pull the approved `ghcr.io/<owner>/<repo>@sha256:<digest>`, set `GRIDSHIFT_IMAGE` to that reference in an authorized test environment, and use `docker compose -f compose.release.yml up -d --wait --wait-timeout 180`. Confirm serving version and the replay schedule. Stop local services that occupy the same ports first.

**Save.** The tag, full digest, model version, registry permission/visibility decision, and the successful digest-pinned smoke. GitHub currently documents GHCR container image storage and bandwidth as free. Recheck before publishing. [GitHub Packages billing](https://docs.github.com/en/billing/concepts/product-billing/github-packages).

### 5. Deploy a working free demo

**Vercel Hobby, checked against the app's requirements.** Vercel can run FastAPI as a Python function. The current Streamlit app requires a persistent WebSocket to its server, and Vercel Functions cannot act as a WebSocket server. The full existing two-service demo is therefore incompatible with Vercel Hobby alone. A FastAPI-only preview or hosted static replay would cover only part of the project. Neither a Vercel deployment nor a deployed browser demo has been run. [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi) · [Vercel WebSocket limits](https://vercel.com/docs/limits#websockets) · [Streamlit server architecture](https://docs.streamlit.io/develop/concepts/architecture/architecture).

**Render Free fallback.** Create two **Free Web Services** for a short demo, using the approved commit with the Dockerfile or the approved image digest. Render supports inbound WebSockets. Use the public API URL for the dashboard because Free services cannot receive private-network traffic. Keep training and Prefect local or on GitHub's included runner allowance. A public endpoint in this project has no application auth. Review its contents and get approval before exposing it.

| Service | Phase 2 runtime configuration | Check |
|---|---|---|
| API | Dockerfile default `python -m uvicorn api.main:app --host 0.0.0.0 --port 8000`. Set Render `PORT=8000` to match. Bake in the reviewed model pointer and bundle. | Public `https://<api-service>.onrender.com/health` returns expected version. Also check `/docs`, 24-slot `/forecast` and the schedule. |
| Streamlit | For a Git-backed Docker service, set **Docker Command** to `python -m streamlit run dashboard/app.py --server.address=0.0.0.0 --server.port=8501 --browser.gatherUsageStats=false` and set `PORT=8501`. Set `GRIDSHIFT_API=https://<api-service>.onrender.com`. If the selected image-backed workflow cannot override the command, use the Git-backed option or publish a reviewed dashboard-specific image in Phase 2. | Public `https://<dashboard-service>.onrender.com/_stcore/health` responds. Open the dashboard, wait for cold start and submit the 12 kWh demo. Verify UI and API for the same accepted version. |

Render's Free instance is **512 MB** and the **750 instance hours per workspace per month** are shared. Two services cannot both run continuously for an entire month under that allowance. Free instances may sleep after inactivity and their filesystem is ephemeral. Use the bundled release, monitor build, bandwidth and instance quotas, and use a free setup without a payment method or with spend capped at zero. Check cold-start behavior, memory, actual WebSocket sessions and visible schedule results. If the full dependency image fails or either service exceeds the quota, document the concrete failure. Evaluate a smaller inference-only build under the same $0 ceiling before attempting deployment again. [Render Free limits](https://render.com/docs/free) · [Compute plans](https://render.com/docs/compute-plans) · [WebSockets](https://render.com/docs/websocket) · [Docker command](https://render.com/docs/docker) · [Image-backed services](https://render.com/docs/deploying-an-image).

### 6. Close the submission evidence and viva

- Record the reviewed **commit SHA, model version, dataset hash, CI/training/release URLs and run IDs, image tag and digest, deployed API and dashboard URLs, and date/time of each check**.
- Save health responses, a forecast and schedule from the deployed API, and a screenshot of Streamlit displaying the matching result. Record which mode was used. Include the cold-start and warm smoke results, and compare measured build-to-ready times under comparable conditions before claiming any CI/CD speed improvement.
- Keep the previous accepted model version and image digest. For rollback, deploy the prior approved digest or revert to the prior approved host deploy, then repeat health, forecast and schedule checks and record the result. If a rollback was not exercised, report that status. Add the evidence to the project report and use the [viva guide](docs/viva_guide.md) for the walkthrough.
