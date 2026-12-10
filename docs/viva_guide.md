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

**How do the quality gates work?** The winning validation score must meet the strongest declared baseline. Comparable same-snapshot runs also face a score-regression gate. Artifact hashes, probability sums, forecast shape and schedule regret are checked. A rejected version keeps the active pointer on the previous release.

**What happens when a provider fails?** The service checks freshness and feature completeness. It records the reason and uses a labeled historical replay. The independent provider forecast is requested separately. Inspect the outage test in `tests/test_service.py`.

**What engineering evidence is available?** Open the measured tests log, version manifest, report, YAML files and Compose validation record. The package-install/network and Docker-engine constraints prevented full integration and remote deployment verification on the original host. A workflow file alone does not establish an executed deployment.
