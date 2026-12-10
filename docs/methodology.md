# Methodology and interpretation

## Observational unit and data quality

Each NESO timestamp is treated as the start of a 30-minute interval in UTC. In `src/data.py`, noon and 12:30 belong to the noon hour. With equal interval lengths, their arithmetic mean estimates average hourly MW, percent share or carbon intensity. A generation-weighted intensity would answer a different aggregate question. Averaging the two published intensities matches a constant-power load drawing the same amount of electricity in each half-hour. An hour missing either reading keeps a missing field. Duplicate timestamps or off-grid records quarantine the affected measurements. Exports/imports and storage can be signed. IQR flags describe distributions and extreme grid regimes are retained. Source revisions and publication times are a limit of historical replay.

## What the forecast can see

Origin 08:00 predicts 08:00–09:00 at H+1 and 07:00–08:00 the following day at H+24. Last-observed carbon and mix come from the 07:00–08:00 interval. Lag 24 refers to the start of the interval 24 hours before origin. Features include 1, 2, 3, 6, 12, 24, 25, 48 and 168-hour lags, 3/24-hour averages, 24-hour population standard deviation, last-completed mix and deterministic calendar terms. A regular UTC grid makes row shifts equivalent to elapsed hours. Every origin requires all related features and observed targets to be complete. No future generation, centered windows or two-sided interpolation enter training or prediction.

The cutoffs are calendar-based. Training covers 2023–2024, validation January–June 2025, and testing July–December 2025. For a horizon of H, the start of the first target and end of the last target must both fit a single partition. History from the preceding partition is legitimate at a later origin. Single-step train/validation/test counts are 17,376 / 4,344 / 4,416. Direct 24-hour counts are 2,893 / 721 / 733 at six-hour strides. Each of 24 columns in the Ridge weight matrix has its own coefficients. The fitted multi-output forecast never needs tomorrow’s measurements.

## Selection and interpretation

Candidate selection maximizes validation macro F1 for classification and minimizes validation MAE for regression and forecasting. Ties use candidate order, with simple baselines registered first. The final test set is only scored after this choice. Thresholds of 98.5 and 166.5 gCO₂/kWh are training terciles. Values equal to a threshold enter the higher class. The majority rule is weak, while repeating the previous class yields F1 0.893. The forest improves that to 0.901. Its train/validation F1 values are 0.916/0.915. Test F1 is lower. The small gap offers limited evidence of severe overfitting. Weather and season effects can also change generalization.

For one-hour Ridge, validation MAE declined from 5.91 to 5.46 as the expanding training history grew from 4,344 to 17,376 hours. Alpha 100 raised validation MAE to 6.23, consistent with excessive shrinkage for this feature set. The nonlinear forest's larger test MAE of 7.68 illustrates why additional complexity needs validation. Permuting the most recent carbon lag raised test MAE substantially. Permutation disrupts correlated features, so the change is an importance diagnostic rather than a causal effect. Outputs are clipped at zero with raw error and clipping counts retained.

## Exploratory modules and recommendations

PCA uses train-only standardized individual fuel shares including the separate source columns WIND and WIND_EMB. Aggregate RENEWABLE and FOSSIL shares and carbon labels are excluded from PCA and K-means. The first two components explain 45.95% of train variance. K-means compares 2–6 centers using three seeded k-means++ starts per k, training inertia and silhouette on a fixed validation sample. Six was best among the tested values (0.206), so separation is modest. In cluster 4 the training centroid has 39.9% wind and 14.7% gas, and the full archive members average 76.7 gCO₂/kWh. Cluster IDs are arbitrary between fits.

Apriori prunes infrequent singleton and two-item antecedents. A rule has at most two source/calendar items and one carbon-category consequent. Train-only terciles define high and low shares. Minimum joint support is 0.10, confidence 0.60, and lift exceeds one. Held-out metrics reuse frozen thresholds and rule definitions. The leading rule combines low wind and high fossil share. Test confidence was 0.963 and test support 0.137. These are same-hour descriptions. Related generation variables and correlated adjacent hours limit causal and statistical interpretation.

The scheduler enumerates every hour-aligned feasible start. For a 2.5-hour task at 4 kW it weights three successive intensities by 4, 4 and 2 kWh. It ranks costs in grams, uses earliest start to break ties, and reports a percentage only when baseline emissions exceed zero. Historical analogues use standardized Euclidean distance over archived training examples whose full subsequent windows precede the query. These provide context independently of the optimizing rule.

The workload backtest freezes 12 kWh at 4 kW. At each held-out origin the selected window uses predicted values only. Realized cost then uses observed intensities. The oracle takes the best feasible actual window and provides an evaluation upper bound. The worst realized difference was −950 g, the best +1,966 g and the mean regret relative to the oracle was 149.24 g. Overlapping origins preclude treating all 733 outcomes as independent trials.

## Monitoring

PSI uses train deciles and a half-count smoothing correction in each bin. A PSI of at least 0.25 flags a feature for investigation. Seasonal drift is expected when a single December week is compared with two full years. Unavailable live data produces an explicitly dated replay comparison. Labels and paired forecast errors are necessary to diagnose performance degradation. The release gate compares against validation baselines and, for the same dataset hash, the accepted model's validation scores. A drop exceeding 0.02 macro F1 or a rise exceeding 5% MAE blocks promotion.
