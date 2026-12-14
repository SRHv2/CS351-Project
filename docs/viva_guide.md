# Viva guide

**What question does GridShift answer?** Given a required energy, power and deadline, which continuous operating window has the lowest predicted carbon cost? Demonstrate `python -m scripts.schedule --energy 12 --power 4` and identify the modeled and baseline windows.

**Where do observations end and predictions begin?** At origin 08:00 UTC, the last complete input is the 07:00–08:00 hour. The first target begins at 08:00. All 24 targets share the same information available at origin. Show `features` and `samples`.

**How was the dataset verified?** The source has 314,235 rows. Exactly 52,608 fall in 2023–2025. A timestamp inversion was corrected by placing readings on their real UTC slots. Both half-hours were present for all 26,304 hourly labels. Show `reports/metrics/audit.json`.

**Why average the MW values?** Two half-hour readings at 10 and 20 MW imply average power of 15 MW and total energy of 15 MWh over one hour. Adding the readings would misleadingly report 30 MW. The same equal-time average is appropriate for intensity when a workload holds power constant.

**What do low and high mean?** The cutoffs are 98.5 and 166.5 gCO₂/kWh, derived from training. At 166.5 the project predicts the high category. The official provider index has its own definitions.

**Did the complex model win?** The forest won classification with test macro F1 0.9015, only modestly above repeating the previous class at 0.8927. For one-hour numerical prediction Ridge beat the forest, with MAE 5.75 against 7.68. Validation selected each winner before the test scores were computed.

**Can the model see tomorrow’s wind?** It uses the last completed published mix and past carbon lags, with seasonal calendar terms. At 24 hours direct Ridge had MAE 34.60. Forecasts of renewable output or weather available at the original issue time could help.

**Why is scheduling a recommendation system?** It ranks candidate windows according to a workload's constraints and forecast content. A second component retrieves similar prior grid profiles and their observed trajectories. Instructor confirmation of the scheduling interpretation remains advisable before final submission.

**How can a recommended schedule do worse?** It minimizes predicted cost. On 107 of 733 held-out origins it had higher realized emissions than an immediate start. The worst difference was 950 g higher. The oracle uses later actual values and is reserved for evaluation.

**How are half-hours of appliance use handled?** At 2 kW a 3 kWh task needs 1.5 hours. It consumes 2 kWh in the first slot and 1 in the next. Starts are hourly UTC, completion may be fractional. A zero-power or infeasible request returns a validation error.

**What did the exploratory models find?** Two PCs explained 45.95% of variance. Six clusters had the best tested silhouette, about 0.206. The wind-heavy cluster 4 averaged 76.7 gCO₂/kWh across its members. The strongest mined rule combined low wind and high fossil share with high carbon. Test confidence was 96.3%; related quantities and temporal autocorrelation matter.

**How do the quality gates work?** The winning validation score must meet the strongest declared baseline. Comparable same-snapshot runs also face a score-regression gate. Artifact hashes, probability sums, forecast shape, schedule regret and a drift gate are checked — eleven checks in all. A rejected version keeps the active pointer on the previous release.

**What is the drift gate, and why doesn't it block every release?** `drift_stable` (in `src/pipeline.py`) refuses promotion when more than a third of features drift. Two things keep it from firing on normal runs. First, the baseline is restricted to the training rows in the same calendar months as the recent window, so the seasonal cycle is not counted as drift. Second — the larger factor — the gate compares the whole six-month test period, not a single week; a one-week sample is too small and its PSI is noisy. Together these take the alert count from 14 of 15 (old full-history, single-week comparison) to 3 of 15, which are genuine GB fuel-mix shifts (coal, nuclear, other). Be honest that the seasonal match alone does not fix it: a season-matched single week still alerts 13–14 of 15, which is why the dashboard's weekly drift panel stays noisy and is used for inspection, not gating.

**Does weekly retraining learn anything new?** Not in this submission, and we say so. The split dates in `src/config.py` are fixed (train 2023–2025, test to 2026-01-01), so a scheduled run re-fits the same history on refreshed data. The trigger and pipeline are wired correctly; moving the windows to roll forward with new data is listed as future work. We froze the window so every graded number is reproducible.

**Does a retrained model go live automatically?** No, by design. `train.yml` publishes the retrained bundle as a reviewed CI artifact. Promotion to the serving release is a deliberate, human-in-the-loop step through `cd.yml`, so an automated retrain can never silently replace the accepted model.

**What happens when a provider fails?** The service checks freshness and feature completeness. It records the reason and uses a labeled historical replay. The independent provider forecast is requested separately. Inspect the outage test in `tests/test_service.py`.

**What engineering evidence is available?** The project is published on GitHub. `ci.yml` passes automatically on every push — lint, 43 tests, smoke test, and a `docker compose up --build --wait` with API and dashboard health checks on a hosted runner (Docker is not installed on the local machine) — and `cd.yml` built and published the container image to GHCR. `train.yml` retrains on a weekly schedule and on training-code changes. `cd.yml` then deploys the published image on the hosted runner — pull, compose up, health-check both services, record the pull-to-ready time — so deployment and its speed are verified in CI. Open the measured tests log, version manifest, report and the green Actions runs. Still outstanding: an optional persistent public host, a successful live-provider response, and a browser walkthrough.

**Where is DeepChecks?** The statement allows an equivalent framework and open-source tools. We use PSI drift plus the pytest suite — data-integrity, leakage, performance-gate and the `drift_stable` gate checks — which cover the same ground (integrity, drift, performance) and run in CI before any release.

**Is the system actually deployed, or just built?** `cd.yml` publishes the image to GHCR and then deploys it on the GitHub hosted runner: it pulls the digest, brings up `compose.release.yml`, waits for both health checks, and records the pull-to-ready time to the run summary; a rollout that fails its health checks is torn down instead of left serving. That is a real automated deployment-and-verify stage. It is ephemeral (no persistent public URL) — a free-tier host would add that and is listed as future work.
