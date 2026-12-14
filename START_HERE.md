# Start GridShift AI

New to the app and just want to run it and click around? Read [HOW_TO_USE.md](HOW_TO_USE.md) — a plain-English guide to the interface. Open [HANDOFF.md](HANDOFF.md) for the complete ZIP guide, latest verification, troubleshooting, and Phase 2 checklist. Open the extracted project folder in VS Code, then open a PowerShell terminal at that folder. The accepted release runs historical replay without the raw NESO CSV.

## 1. Run a verified scheduling example

Open [GridShift_Replay.html](GridShift_Replay.html) for the standalone replay. For the command-line example, install the Python 3.11 environment below first.

```powershell
.\.venv311\Scripts\python.exe -m scripts.schedule --energy 12 --power 4 --from-hour 0 --until-hour 24
```

The default replay starts at midnight UTC on 31 December 2025. The supplied release recommends **02:00–05:00 UTC**, with 1,584.81 g estimated, compared with 1,609.99 g for 00:00–03:00. Change energy, power, allowed hours or `--origin 2025-10-01T06:00:00Z` to run another decision. The CLI works with the network disconnected.

For the lightweight replay dashboard run `.\.venv311\Scripts\python.exe -m scripts.offline_demo`, then open http://127.0.0.1:8765. This separate local viewer uses the same accepted models. The serving environment must permit localhost connections.

## 2. Full FastAPI and Streamlit dashboard

The full application targets CPython 3.11. The later laptop run used Python 3.11.9, recorded a successful FastAPI schedule, and started Streamlit. Use a terminal with localhost access. First installation requires package-index access or compatible wheels. [HANDOFF.md](HANDOFF.md#check-the-folder-and-set-up-python) includes a fallback if the Windows Python launcher cannot find an installed interpreter.

```powershell
py -3.11 -m venv .venv311
.\.venv311\Scripts\python.exe -m pip install -r requirements.txt
.\.venv311\Scripts\python.exe -m pip check
.\.venv311\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window, from the same project folder:

```powershell
$env:GRIDSHIFT_API = 'http://127.0.0.1:8000'
.\.venv311\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats=false
```

1. Open the dashboard at [localhost:8501](http://127.0.0.1:8501) and Swagger at [localhost:8000/docs](http://127.0.0.1:8000/docs). The API's [readiness endpoint](http://127.0.0.1:8000/health) reports the loaded version.
2. Open **Energy scheduler**, keep historical replay selected, and submit **12 kWh**, **4 kW**, with the full **0–24 hour** window. The saved release should show **02:00–05:00 UTC** on 31 December 2025, **1,584.81 g** estimated, and **25.18 g lower** than the earliest feasible run.
3. Submit **3 kWh** at **2 kW** to see a 90-minute job with a fractional final hour. Restrict it to **0–1 hours** to see the infeasible-workload message while the form and chart remain visible.
4. Open **Grid overview**, **ML laboratory**, and **MLOps monitoring**. Select **Request live data** to attempt a fresh NESO history read. Look for the source, forecast origin, and age. The official provider forecast has a separate control and source label.

## 3. Run checks or train

```powershell
.\.venv311\Scripts\python.exe -m ruff check api dashboard flows scripts src tests
.\.venv311\Scripts\python.exe -m pytest -q
.\.venv311\Scripts\python.exe -m scripts.check
.\.venv311\Scripts\python.exe -m scripts.smoke_test
.\.venv311\Scripts\python.exe -m scripts.verify_prefect
```

The Prefect verification command uses the raw NESO CSV and copies the active release into an isolated registry. It runs a real-data promotion and a controlled retry and failure, then records the flow IDs under `data/cache/prefect-review-*/verification.json`. The [saved run](reports/local-prefect-verification.json) shows both cases. To train into the main registry, use `.\.venv311\Scripts\python.exe -m flows.training_flow`. Restart the API after promotion to load the new version. See [deployment.md](docs/deployment.md#prefect) for the recurring local schedule.

The installed numerical stack also runs `python -m scripts.train_all`, `python -m scripts.check`, and `python -m scripts.smoke_test`. These commands exercise the shared stages and inference core. They require NumPy and Matplotlib. This project's [standalone browser replay](GridShift_Replay.html) opens directly as an HTML file and uses the packaged historical forecast.

GitHub Actions and image publishing are done: CI passes on every push (including a container build and health check on a hosted runner), `cd.yml` published the image to GHCR, and `train.yml` retrains **daily** on the latest NESO data and commits the accepted model back, and `cd.yml` deploys and times the image on the hosted runner. A successful live-provider response and a browser walkthrough remain; the requirements matrix records what evidence is still needed. On Linux, replace `.\.venv311\Scripts\python.exe` above with your environment's `python` (for example `.venv-linux/bin/python`).

## What to open for the viva

1. [Project report](docs/GridShift_AI_Report.pdf) for the methods, results, engineering design and limitations.
2. [Coverage matrix](PROJECT_SPEC.md) for the connection between academic requirements, code and evidence.
3. [Experiments](reports/experiments/experiments.csv), [scheduler backtest](reports/experiments/backtest.csv) and [generated figures](reports/figures/).
4. [Viva guide](docs/viva_guide.md) and [implementation notes](docs/ml_explanations.md).
5. [Progress and environment verification](PROGRESS.md) for the exact local test status and remaining deployment checks.
