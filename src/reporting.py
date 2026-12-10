import csv
from datetime import datetime, timezone
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .config import FIELDS, iso

TEAL, BLUE, GREEN = "#087e82", "#244a69", "#6d963e"


def table(path, records):
    if records:
        with path.open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)


def charts(folder, hours, data, audit, logs, detail, exploration, chosen):
    folder.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.prop_cycle": plt.cycler(color=[TEAL, BLUE, GREEN, "#bc6543"]),
        }
    )

    def axes(title, xlabel="", ylabel=""):
        fig, ax = plt.subplots(figsize=(8, 4.3))
        ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
        return fig, ax

    def save(fig, name):
        fig.tight_layout()
        fig.savefig(folder / (name + ".png"), dpi=125)
        plt.close(fig)

    carbon = data[:, 0]
    fig, ax = axes("Distribution of hourly grid carbon intensity", "gCO₂/kWh", "Hours")
    ax.hist(carbon[np.isfinite(carbon)], bins=45)
    save(fig, "carbon_distribution")
    dates = np.array([datetime.fromtimestamp(int(t), timezone.utc) for t in hours])
    day = len(hours) // 24
    for name, s, title, unit in [
        ("carbon_trend", 0, "Daily mean carbon intensity", "gCO₂/kWh"),
        ("renewables", FIELDS.index("RENEWABLE_perc"), "Daily mean renewable share", "% of generation"),
    ]:
        fig, ax = axes(title, "UTC date", unit)
        ax.plot(dates[::24][:day], np.nanmean(data[: day * 24, s].reshape(day, 24), axis=1), linewidth=0.8)
        save(fig, name)
    for name, group, label in [
        ("hour", hours // 3600 % 24, "UTC hour"),
        ("weekday", (hours // 86400 + 3) % 7, "Weekday (0 = Monday)"),
        ("month", np.array([d.month for d in dates]), "Month"),
    ]:
        fig, ax = axes("Mean carbon intensity by " + name, label, "gCO₂/kWh")
        keys = np.unique(group)
        ax.bar(keys, [np.nanmean(carbon[group == k]) for k in keys])
        save(fig, name + "_pattern")
    fig, ax = axes("Pearson correlations of selected hourly features")
    ix = [0, 1, 2, 3, 4, 6, 7, 13]
    clean = data[np.isfinite(data).all(1)][:, ix]
    m = ax.imshow(np.corrcoef(clean.T), vmin=-1, vmax=1, cmap="BrBG")
    ax.set_xticks(range(len(ix)), [FIELDS[i] for i in ix], rotation=30, ha="right", fontsize=7)
    ax.set_yticks(range(len(ix)), [FIELDS[i] for i in ix], fontsize=7)
    fig.colorbar(m, ax=ax)
    save(fig, "correlation")
    fig, ax = axes("Missing observations in model fields", "Missing half-hour values", "")
    ax.barh(FIELDS, [audit["missing"][k] for k in FIELDS])
    save(fig, "missingness")
    fig, ax = axes("Generation share distributions", "Share of grid generation (%)", "Hours")
    for name in ("GAS_perc", "WIND_perc", "SOLAR_perc"):
        ax.hist(data[:, FIELDS.index(name)], bins=35, histtype="step", label=name)
    ax.legend()
    save(fig, "share_distributions")
    fig, ax = axes("Held-out one-hour classification", "Predicted category", "Observed category")
    c = np.array(detail["confusion"])
    ax.imshow(c, cmap="Blues")
    ax.set_xticks(range(3), ["Low", "Medium", "High"])
    ax.set_yticks(range(3), ["Low", "Medium", "High"])
    for i, j in np.ndindex(c.shape):
        ax.text(j, i, str(c[i, j]), ha="center", va="center", color="white" if c[i, j] > c.max() / 2 else "black")
    save(fig, "confusion_matrix")
    actual, pred = detail["reg_actual"], detail["reg_pred"]
    for residual in (False, True):
        fig, ax = axes(
            "Held-out one-hour " + ("residuals" if residual else "predictions"),
            "Observed intensity (gCO₂/kWh)",
            "Predicted minus observed" if residual else "Predicted intensity",
        )
        ax.scatter(actual, pred - actual if residual else pred, s=4, alpha=0.22)
        if residual:
            ax.axhline(0, color=BLUE)
        else:
            ax.plot([actual.min(), actual.max()], [actual.min(), actual.max()], color=BLUE)
        save(fig, "residuals" if residual else "regression")
    fig, ax = axes("Gradient descent on standardized carbon lags", "Iteration", "Half mean squared error")
    ax.plot(detail["costs"])
    save(fig, "gradient_descent")
    fig, ax = axes("Expanding training history • Ridge", "Training hours", "MAE (gCO₂/kWh)")
    for key in ("train_mae", "validation_mae"):
        ax.plot(
            [r["train_hours"] for r in detail["learning_curve"]],
            [r[key] for r in detail["learning_curve"]],
            label=key,
        )
    ax.legend()
    save(fig, "learning_curve")
    fig, ax = axes("Ridge validation error by regularization", "Alpha", "MAE")
    rows = [r for r in logs if r["task"] == "regression" and "alpha" in r["params"]]
    ax.plot([r["params"]["alpha"] for r in rows], [r["validation"]["mae"] for r in rows], "o-")
    save(fig, "validation_curve")
    fig, ax = axes(
        "24-hour forecast issued " + iso(detail["forecast_origin"])[:16] + " UTC", "Horizon (hours)", "gCO₂/kWh"
    )
    for key in ("actual", "pred"):
        ax.plot(range(1, 25), detail["forecast_" + key], label=key)
    ax.legend()
    save(fig, "forecast")
    fig, ax = axes("Rolling-origin error by horizon", "Horizon (hours)", "Test MAE (gCO₂/kWh)")
    for r in logs:
        if r["task"] == "forecast":
            ax.plot(range(1, 25), [h["mae"] for h in r["horizons"]], label=r["algorithm"])
    ax.legend()
    save(fig, "horizon_error")
    p = exploration["pca"]
    fig, ax = axes("Variance explained by generation components", "Principal component", "Fraction")
    ax.bar(range(1, len(p["variance"]) + 1), p["variance"], label="Individual")
    ax.plot(range(1, len(p["variance"]) + 1), p["cumulative"], label="Cumulative", color=BLUE)
    ax.legend()
    save(fig, "pca_variance")
    fig, ax = axes("Grid operating profiles in two principal components", "PC1", "PC2")
    ax.scatter(
        [r["pc1"] for r in p["sample"]],
        [r["pc2"] for r in p["sample"]],
        c=[r["cluster"] for r in p["sample"]],
        cmap="viridis",
        s=8,
    )
    save(fig, "clusters_pca")
    fig, ax = axes("Choosing a cluster count", "Number of clusters", "Train inertia")
    k = exploration["clusters"]["candidates"]
    ax.plot([r["k"] for r in k], [r["inertia"] for r in k], "o-")
    ax2 = ax.twinx()
    ax2.set_ylabel("Validation silhouette")
    ax2.plot([r["k"] for r in k], [r["silhouette"] for r in k], "s--", color=BLUE)
    save(fig, "cluster_selection")
    fig, ax = axes("Highest-lift carbon associations", "Training lift")
    rules = exploration["associations"]["rules"][:6][::-1]
    ax.barh([r["antecedent"] + " → " + r["consequent"] for r in rules], [r["lift"] for r in rules])
    ax.tick_params(axis="y", labelsize=7)
    save(fig, "associations")
    fig, ax = axes(
        "Realized difference from earliest start • 12 kWh at 4 kW",
        "Earliest minus selected (g CO₂)",
        "Forecast origins",
    )
    ax.hist([r["savings_g"] for r in detail["backtests"]], bins=35)
    ax.axvline(0, color=BLUE)
    save(fig, "scheduling")
