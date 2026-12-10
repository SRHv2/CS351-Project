"""Render the academic report from the active release, using only the local plotting stack."""

from pathlib import Path
import textwrap
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch, Rectangle, FancyArrowPatch
import numpy as np
from src.config import ROOT
from src.service import Service

NAVY, TEAL, MID, GREEN, PALE, GRAY = "#173446", "#087d7b", "#466674", "#327656", "#eef5f2", "#596c74"
WIDTH, HEIGHT = 8.27, 11.69


def report(target=None, preview=None):
    grid = Service()
    target = Path(target or ROOT / "docs/GridShift_AI_Report.pdf")
    exp = grid.metrics["experiments"]
    selected = grid.manifest["selected"]
    winners = {t: next(r for r in exp if r["task"] == t and r["algorithm"] == n) for t, n in selected.items()}
    audit = grid.audit
    schedule = grid.metrics["scheduling"]
    quality = grid.monitoring()["tests"]

    def text(f, x, y, s, size=10, color=NAVY, weight="normal", **kwargs):
        f.text(x, y, s, fontsize=size, color=color, weight=weight, va="top", family="DejaVu Sans", **kwargs)

    def para(f, y, s, width=93, size=10):
        text(f, 0.075, y, textwrap.fill(s, width=width), size, linespacing=1.45)

    def heading(f, y, s):
        text(f, 0.075, y, s, 15, TEAL, "bold")

    def line(f, y):
        f.add_artist(Rectangle((0.075, y), 0.85, 0.001, transform=f.transFigure, color="#c9d6d3", lw=0))

    def page(n, section, title, subtitle):
        f = plt.figure(figsize=(WIDTH, HEIGHT), facecolor="white")
        text(f, 0.075, 0.951, "GRIDSHIFT AI  /  CS351", 9, TEAL, "bold")
        text(f, 0.925, 0.951, section.upper(), 9, MID, "bold", ha="right")
        line(f, 0.925)
        text(f, 0.075, 0.894, title, 23, NAVY, "bold")
        para(f, 0.846, subtitle, width=99, size=10)
        line(f, 0.065)
        text(f, 0.075, 0.047, "GIKI  ·  Earth & Environmental Intelligence", 8, GRAY)
        text(f, 0.925, 0.047, f"{n:02d}  /  08", 8, GRAY, ha="right")
        return f

    def chart(f, name, rect):
        ax = f.add_axes(rect)
        ax.imshow(plt.imread(grid.folder / "figures" / (name + ".png")))
        ax.axis("off")

    def tbl(f, top, columns, rows, widths, height=0.032):
        xs = np.r_[0.075, 0.075 + np.cumsum(widths)[:-1]]
        for i, row in enumerate([columns, *rows]):
            y = top - i * height
            if i == 0 or i % 2 == 0:
                f.add_artist(
                    Rectangle(
                        (0.075, y - height + 0.005),
                        0.85,
                        height,
                        transform=f.transFigure,
                        facecolor=NAVY if i == 0 else PALE,
                        edgecolor="none",
                        zorder=0,
                    )
                )
            for x, val in zip(xs, row, strict=True):
                text(
                    f,
                    x + 0.009,
                    y - 0.003,
                    str(val),
                    8.6,
                    "white" if i == 0 else NAVY,
                    "bold" if i == 0 else "normal",
                )

    def diagram(f, box, nodes, edges):
        ax = f.add_axes(box)
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.axis("off")
        for a, b in edges:
            ax.add_patch(
                FancyArrowPatch(
                    nodes[a][:2],
                    nodes[b][:2],
                    arrowstyle="-|>",
                    mutation_scale=12,
                    shrinkA=28,
                    shrinkB=28,
                    color="#70918c",
                    linewidth=1.4,
                    zorder=1,
                )
            )
        for x, y, label in nodes.values():
            ax.add_patch(
                FancyBboxPatch(
                    (x - 0.105, y - 0.09),
                    0.21,
                    0.18,
                    boxstyle="round,pad=0.015,rounding_size=.025",
                    facecolor=PALE,
                    edgecolor="#83a49b",
                    lw=1.1,
                    zorder=2,
                )
            )
            ax.text(x, y, label, ha="center", va="center", fontsize=8, color=NAVY, weight="bold", zorder=3)

    def save(pdf, f, n):
        pdf.savefig(f)
        if preview:
            preview.mkdir(parents=True, exist_ok=True)
            f.savefig(preview / f"page-{n}.png", dpi=86)
        plt.close(f)

    with PdfPages(
        target,
        metadata={
            "Title": "GridShift AI | CS351 project report",
            "Subject": "Carbon-aware workload scheduling in Great Britain",
        },
    ) as pdf:
        f = page(
            1,
            "Semester project",
            "GridShift AI",
            "Carbon-aware electricity scheduling and renewable generation analytics for Great Britain.",
        )
        text(f, 0.075, 0.752, "When should a flexible workload run?", 18, TEAL, "bold")
        para(
            f,
            0.705,
            "The user supplies energy, power and a deadline. GridShift predicts 24 hourly carbon intensities from the latest completed grid observations, then evaluates every feasible hourly start for a continuous run. The output compares the recommended window with the earliest feasible start.",
        )
        tbl(
            f,
            0.555,
            ["Held-out decision", "Selected model", "Measured result"],
            [
                [
                    "Next-hour category",
                    selected["classification"],
                    f"{winners['classification']['test']['macro_f1']:.3f} macro F1",
                ],
                ["Next-hour intensity", selected["regression"], f"{winners['regression']['test']['mae']:.2f} MAE"],
                ["24-hour intensity", selected["forecast"], f"{winners['forecast']['test']['mae']:.2f} MAE"],
                [
                    "12 kWh workload",
                    "Forecast-ranked window",
                    f"{schedule['mean_savings_g']:.0f} g lower on average",
                ],
            ],
            [0.25, 0.33, 0.27],
            0.044,
        )
        heading(f, 0.295, "What was demonstrated")
        para(
            f,
            0.255,
            "The accepted model ran on the supplied NESO data. The forecast, historical analogues and scheduling decisions can be reproduced with the packaged model. The application also includes FastAPI, Streamlit, Prefect, container definitions and CI workflows. Page 7 records which integrations were executed.",
        )
        text(f, 0.075, 0.145, "Academic scope", 10, TEAL, "bold")
        para(
            f, 0.12, "CS351 Artificial Intelligence · Fifth-semester BS Computer Science · GIKI", width=110, size=9
        )
        save(pdf, f, 1)
        f = page(
            2,
            "Data and audit",
            "From half-hours to hourly labels",
            "An unmodified snapshot ties every result to an identifiable version of the NESO Historic GB Generation Mix.",
        )
        tbl(
            f,
            0.76,
            ["Audit item", "Measured value"],
            [
                ["Source dimensions", f"{audit['full_rows']:,} rows × {len(audit['columns'])} columns"],
                ["Full snapshot bounds", "1 Jan 2009 00:00 to 4 Dec 2026 13:00 UTC"],
                ["Experiment period", "1 Jan 2023 through 31 Dec 2025 UTC"],
                [
                    "Selected observations",
                    f"{audit['period_rows']:,} half-hours, {audit['usable_target_hours']:,} hourly labels",
                ],
                ["Missing / duplicate half-hours", f"{audit['missing_half_hours']} / {audit['duplicate_excess']}"],
                ["Out-of-order transitions", str(audit["out_of_order"]) + "; slots aligned by UTC timestamp"],
            ],
            [0.41, 0.44],
        )
        chart(f, "carbon_trend", [0.06, 0.297, 0.88, 0.235])
        heading(f, 0.275, "Aggregation and measurement")
        para(
            f,
            0.233,
            "Each complete pair receives equal time weight. Its mean MW describes hourly average power. Its mean gCO₂/kWh represents a workload drawing equal energy in each half-hour. Missing or ambiguous observations remain missing. Signed import and storage readings are valid under the source conventions.",
        )
        text(f, 0.075, 0.119, "Snapshot SHA-256", 8, TEAL, "bold")
        text(f, 0.075, 0.095, audit["sha256"], 8, MID)
        save(pdf, f, 2)
        f = page(
            3,
            "Supervised learning",
            "One-hour predictions",
            "Low, medium and high are project-defined categories. Training terciles give thresholds of 98.5 and 166.5 gCO₂/kWh.",
        )
        rows = []
        for r in exp:
            if r["task"] == "forecast":
                continue
            key = "macro_f1" if r["task"] == "classification" else "mae"
            rows.append(
                [
                    "Class · F1" if key == "macro_f1" else "Reg · MAE",
                    r["algorithm"],
                    f"{r['train'][key]:.3f}",
                    f"{r['validation'][key]:.3f}",
                    f"{r['test'][key]:.3f}",
                ]
            )
        tbl(
            f,
            0.76,
            ["Task / metric", "Candidate", "Train", "Validation", "Test"],
            rows,
            [0.17, 0.29, 0.11, 0.15, 0.13],
            0.03,
        )
        chart(f, "confusion_matrix", [0.06, 0.178, 0.43, 0.235])
        chart(f, "residuals", [0.51, 0.178, 0.43, 0.235])
        para(
            f,
            0.168,
            "Repeating the previous category sets a strong reference. The forest improved it modestly. Ridge reduced one-hour test MAE from 8.36 to 5.75 gCO₂/kWh. A more heavily regularized Ridge increased validation error. Residuals and per-class precision/recall are available in the experiment artifacts.",
            size=9,
            width=105,
        )
        save(pdf, f, 3)
        f = page(
            4,
            "Forecast and decision",
            "Forecast error and realized savings",
            "Each 24-hour estimate is issued using observations before its origin. The final test set contains 733 rolling origins at six-hour strides.",
        )
        rows = [
            [r["algorithm"], f"{r['test']['mae']:.2f}", f"{r['test']['rmse']:.2f}"]
            for r in exp
            if r["task"] == "forecast"
        ]
        tbl(f, 0.758, ["Forecast candidate", "Test MAE", "Test RMSE"], rows, [0.47, 0.19, 0.19])
        chart(f, "horizon_error", [0.06, 0.34, 0.88, 0.25])
        heading(f, 0.326, "Does the selected window beat starting immediately?")
        para(
            f,
            0.283,
            f"For 12 kWh at 4 kW, the model chooses a continuous three-hour run. Using observed intensity after the decision, {schedule['better']} choices were lower, {schedule['worse']} were higher and {schedule['tied']} tied. Mean difference was {schedule['mean_savings_g']:.1f} g lower and median difference was {schedule['median_savings_g']:.0f} g lower.",
        )
        para(
            f,
            0.165,
            f"Worst case: {abs(schedule['worst_savings_g']):.0f} g higher. Best case: {schedule['best_savings_g']:.0f} g lower. Mean gap from the hindsight oracle was {schedule['mean_oracle_regret_g']:.1f} g. Overlapping origins reduce the effective number of independent observations.",
            size=9,
            width=105,
        )
        save(pdf, f, 4)
        f = page(
            5,
            "Exploratory learning",
            "Generation profiles and associations",
            "Exploratory analyses describe observed grid hours. Carbon intensity is excluded from PCA and K-means inputs, then used to characterize the resulting profiles.",
        )
        chart(f, "clusters_pca", [0.067, 0.52, 0.52, 0.245])
        chart(f, "pca_variance", [0.59, 0.52, 0.35, 0.245])
        p = grid.analytics["pca"]
        c = grid.analytics["clusters"]
        heading(f, 0.51, "Six operating profiles")
        para(
            f,
            0.467,
            f"The first two components explain {p['cumulative'][1] * 100:.2f}% of training variance. Six clusters gave the highest validation silhouette among k = 2–6 ({max(r['silhouette'] for r in c['candidates']):.3f}). Overlap remains substantial. Cluster 4 averaged 76.7 gCO₂/kWh and has a training centroid with 39.9% wind and 14.7% gas.",
        )
        rule = grid.analytics["associations"]["rules"][0]
        heading(f, 0.318, "Apriori rule stability")
        para(
            f,
            0.275,
            "Low wind share together with high fossil share frequently coincided with the high carbon category. Both the share bins and the candidate rules were learned on training rows.",
        )
        tbl(
            f,
            0.203,
            ["Period", "Support", "Confidence", "Lift"],
            [
                [s, f"{r['support']:.3f}", f"{r['confidence']:.3f}", f"{r['lift']:.2f}"]
                for s, r in [("Training", rule), ("Held-out test", rule["holdout"])]
            ],
            [0.28, 0.19, 0.20, 0.18],
        )
        save(pdf, f, 5)
        f = page(
            6,
            "Architecture and method",
            "How a release becomes a decision",
            "The training pipeline and the inference process share explicit feature definitions. The running API reads the accepted bundle once.",
        )
        diagram(
            f,
            [0.075, 0.53, 0.85, 0.235],
            {
                "data": (0.13, 0.78, "Source CSV"),
                "audit": (0.49, 0.78, "Audit and\nhourly grid"),
                "train": (0.83, 0.78, "Fit and\nevaluate"),
                "live": (0.13, 0.2, "Fresh NESO\nhistory"),
                "api": (0.49, 0.2, "FastAPI and\nscheduler"),
                "model": (0.83, 0.2, "Accepted\nmodel"),
            },
            [("data", "audit"), ("audit", "train"), ("train", "model"), ("model", "api"), ("live", "api")],
        )
        heading(f, 0.503, "Chronological methodology")
        tbl(
            f,
            0.455,
            ["Partition", "Target period", "One-hour rows", "24-hour origins"],
            [
                [
                    label,
                    dates,
                    grid.metrics["origin_counts"]["one_hour"][key],
                    grid.metrics["origin_counts"]["forecast"][key],
                ]
                for key, label, dates in [
                    ("train", "Training", "Jan 2023–Dec 2024"),
                    ("validation", "Validation", "Jan–Jun 2025"),
                    ("test", "Final test", "Jul–Dec 2025"),
                ]
            ],
            [0.17, 0.28, 0.19, 0.21],
            0.035,
        )
        para(
            f,
            0.281,
            "Power, shares and intensity are aligned to UTC. Features use lagged carbon, rolling statistics, the last completed generation mix and known calendar terms. An origin is dropped if any target crosses a partition boundary. Scalers, fuel bins and category thresholds are fitted only on training data.",
        )
        para(
            f,
            0.153,
            "The dashboard requests a forecast from the API and submits the user’s constraints. The service ranks hour-aligned starts, prorates the last hour if necessary, and returns a baseline and alternatives. Previous-day and persistence forecasts use the same held-out origins.",
            size=9,
            width=102,
        )
        save(pdf, f, 6)
        f = page(
            7,
            "Engineering and tests",
            "Orchestration and deployment",
            "The local numerical runner executed the training stages. Prefect wraps the same functions as named tasks with acquisition retries and workflow notifications.",
        )
        diagram(
            f,
            [0.075, 0.576, 0.85, 0.20],
            {
                "a": (0.13, 0.78, "Ingest and\nvalidate"),
                "b": (0.49, 0.78, "Fit and\nbacktest"),
                "c": (0.83, 0.78, "Gate and\nversion"),
                "d": (0.13, 0.18, "CI tests and\nimage build"),
                "e": (0.49, 0.18, "Protected\nGHCR release"),
                "f": (0.83, 0.18, "Compose\nhealth checks"),
            },
            [("a", "b"), ("b", "c"), ("d", "e"), ("e", "f")],
        )
        heading(f, 0.554, "Container workflow")
        para(
            f,
            0.511,
            "The Phase 2 Compose plan mounts data and artifacts for training. The API uses read-only model files and Streamlit contacts it over the internal network. The release workflow specifies an approved image digest. Container runtime evidence remains pending.",
        )
        heading(f, 0.378, "Execution evidence")
        rows = [
            ["Real-data pipeline and release", "Executed, artifact checks passed"],
            [
                "Portable tests",
                f"{quality.get('passed', '?')} passed, {quality.get('errors', '?')} errors, {quality.get('skipped', '?')} skipped",
            ],
            ["Isolated release protection", "Real-data promotion and invalid-data failure verified"],
            ["FastAPI / Streamlit / Prefect", "Runtime blocked by missing dependencies"],
            ["Containers and GitHub Actions", "Runtime and deployment checks deferred to Phase 2"],
        ]
        tbl(f, 0.334, ["Check", "Status on the original host"], rows, [0.36, 0.49], 0.032)
        para(
            f,
            0.115,
            "Windows rejected the loopback client with error 10013. In-memory HTTP request handling passed. See PROGRESS.md for the local environment checks and next commands.",
            width=108,
            size=8.5,
        )
        save(pdf, f, 7)
        f = page(
            8,
            "Interpretation and handoff",
            "Limits and reproducibility",
            "The captured release, reference data and experiment logs make the historical demonstration reproducible.",
        )
        heading(f, 0.758, "What the errors tell us")
        para(
            f,
            0.716,
            "The classifier’s train and validation macro F1 were 0.916 and 0.915. Its held-out score was 0.901. Ridge validation MAE fell from 5.91 to 5.46 as training history increased fourfold. Seasonal variation complicates interpreting a train–validation gap as model variance alone.",
        )
        heading(f, 0.583, "What remains to verify")
        para(
            f,
            0.541,
            "The local review needs Python 3.11, the pinned dependencies and working localhost. Those enable API, Streamlit and Prefect integration checks. Phase 2 covers containers, CI, publishing, deployment and its speed benchmark.",
        )
        heading(f, 0.408, "Future experiments")
        para(
            f,
            0.366,
            "Evaluate additional calendar blocks, independent forecast origins and workload sizes. Use as-issued weather and generation forecasts to study long horizons. Validate the difference between average-intensity scheduling estimates and marginal grid response before estimating actual avoided emissions.",
        )
        heading(f, 0.235, "Sources and evidence")
        text(
            f,
            0.075,
            0.194,
            "NESO · Historic GB Generation Mix · neso.energy/data-portal/historic-generation-mix\nNational Carbon Intensity API · carbon-intensity.github.io/api-definitions/\nGIKI · CS351 semester project statement and GridShift proposal, supplied PDFs\nExperiment evidence · reports/metrics/metrics.json and reports/experiments/backtest.csv",
            9,
            MID,
            linespacing=1.6,
        )
        save(pdf, f, 8)
    return target


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    print(report(preview=args.preview))
