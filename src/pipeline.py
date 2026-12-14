from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import shutil
import uuid
import numpy as np
from .config import FIELDS, RAW, REGISTRY, REPORTS, ROOT, dump, iso, sha
from .data import acquire, read_source
from .evaluation import drift, seasonal_reference
from .exploration import association, explore
from .features import PERIODS, samples
from .learning import evaluate, fit_models, output
from .registry import accepted, atomic_json, gates, promote, validate_candidate
from .reporting import charts, table
from .walkforward import walk_forward


def preprocess(parsed):
    hours, data, audit = parsed
    if audit["usable_target_hours"] == 0 or audit["incomplete_feature_hours"] == len(hours):
        raise ValueError("No usable hourly data")
    return hours, data


def engineering(prepared):
    hours, data = prepared
    single, multi = samples(hours, data, 1), samples(hours, data, 24, stride=6)
    if min(len(s[0]) for d in (single, multi) for s in d.values()) < 50:
        raise ValueError("Insufficient real observations in one or more temporal partitions")
    return single, multi


def analyses(prepared, cuts):
    hours, data = prepared
    result = explore(hours, data)
    result["associations"] = association(hours, data, cuts)
    # Compare the held-out test window against the same calendar months of the training
    # window. Measuring drift against the matching season (rather than the whole training
    # span) keeps the annual carbon/fuel-mix cycle from firing an alert on every feature.
    train = hours < PERIODS["validation"][0]
    recent = hours >= PERIODS["test"][0]
    reference = train & seasonal_reference(hours, hours[recent])
    result["drift"] = drift(data[reference], data[recent], FIELDS)
    return result


def drift_gate(analysis):
    """Block a release when distribution drift is widespread. ``drift`` already compares
    like seasons, so a healthy dataset alerts on only a few features; tolerate up to a
    third of them before refusing the release."""
    rows = [r for r in analysis["drift"] if r.get("alert") is not None]
    alerts = sum(1 for r in rows if r["alert"])
    return bool(rows) and alerts <= len(rows) // 3


def compute_checks(evaluated, datasets, audit, analysis, root=REGISTRY):
    bundle, logs, detail, _ = evaluated
    prior = None
    if (root / "active.json").exists():
        _, existing = accepted(root)
        if audit["sha256"] == existing["dataset_sha256"]:
            prior = existing["validation_scores"]
    checks = gates(logs, bundle["selected"], prior)
    x, _, day, _ = datasets[1]["validation"]
    forecast = output(bundle["forecast"], x[:2], day[:2], "forecast")
    pr = output(bundle["classification"], x[:2], day[:2], "classification")
    checks.update(
        forecast_shape=forecast.shape == (2, 24),
        finite=bool(np.isfinite(forecast).all()),
        probabilities=bool(np.allclose(pr.sum(1), 1)),
        scheduler=all(r["regret_g"] >= -1e-8 for r in detail["backtests"]),
        drift_stable=drift_gate(analysis),
    )
    return checks


def write_version(parsed, datasets, evaluated, analysis, checks, root=REGISTRY):
    hours, data, audit = parsed
    bundle, logs, detail, analogs = evaluated
    now = datetime.now(timezone.utc)
    version = now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    folder = root / version
    folder.mkdir(parents=True)
    metrics = dict(
        experiments=logs,
        scheduling=detail["scheduling"],
        learning_curve=detail["learning_curve"],
        feature_importance=detail["importance"],
        splits={k: [iso(a), iso(b)] for k, (a, b) in PERIODS.items()},
        origin_counts={
            task: {k: len(v[0]) for k, v in d.items()}
            for task, d in zip(("one_hour", "forecast"), datasets, strict=True)
        },
    )
    try:
        # Additive rolling-origin evaluation over the whole test year (daily refit of the
        # selected models, winter/summer breakdowns). Never block a release on it.
        metrics["walk_forward"] = walk_forward(hours, data, bundle)
    except (ValueError, KeyError, IndexError) as exc:
        metrics["walk_forward"] = {"error": type(exc).__name__ + ": " + str(exc)}
    for name, obj in [("models", bundle), ("metrics", metrics), ("analytics", analysis), ("audit", audit)]:
        dump(folder / (name + ".json"), obj)
    np.savez_compressed(folder / "history.npz", hours=hours, data=data)
    np.savez_compressed(folder / "analogs.npz", **analogs)
    table(folder / "backtest.csv", detail["backtests"])
    records = [
        dict(
            version=version,
            dataset_sha256=audit["sha256"],
            task=r["task"],
            model=r["algorithm"],
            split=split,
            fit_seconds=r["seconds"],
            metric=m,
            value=v,
        )
        for r in logs
        for split in ("train", "validation", "test")
        for m, v in r[split].items()
        if isinstance(v, (int, float))
    ]
    table(folder / "experiments.csv", records)
    manifest = dict(
        version=version,
        trained_at=now.isoformat(),
        dataset_sha256=audit["sha256"],
        seed=351,
        python=platform.python_version(),
        numpy=np.__version__,
        checks=checks,
        selected=bundle["selected"],
        validation_scores={
            r["task"]: r["validation"].get("mae", r["validation"].get("macro_f1"))
            for r in logs
            if r["algorithm"] == bundle["selected"][r["task"]]
        },
        files={p.name: sha(p) for p in folder.iterdir() if p.is_file()},
    )
    dump(folder / "manifest.json", manifest)
    return folder, manifest


def report(parsed, evaluated, analysis, release):
    folder, manifest = release
    figures = folder / "figures"
    charts(figures, *parsed, evaluated[1], evaluated[2], analysis, manifest["selected"])
    manifest["files"].update({p.relative_to(folder).as_posix(): sha(p) for p in figures.glob("*.png")})
    dump(folder / "manifest.json", manifest)
    return folder, manifest


def finish(release, root=REGISTRY, reports=REPORTS):
    folder, manifest = release
    validate_candidate(folder, manifest)
    # The API reads the immutable bundle. Keep the old pointer if report publication fails.
    for part in ("metrics", "experiments", "figures"):
        (reports / part).mkdir(parents=True, exist_ok=True)
    for name in ("audit", "analytics", "metrics", "manifest"):
        shutil.copy2(folder / (name + ".json"), reports / "metrics" / (name + ".json"))
    for name in ("backtest.csv", "experiments.csv"):
        shutil.copy2(folder / name, reports / "experiments" / name)
    shutil.copytree(folder / "figures", reports / "figures", dirs_exist_ok=True)
    if reports == ROOT / "reports":
        (ROOT / "data/processed").mkdir(parents=True, exist_ok=True)
        shutil.copy2(folder / "history.npz", ROOT / "data/processed/hourly.npz")
    promote(root, folder, manifest)
    return manifest["version"]


def status(state, runner, message, flow_run_id=None):
    atomic_json(
        REPORTS / "workflow.json",
        dict(
            state=state,
            runner=runner,
            message=message,
            flow_run_id=flow_run_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
        ),
    )


def run(path=RAW, refresh=False):
    status("running", "local Python", "Reading source")
    try:
        parsed = read_source(acquire(Path(path), refresh=refresh))
        prepared = preprocess(parsed)
        ds = engineering(prepared)
        trained = fit_models(*ds)
        evaluated = evaluate(*ds, trained)
        analysis = analyses(prepared, trained[2])
        checks = compute_checks(evaluated, ds, parsed[2], analysis)
        release = write_version(parsed, ds, evaluated, analysis, checks)
        version = finish(report(parsed, evaluated, analysis, release))
        status("success", "local Python", version)
        return version
    except Exception as exc:
        status("failure", "local Python", str(exc))
        raise


if __name__ == "__main__":
    import sys

    print(json.dumps({"version": run(refresh="--refresh" in sys.argv)}))
