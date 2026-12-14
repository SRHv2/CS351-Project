"""Walk-forward (rolling-origin) evaluation over the final test year.

The split is 2-year train + 1-year test (see ``src/config.py``). This module simulates the
real daily cadence: at each day cutoff ``t`` in the test year it refits the *selected* model
for each task on the expanding window of data available up to ``t``, predicts forward, and
advances. Only the selected models are refit (selection is decided once on validation), so a
full year of daily refits is cheap when the winners are linear/baseline; the random forest,
which cannot be updated incrementally, is refit on a coarser cadence when it is the winner.

Metrics are reported overall and split by meteorological season (winter DJF, summer JJA),
because GB carbon intensity differs sharply between seasons. The scheduler is backtested on
every test day for a range of job durations and allowed windows against the run-immediately
baseline and the true oracle.
"""

import numpy as np

from .config import END, TEST
from .estimators import forest, logistic, predict, ridge
from .evaluation import class_scores, reg_scores
from .features import features

WINTER, SUMMER = {12, 1, 2}, {6, 7, 8}
DAY = 86400


def _months(times):
    return (np.asarray(times, "int64").astype("datetime64[s]").astype("datetime64[M]").astype(int) % 12) + 1


def _season_mask(times):
    m = _months(times)
    return {"winter": np.isin(m, list(WINTER)), "summer": np.isin(m, list(SUMMER)), "overall": np.ones(len(m), bool)}


def _refit(task, spec, xt, yt, cuts):
    """Refit the selected model on a training slice. Stateless models are returned unchanged."""
    kind = spec["kind"]
    if kind == "ridge":
        return ridge(xt, yt, spec["alpha"])
    if kind == "logistic":
        return logistic(xt, np.digitize(yt[:, 0], cuts), spec["penalty"])
    if kind == "forest":
        target = np.digitize(yt[:, 0], cuts) if task == "classification" else yt
        return forest(xt, target, task, spec["depth"])
    if kind == "dummy":
        return dict(kind="dummy", **{"class": int(np.bincount(np.digitize(yt[:, 0], cuts)).argmax())})
    return spec  # last_category / persistence / seasonal: fixed given the frozen thresholds


def _outputs(model, x, day, task):
    if model["kind"] == "seasonal":
        return day
    p = predict(model, x)
    return np.repeat(p, 24, axis=1) if task == "forecast" and p.shape[1] == 1 else p


def _frame(hours, data, horizon, stride):
    """Every candidate origin with its features, horizon targets and previous-day profile."""
    origin, idx, x = features(hours, data)
    keep = (idx + horizon <= len(data)) & np.isfinite(x).all(1) & (origin // 3600 % stride == 0)
    origin, idx, x = origin[keep], idx[keep], x[keep]
    offs = np.arange(horizon)
    y = data[idx[:, None] + offs, 0]
    day = data[idx[:, None] + offs - 24, 0]
    good = np.isfinite(y).all(1) & np.isfinite(day).all(1)
    return origin[good], x[good], y[good], day[good]


def _schedule_regret(forecast, actual, power=4.0):
    """For one day's 24h forecast, pick each job's start by prediction, score by what happened."""
    rows = []
    for duration in (2, 3, 4):
        for window in (7, 24):
            last = min(window, 24) - duration
            if last < 0:
                continue
            cost = power * np.convolve(actual, np.ones(duration), "valid")[: last + 1]
            predicted = power * np.convolve(forecast, np.ones(duration), "valid")[: last + 1]
            chosen = int(predicted.argmin())
            rows.append(
                {
                    "duration_h": duration,
                    "window_h": window,
                    "chosen_g": float(cost[chosen]),
                    "immediate_g": float(cost[0]),
                    "oracle_g": float(cost.min()),
                    "savings_g": float(cost[0] - cost[chosen]),
                    "regret_g": float(cost[chosen] - cost.min()),
                }
            )
    return rows


def walk_forward(hours, data, bundle, forest_cadence=30):
    cuts = bundle["thresholds"]
    selected = {t: bundle[t] for t in ("classification", "regression", "forecast")}
    o1, x1, y1, d1 = _frame(hours, data, 1, 1)
    o24, x24, y24, d24 = _frame(hours, data, 24, 6)
    first = (int(TEST) // DAY) * DAY
    cutoffs = np.arange(first, int(END), DAY)

    collected = {k: {"pred": [], "true": [], "time": []} for k in ("classification", "regression")}
    fc = {"pred": [], "true": [], "time": []}
    regret, refits, cache = [], {"classification": 0, "regression": 0, "forecast": 0}, {}

    for step, t in enumerate(cutoffs):
        # Next-hour tasks: train on targets that finished at or before t; predict this day's hours.
        train1 = (o1 + 3600) <= t
        eval1 = (o1 >= t) & (o1 < t + DAY)
        # 24h forecast: train on full-day targets ending by t; predict from the first origin of the day.
        train24 = (o24 + 24 * 3600) <= t
        eval24 = np.flatnonzero((o24 >= t) & (o24 < t + DAY))
        if train1.sum() < 50 or not eval1.any() or not train24.sum() or not eval24.size:
            continue
        due = (step % forest_cadence) == 0
        for task, frame in (("classification", (x1, y1, d1)), ("regression", (x1, y1, d1))):
            spec = selected[task]
            fresh = spec["kind"] != "forest" or due or task not in cache
            model = _refit(task, spec, x1[train1], y1[train1], cuts) if fresh else cache[task]
            cache[task] = model
            refits[task] += int(fresh)
            xe, _, de = frame[0][eval1], frame[1][eval1], frame[2][eval1]
            pred = _outputs(model, xe, de, task)
            if task == "classification":
                collected[task]["pred"].append(pred.argmax(1))
                collected[task]["true"].append(np.digitize(y1[eval1, 0], cuts))
            else:
                collected[task]["pred"].append(pred[:, 0])
                collected[task]["true"].append(y1[eval1, 0])
            collected[task]["time"].append(o1[eval1])
        spec = selected["forecast"]
        fresh = spec["kind"] != "forest" or due or "forecast" not in cache
        fmodel = _refit("forecast", spec, x24[train24], y24[train24], cuts) if fresh else cache["forecast"]
        cache["forecast"] = fmodel
        refits["forecast"] += int(fresh)
        e = eval24[0]
        pred = _outputs(fmodel, x24[e : e + 1], d24[e : e + 1], "forecast")[0]
        fc["pred"].append(pred)
        fc["true"].append(y24[e])
        fc["time"].append(o24[e])
        for r in _schedule_regret(pred, y24[e]):
            r["time"] = int(o24[e])
            regret.append(r)

    return _summarise(collected, fc, regret, refits, len(cutoffs))


def _summarise(collected, fc, regret, refits, days):
    out = {"test_days": int(days), "refits": refits, "seasons": ["overall", "winter", "summer"]}

    def by_season(times, score_fn):
        masks = _season_mask(times)
        return {s: score_fn(m) for s, m in masks.items() if m.sum()}

    cls = collected["classification"]
    if cls["true"]:
        true, pred, time = (np.concatenate(cls[k]) for k in ("true", "pred", "time"))
        out["classification"] = by_season(time, lambda m: class_scores(true[m], pred[m]))
    reg = collected["regression"]
    if reg["true"]:
        true, pred, time = (np.concatenate(reg[k]) for k in ("true", "pred", "time"))
        out["regression"] = by_season(time, lambda m: reg_scores(true[m, None], pred[m, None]))
    if fc["true"]:
        true, pred, time = np.array(fc["true"]), np.array(fc["pred"]), np.array(fc["time"])
        out["forecast"] = by_season(time, lambda m: reg_scores(true[m].ravel()[:, None], pred[m].ravel()[:, None]))
        out["forecast_by_horizon"] = [
            reg_scores(true[:, h, None], pred[:, h, None])["mae"] for h in range(true.shape[1])
        ]
    if regret:
        times = np.array([r["time"] for r in regret])
        masks = _season_mask(times)

        def agg(mask):
            rows = [regret[i] for i in np.flatnonzero(mask)]
            return {
                "jobs": len(rows),
                "mean_savings_g": float(np.mean([r["savings_g"] for r in rows])),
                "mean_regret_g": float(np.mean([r["regret_g"] for r in rows])),
                "worse_than_immediate": int(sum(r["savings_g"] < 0 for r in rows)),
            }

        out["scheduler"] = {s: agg(m) for s, m in masks.items() if m.sum()}
    return out
