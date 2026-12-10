from time import perf_counter
import numpy as np
from .estimators import descent_example, forest, logistic, predict, raw_predict, ridge, scaler, transform
from .evaluation import class_scores, reg_scores
from .features import NAMES
from .recommendation import backtest


def fit_models(single, multi):
    x, y, _, _ = single["train"]
    cuts = np.quantile(y[:, 0], [1 / 3, 2 / 3]).tolist()
    labels = np.digitize(y[:, 0], cuts)
    xm, ym, _, _ = multi["train"]
    candidates = {"classification": {}, "regression": {}, "forecast": {}}
    elapsed = {}

    def fit(task, name, func, *args):
        t = perf_counter()
        candidates[task][name] = func(*args)
        elapsed[task + "." + name] = perf_counter() - t

    candidates["classification"]["Majority"] = dict(kind="dummy", **{"class": int(np.bincount(labels).argmax())})
    candidates["classification"]["Last category"] = dict(kind="last_category", thresholds=cuts)
    for penalty in (0.001, 0.015):
        fit("classification", f"Softmax L2={penalty}", logistic, x, labels, penalty)
    fit("classification", "Random forest", forest, x, labels, "classification", 6)
    candidates["regression"]["Persistence"] = dict(kind="persistence")
    for alpha in (1, 100):
        fit("regression", f"Ridge alpha={alpha}", ridge, x, y, alpha)
    fit("regression", "Random forest", forest, x, y, "regression", 7)
    candidates["forecast"].update({"Persistence": dict(kind="persistence"), "Previous day": dict(kind="seasonal")})
    for alpha in (5, 200):
        fit("forecast", f"Direct Ridge alpha={alpha}", ridge, xm, ym, alpha)
    return candidates, elapsed, cuts


def output(model, x, day, task):
    if model["kind"] == "seasonal":
        return day
    p = predict(model, x)
    if task == "forecast" and p.shape[1] == 1:
        return np.repeat(p, 24, axis=1)
    return p


def evaluate(single, multi, trained):
    candidates, elapsed, cuts = trained
    logs, selected, bundle, detail = [], {}, {}, {}
    for task, options in candidates.items():
        data = multi if task == "forecast" else single
        score = "macro_f1" if task == "classification" else "mae"
        rows = []
        for name, model in options.items():
            row = dict(
                task=task,
                algorithm=name,
                seconds=elapsed.get(task + "." + name, 0.0),
                params={
                    k: v for k, v in model.items() if k in ("alpha", "penalty", "depth", "seed", "iterations")
                },
                feature_set=NAMES,
            )
            if model["kind"] == "forest":
                row["params"]["trees"] = len(model["trees"])
            for partition in ("train", "validation"):
                x, y, day, _ = data[partition]
                pred = output(model, x, day, task)
                row[partition] = (
                    class_scores(np.digitize(y[:, 0], cuts), pred.argmax(1))
                    if task == "classification"
                    else reg_scores(y, pred)
                )
            rows.append(row)
        winner = (max if task == "classification" else min)(rows, key=lambda r: r["validation"][score])[
            "algorithm"
        ]
        selected[task], bundle[task] = winner, options[winner]
        x, y, day, times = data["test"]
        for row in rows:
            pred = output(options[row["algorithm"]], x, day, task)
            row["test"] = (
                class_scores(np.digitize(y[:, 0], cuts), pred.argmax(1))
                if task == "classification"
                else reg_scores(y, pred)
            )
            if task == "forecast":
                row["horizons"] = [reg_scores(y[:, j], pred[:, j]) for j in range(24)]
            if task == "regression":
                raw = raw_predict(options[row["algorithm"]], x)
                row["negative_before_clip"] = int((raw < 0).sum())
                row["raw_test_mae"] = reg_scores(y, raw)["mae"]
        logs.extend(rows)
        p = output(bundle[task], x, day, task)
        if task == "classification":
            detail["confusion"] = class_scores(np.digitize(y[:, 0], cuts), p.argmax(1))["confusion"]
        elif task == "regression":
            detail["reg_actual"], detail["reg_pred"] = y[:, 0], p[:, 0]
            base = reg_scores(y, p)["mae"]
            rng = np.random.default_rng(351)
            importance = {}
            for j, feature in enumerate(NAMES):
                xp = x.copy()
                xp[:, j] = rng.permutation(xp[:, j])
                importance[feature] = reg_scores(y, output(bundle[task], xp, day, task))["mae"] - base
            detail["importance"] = importance
        else:
            detail["forecast_actual"], detail["forecast_pred"] = y[0], p[0]
            detail["forecast_origin"] = int(times[0])
            detail["backtests"], detail["scheduling"] = backtest(p, y, times)
    x, y, _, _ = single["train"]
    vx, vy, _, _ = single["validation"]
    curves = []
    for fraction in (0.25, 0.5, 0.75, 1.0):
        n = int(len(x) * fraction)
        model = ridge(x[:n], y[:n], 1.0)
        curves.append(
            dict(
                train_hours=n,
                train_mae=reg_scores(y[:n], predict(model, x[:n]))["mae"],
                validation_mae=reg_scores(vy, predict(model, vx))["mae"],
            )
        )
    detail.update(costs=descent_example(x, y[:, 0]), learning_curve=curves)
    bundle.update(thresholds=cuts, selected=selected, features=NAMES)
    ax, ay, _, at = multi["train"]
    analog_scale = scaler(ax)
    analog = dict(x=transform(ax, analog_scale).astype("float32"), y=ay.astype("float32"), t=at)
    bundle["analog_scale"] = analog_scale
    return bundle, logs, detail, analog
