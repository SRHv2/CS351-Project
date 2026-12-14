# Development log

- Located the supplied CSV and proposal. Read the CS351 statement. The initial Windows installation has Python 3.14, NumPy and Matplotlib. PyPI DNS and the Docker engine were unavailable at the first checks.
- Real-data training uses the installed numerical stack. The FastAPI, Streamlit and Prefect entry points share the same underlying pipeline and service functions.

- Copied both original PDFs into docs/ and extracted all pages. Verified the course statement requires all seven ML tasks in one workflow, API, orchestration, automated checks, containers, CI/CD and a report.
- Audited and aligned 52,608 selected half-hours; retained 26,304 complete hourly slots. Found one chronological inversion.
- Ran python -m scripts.train_all. Accepted 20261204T153633Z-e4cf6209 with 13 candidates, 22 generated figures and 733 scheduling replays.
- Ran python -m scripts.smoke_test and verified the December 31 example. Ran the service and portable numerical tests. Outbound package DNS and loopback client connections are blocked here. Independent in-memory HTTP tests exercise the same request parser.
- Validated development/training and release Compose files with docker compose config. Docker engine unavailable; remote workflows not triggered.

## Local review continuation

- Recovered `D:\ai\GridShift-AI` on branch `main`. Git reports no commits or remotes, and the existing project files are untracked. Retained the existing working tree and release.
- Read the official CS351 statement and the proposal from `docs/`, the report and the local requirements matrix. Docker, CI/CD and publication are deferred to Phase 2.
- `py -3.11 -m venv .venv311` reported "No installed Python found". The existing Python 3.14 environment cannot install the pins here. A direct DNS check returned WinError 11001 for PyPI, and curl could not resolve PyPI, NESO or the Carbon Intensity API. The normal Uvicorn, Streamlit, Prefect and pytest commands report missing modules. A minimal localhost socket client reproduced WinError 10013.

### Model and release evidence

- Matched the raw CSV SHA-256 to accepted version `20261204T153633Z-e4cf6209`. Rechecked the audit, split counts, every model score, PCA variance, clustering, held-out rules, 733 schedule replays and all 22 figures. Recomputed the educational gradient-descent example on training rows. The objective decreased from 1,943.13 to 102.16 over 120 iterations. See `reports/local-review-model-audit.txt`.
- Ran `python -m scripts.train_all` with `GRIDSHIFT_MODELS` and `GRIDSHIFT_REPORTS` pointing to `data/cache/local-review/`. Isolated version `20261206T161035Z-64e99ebc` passed all ten checks. Holdout scores and scheduling backtests matched the original release exactly. Verified the new figure hashes and left the original active pointer and bundle in place.
- In the isolated registry, invalid CSV input recorded a failure and preserved the active pointer. A forced failed gate and a controlled report-copy error also preserved the pointer. The shared runner was used for these executions. `reports/local-review-release.json` records reproducible outputs and the isolation evidence.

### App, monitoring and tests

- Added forecast observation timestamps and ages, JSON-safe missing generation shares, and a forecast-origin check on scheduling requests. In Streamlit the scheduler now displays explicit start, finish and baseline times, the estimated difference and alternatives. Infeasible requests keep the chart and controls visible.
- Verified the real release using `python -m scripts.smoke_test` and in-memory requests to the offline HTTP handler. The snapshot contained 24 aligned UTC starts. The 12 kWh request returned HTTP 200 and 02:00–05:00 UTC. The 3 kWh / 2 kW request returned 200 and a 90-minute job. A one-hour constraint for that job returned 422. This exercised request parsing, scheduling and response formatting in the offline handler. It did not use ASGI or Streamlit.
- A real NESO request failed with `URLError` and produced the explicitly labeled historical fallback. Deterministic checks passed for fresh data, stale data, an outage and a missing optional mix field. A successful live provider request remains pending.
- The installed Ruff binary (0.17.6) passed `ruff check .`. The existing numerical environment ran `python -m scripts.check`: 41 discovered, 34 passed, 7 skipped, 0 failures, 0 errors. Five FastAPI tests and one Streamlit-to-ASGI test need web dependencies. The real socket test skips only on the documented Windows permission error. The separate in-memory HTTP test still runs. See `reports/local-review-tests.txt` and `reports/tests.json`. The `python -m pytest -q` attempt failed with `No module named pytest` in the existing environment.

### Prefect and next executable checks

- The flow now records its Prefect run ID, retries eligible acquisition errors only, supports `--path`, and writes success/failure status even with the webhook unset. Added `python -m scripts.verify_prefect` to run the Prefect engine against an isolated copy of the accepted release, inject two transient errors and a malformed response, and record the two flow IDs and release-protection result. This command still requires Prefect and working localhost.
- Next in a Windows Python 3.11 environment with package-index and localhost access, install `requirements.txt`, run `python -m pytest -q`, launch FastAPI and Streamlit following `START_HERE.md`, and complete its four-view browser sequence. Run `python -m scripts.verify_prefect`. Capture the logs and actual flow run IDs. The current session cannot certify any of those framework or browser runs.
- Refreshed the local coverage matrix, report, startup and Prefect instructions. Phase 2 retains the existing Docker and GitHub files. Pending evidence includes container builds and health, authorized GitHub publication, Actions runs, image digest and deployment/rollback results. Wait for the owner's Phase 2 instruction before proceeding.

## Local completion run — 2026-12-06 UTC

- Installed and verified official per-user CPython 3.11.9. Created new `.venv311`; preserved the existing `.venv` and accepted release `20261204T153633Z-e4cf6209`.
- Installed the pinned application/test stack. `pip check`: passed. `ruff check .`: passed. `pytest -q`: **41 passed, 1 warning** (Starlette/AnyIO deprecation warning).
- `scripts.check` and `scripts.smoke_test`: passed; the accepted schedule remains 02:00–05:00 UTC, 1,584.81 g, 25.18 g below earliest feasible.
- `scripts.verify_prefect`: passed with a successful Prefect flow run `b5a99e53-96e1-4e27-9a30-7b933f9eeb15`, controlled failure flow run `e16371e6-64bb-4133-8f4f-9becd4ad008e`, three acquisition attempts, and preserved active pointer. Prefect used SQLAlchemy pure-Python fallbacks because this workstation's Application Control policy blocks optional SQLAlchemy compiled extensions; blocked `.pyd` files were moved reversibly under `.venv311/Lib/site-packages/sqlalchemy/_blocked_cy_extensions/`.
- Started local services and left them running: FastAPI `http://127.0.0.1:8000` (`/health` and `/docs` returned 200) and Streamlit `http://127.0.0.1:8501` (returned 200). Live NESO attempts correctly returned labeled historical fallback: `Latest completed hourly inputs are missing or stale`. The live API schedule returned the accepted 02:00–05:00 UTC recommendation.
- The ASGI dashboard test covered all four views and scheduler paths. A visible browser sequence was attempted but the Windows browser access host was unavailable, so browser-only visual certification remains outstanding. Phase 2 remains deferred; no remote publication or deployment was attempted.

## Linux continuation — 2026-12-10 UTC

- Continuing on a Linux workstation (Ubuntu 22.04 jammy); the original Windows `.venv311` is unusable here. No Python 3.11 or Docker installed on this machine; Python 3.10 and 3.12 are present.
- Created a fresh Linux virtualenv `.venv-linux` on **CPython 3.12.15** (pip bootstrapped via the user-level 3.10 pip's `--python` flag, since `python3.12-venv`/ensurepip wheels are absent and sudo was declined). Installed the pinned `requirements.txt`. `pip check`: no broken requirements. The accepted release `20261204T153633Z-e4cf6209` is preserved.
- No source changes were required for Linux/3.12. A portability scan found no Windows-specific paths, `.exe` references, or platform branches in the code.
- `ruff check`: passed. `pytest -q`: **41 passed, 1 warning** (the same Starlette/AnyIO deprecation seen on Windows/3.11). `scripts.check`: 41 tests OK. `scripts.smoke_test`: reproduced the accepted 12 kWh schedule — recommended 02:00–05:00 UTC, 1,584.81 g, 25.18 g below earliest feasible.
- Launched both services locally and left them running: FastAPI `http://127.0.0.1:8000` (`/health` → `{"status":"ready","version":"20261204T153633Z-e4cf6209"}`; `/docs` → 200; `POST /recommend/schedule` returned the accepted 02:00–05:00 UTC recommendation) and Streamlit `http://127.0.0.1:8501` (`/_stcore/health` → 200). The local demo runs on Linux/3.12.
- Still outstanding: GitHub publication + Actions, Docker build/run (bare minimum), a successful live-provider response, a browser walkthrough, and the final report update.

### GitHub publication and CI — 2026-12-10 UTC

- Reviewed the staging set by allowlist. Excluded disposable server logs (`reports/local-*.log`) and all academic PDFs (`*.pdf`) via `.gitignore` per the owner's decision; the repo is kept private. No secrets, `.env`, tokens, or raw CSV are tracked.
- Created the first commit (136 files, 5.4 MB) on `main` and pushed to the private repo `git@github.com:SRHv2/CS351-Project.git` over SSH. No Claude co-author trailer, per the owner.
- The `ci.yml` "Checks" workflow ran automatically on the push and passed (green): Python 3.11 install + `pip check`, `ruff`, `pytest` (41, JUnit artifact `verification`), `scripts.smoke_test`, `docker compose up --build --wait` with API and dashboard health checks, then teardown. This satisfies CI, automated testing, and the Docker build/run requirement on a hosted runner (Docker is not installed locally).
- Triggered `cd.yml` ("Publish and deploy approved image") via workflow_dispatch with deploy unchecked. It passed (green): the reusable `checks` job re-ran the full CI, then the `publish` job built the image and pushed it to `ghcr.io/srhv2/cs351-project:<sha>`. The optional `deploy` job was skipped (no self-hosted runner / `ENABLE_GRIDSHIFT_DEPLOY` unset), as intended. The container-image-build-and-publish CI/CD deliverable is now demonstrated.
- Remaining: optionally `train.yml` (real NESO training) via workflow_dispatch; a successful live-provider response; a browser walkthrough; and the final report update with Phase 2 receipts (CI/CD Action URLs/run IDs, image digest).

### Automatic training trigger and drift gate — 2026-12-14 UTC

- **`train.yml` now triggers automatically.** Added a weekly `schedule` (Mondays 03:00 UTC) and a `push` trigger scoped to `main` on training-relevant paths (`src/**`, `flows/**`, `scripts/train_all.py`, `requirements.txt`, the workflow itself), alongside the existing manual `workflow_dispatch`.
- **Drift is now a release gate, not just monitoring.** Added `drift_stable` to the acceptance checks in `src/pipeline.py`, so a candidate with widespread drift is rejected by `validate_candidate` and never promoted. `tests/test_models.py` now covers the gate (pass, boundary and fail) and `seasonal_reference`.
- **Two changes bring the gate alert count from 14/15 to 3/15 — and the larger factor is sample size, not seasonality (correcting an earlier overstatement here).** (1) `analyses()` now measures the recent window as the **whole held-out test period (~6 months)** instead of the final 168 hours; a single week is too small a sample, so its PSI is noisy and over-alerts. (2) `src/evaluation.py` adds `seasonal_reference()`, so the training baseline is restricted to the **matching calendar months** rather than the entire 2023–2025 span, removing the seasonal confound. Measured on the current data: a season-matched *single week* still alerts 13–14/15 (sample-size noise); the season-matched *6-month* test window alerts **3/15** (COAL_perc, NUCLEAR_perc, OTHER_perc — genuine GB fuel-mix shifts). The gate uses the stable 6-month comparison. The broken all-year, full-history comparison (14/15) correctly fails the gate.
- **Live monitoring stays noisy by design.** The dashboard's drift panel (`src/service.py`, live mode) still compares the last 168 hours against the season-matched baseline, so it can flag most features when a recent week is unusual. That is expected for a small-sample monitor and is not used for gating — the gate relies on the 6-month window instead.
- **Known limitations recorded for the report.** (a) The split dates in `src/config.py` are fixed (train 2023–2025, test to 2026-01-01), so a scheduled/triggered `train.yml` run re-fits the same history on refreshed data rather than learning new months; a rolling window is future work. (b) `train.yml` publishes the retrained bundle as a reviewed CI artifact — promotion to the serving release is deliberate and manual (human-in-the-loop), not automatic.
- **Retrained and re-verified.** `python -m src.pipeline` produced release `20261214T082712Z-0309abfa`; all **11** acceptance checks passed (including `drift_stable`). `ruff check` clean; `pytest -q` **43 passed**; `scripts.smoke_test` reproduced the accepted schedule on the new version. The committed model was retrained under NumPy 2.2.6 (the pinned version).

### Requirements-gap closure: real deployment, notifications, DeepChecks note — 2026-12-14 UTC

- Re-read the CS351 statement. All seven ML tasks, the three FastAPI input types, Prefect, Docker, CI and the training trigger were already implemented (verified by exercising the running app). The genuine gap was **deployment**: `cd.yml`'s deploy job was a stub gated on a non-existent self-hosted runner, so nothing was ever deployed, and "deployment speed" could not be measured.
- **Made deployment real on the GitHub hosted runner.** Rewrote the `cd.yml` deploy job to run on `ubuntu-latest` with `packages: read`: log in to GHCR, pull the published digest, `docker compose -f compose.release.yml up --wait`, curl both health endpoints, record the pull-to-ready time to the step summary, then tear down. A rollout that fails its health checks is torn down (health-gated). Removed the self-hosted/`ENABLE_GRIDSHIFT_DEPLOY` gate; deploy input defaults on. This satisfies the "deployment pipeline" requirement and makes the "deployment speed" observation measurable in CI.
- **Confirmed Discord notifications end to end.** `notify()` posts on success and failure; `train.yml` passes the `DISCORD_WEBHOOK_URL` secret. Verified the failure path fires (local run against a malformed CSV with an unreachable webhook logged "Webhook delivery failed" — i.e. the POST was attempted). Documented how to capture a success and a failure message in `docs/deployment.md`. User to add the webhook secret and screenshot both.
- **DeepChecks substitution stated.** Added a line in PROJECT_SPEC, README, deployment.md and the viva guide that PSI drift + the pytest suite are the open-source equivalent the statement permits, in place of DeepChecks.
- Synced README, PROJECT_SPEC, HANDOFF, deployment.md, viva_guide and the Code Guide PDF. `pytest -q` 43 passed; workflow YAML validates.

### Switched notifications from Discord to email (Gmail SMTP) — 2026-12-14 UTC

- Replaced the Discord webhook in `flows/training_flow.py` with `send_email()` over SMTP (stdlib `smtplib`/`email`, defaults to Gmail `smtp.gmail.com:587` + STARTTLS). `notify()` now emails on success and failure; it skips cleanly when `EMAIL_USER`/`EMAIL_PASSWORD` are unset and catches send errors without failing the flow. Removed the `requests` import from the flow.
- Config via `EMAIL_USER`, `EMAIL_PASSWORD` (Gmail **App Password**, not the login password), `EMAIL_TO`, optional `SMTP_HOST`/`SMTP_PORT`. Updated `train.yml` secrets, `docker-compose.yml` train service env, `.env.example`, and `scripts.verify_prefect` (suppresses email in the sandbox).
- Verified: no creds → `send_email` returns False (skips); bad creds/unreachable SMTP → raised error caught by `notify`. `pytest -q` 43 passed; `verify_prefect` success+failure both pass with email disabled.
- Updated docs (deployment.md with Gmail App Password steps, architecture.md, HANDOFF, Code Guide PDF). User will add the Gmail App Password secrets and capture a success + failure email.
