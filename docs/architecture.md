# System design

## Complete system

```mermaid
flowchart TD
  CSV["NESO CSV snapshot"] --> Audit["UTC audit and hourly grid"]
  Audit --> Learn["Training and validation"]
  Learn --> Gate{"Release checks pass?"}
  Gate -->|Yes| Models["Versioned model bundle"]
  Gate -->|No| Fail["Retain active version"]
  Models --> API["FastAPI inference"]
  NESO["NESO recent observations"] --> API
  Official["Official national forecast"] --> API
  API --> UI["Streamlit dashboard"]
```

The raw snapshot remains available for repeatable training. The running API verifies file checksums and reads immutable coefficients and history once on startup. Official forecasts have their own endpoint. The scheduling service uses the model selected by validation.

## Data and ML methodology

```mermaid
flowchart TD
  Raw["Half-hour observations"] --> Audit["Validate and quarantine ambiguous slots"]
  Audit --> Grid["Regular hourly grid"]
  Grid --> Origin["Past-only features at origin"]
  Grid --> Mix["Observed fuel shares"]
  Origin --> Split["Purge targets crossing calendar splits"]
  Split --> ML["Train one-hour and direct 24-hour models"]
  Mix --> Explore["Train PCA, K-means and Apriori"]
  ML --> Valid["Select with validation metrics"]
  Valid --> Test["Rolling-origin test and scheduling backtest"]
  Explore --> Test
```

## Prefect orchestration

```mermaid
flowchart TD
  Start["Acquire snapshot with retries"] --> Check["Validate, preprocess and build features"]
  Check --> Train["Fit candidates"]
  Train --> Eval["Evaluate predictions and schedules"]
  Train --> Explore["Analyze generation profiles"]
  Explore --> Checks["Calculate release gates"]
  Eval --> Checks
  Checks --> Candidate["Write candidate and figures"]
  Candidate --> Gate{"Checks and checksums valid?"}
  Gate -->|Yes| Promote["Replace active pointer and notify"]
  Gate -->|No| Reject["Preserve active pointer and log failure"]
```

Transient acquisition errors retry twice. A failed stage is recorded in the local workflow status, with an optional email notification. The numerical runner executes the same stages without an orchestration service.

## GitHub Actions CI/CD

```mermaid
flowchart TD
  PR["Push or pull request"] --> CI["Ruff, pytest and ML smoke"]
  CI --> Container["Build and check Compose services"]
  Trigger["Training: daily, on training-code change, or manual"] --> Real["Download latest NESO data and train"]
  Real --> Gate2{"Drift and performance gates pass?"}
  Gate2 -->|Yes| Promote["Promote, commit model to repo, email success"]
  Gate2 -->|No| Keep["Keep active version"]
  Promote --> Reload["Running servers hot-reload within ~15 s"]
  Release["Manual release on default branch"] --> Rerun["Repeat CI checks"]
  Rerun --> GHCR["Publish approved image digest"]
  GHCR --> Host["Hosted runner pulls, deploys, checks health, records deploy time"]
  Host -->|Failure| Rollback["Tear down; keep previous"]
```

A promoted model reaches clients two ways: the daily run commits it back to the repository (so anyone pulling or redeploying gets it), and any already-running API re-checks the active-model pointer every ~15 seconds and swaps in a new accepted version without a restart (`api/main.py`).

## Container topology

```mermaid
flowchart TD
  Browser["Browser"] --> Dashboard["Streamlit :8501"]
  Dashboard --> API["FastAPI :8000"]
  API --> Bundle["Read-only models and reports"]
  Trainer["Training container"] --> Bundle
  Trainer --> Raw["Persistent data mount"]
  Trainer --> Prefect["Prefect server :4200"]
  Prefect --> State["Prefect state volume"]
```

## Prediction and decision flow

```mermaid
flowchart TD
  Origin["User selects live or replay"] --> Ready{"Recent inputs complete?"}
  Ready -->|Yes| Inputs["Live history"]
  Ready -->|No| Replay["Dated historical replay"]
  Inputs --> Forecast["24-hour project forecast"]
  Replay --> Forecast
  Forecast --> Windows["Score feasible hourly starts"]
  Constraints["Energy, power and deadline"] --> Windows
  Windows --> Decision["Recommended window and earliest baseline"]
  Forecast --> Analog["Retrieve similar training origins"]
```

In replay mode a requested historical origin goes directly to the archived feature row. The diagram's availability decision applies to live mode. Alternatives remain subject to the same energy and deadline constraints.
