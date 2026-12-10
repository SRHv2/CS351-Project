"""Audit the source and average pairs of equal-duration MW / intensity readings."""

import csv
import os
import tempfile
import urllib.request
from urllib.error import HTTPError, URLError
from collections import Counter
from pathlib import Path

import numpy as np

from .config import CSV_URL, END, FIELDS, RAW, START, TARGET, iso, sha, utc


def is_transient_download_error(error):
    if isinstance(error, HTTPError):
        return error.code in {408, 429} or 500 <= error.code < 600
    return isinstance(error, (URLError, TimeoutError, ConnectionError))


def acquire(path=RAW, refresh=False):
    path = Path(path)
    if path.is_file() and not refresh:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(CSV_URL, timeout=90) as response:
            while data := response.read(1 << 20):
                out.write(data)
        read_source(Path(name))  # A failed refresh leaves the previous snapshot intact.
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    return path


def validate_columns(names):
    missing = sorted(set(["DATETIME", *FIELDS]).difference(names))
    if missing:
        raise ValueError("Missing columns: " + ", ".join(missing))


def numeric(s):
    try:
        v = float(s)
        return v if np.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


def invalid_value(name, a):
    if name.startswith(("IMPORTS", "STORAGE")):
        return np.abs(a) > 100 if name.endswith("_perc") else np.zeros(a.shape, bool)
    if name.endswith("_perc"):
        return (a < 0) | (a > 100)
    return a < 0


def read_source(path, start=START, end=END):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        fields = rows.fieldnames or []
        validate_columns(fields)
        numeric_names = [s for s in fields if s != "DATETIME"]
        times, values = [], []
        total = bad_time = 0
        first, last = None, None
        for row in rows:
            total += 1
            try:
                t = utc(row["DATETIME"])
            except (ValueError, TypeError, OverflowError):
                bad_time += 1
                continue
            first = t if first is None else min(t, first)
            last = t if last is None else max(t, last)
            if start <= t < end:
                times.append(t)
                values.append([numeric(row[s]) for s in numeric_names])
    if not values:
        raise ValueError("No observations in requested period")
    times = np.array(times, dtype=np.int64)
    a = np.asarray(values)
    gaps = np.diff(np.unique(times))
    audit = dict(
        source_file=Path(path).name,
        sha256=sha(Path(path)),
        full_rows=total,
        columns=fields,
        full_coverage=[iso(first), iso(last)],
        invalid_source_timestamps=bad_time,
        period=[iso(start), iso(end)],
        period_rows=len(a),
        period_coverage=[iso(times.min()), iso(times.max())],
        out_of_order=int((np.diff(times) < 0).sum()),
        invalid_values={},
        missing={},
        distributions={},
        dtypes={s: "float64" for s in numeric_names},
        interval_seconds=dict(Counter(map(str, gaps))),
    )
    audit["dtypes"]["DATETIME"] = "UTC datetime"
    for j, s in enumerate(numeric_names):
        col = a[:, j]
        audit["missing"][s] = int(np.isnan(col).sum())
        bad = invalid_value(s, col)
        audit["invalid_values"][s] = int(bad.sum())
        col[bad] = np.nan
        finite = col[np.isfinite(col)]
        if finite.size:
            lo, q1, med, q3, hi = np.quantile(finite, [0, 0.25, 0.5, 0.75, 1])
            iqr = q3 - q1
            audit["distributions"][s] = dict(
                min=lo,
                q1=q1,
                median=med,
                q3=q3,
                max=hi,
                mean=float(finite.mean()),
                iqr_outliers=int(((finite < q1 - 1.5 * iqr) | (finite > q3 + 1.5 * iqr)).sum()),
            )
    selected = a[:, [numeric_names.index(s) for s in FIELDS]]
    hours, hourly, quality = hourly_grid(times, selected, start, end)
    audit.update(quality)
    audit["usable_target_hours"] = int(np.isfinite(hourly[:, FIELDS.index(TARGET)]).sum())
    clean = a[np.isfinite(a).all(axis=1)]
    if len(clean) > 1:
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = np.corrcoef(clean, rowvar=False)
        audit["correlation_columns"] = numeric_names
        audit["correlations"] = [[float(v) if np.isfinite(v) else None for v in row] for row in corr]
    return hours, hourly, audit


def hourly_grid(times, values, start, end):
    hours = np.arange(start, end, 3600, dtype=np.int64)
    times = np.asarray(times, dtype=np.int64)
    values = np.asarray(values, dtype=float)
    unique, count = np.unique(times, return_counts=True)
    duplicate = unique[count > 1]
    aligned = (times % 1800 == 0) & (times >= start) & (times < end)
    good = aligned & ~np.isin(times, duplicate)
    grid = np.full((len(hours) * 2, values.shape[1]), np.nan)
    grid[(times[good] - start) // 1800] = values[good]
    hourly = grid.reshape(len(hours), 2, -1).mean(axis=1)
    # Quarantine the entire hour when an extra off-grid observation makes its meaning ambiguous.
    odd_hours = np.unique((times[~aligned] - start) // 3600)
    hourly[odd_hours[(odd_hours >= 0) & (odd_hours < len(hours))]] = np.nan
    missing = np.setdiff1d(np.arange(start, end, 1800), unique)
    return (
        hours,
        hourly,
        dict(
            hour_slots=len(hours),
            duplicate_excess=int((count - 1).sum()),
            duplicate_timestamps=[iso(t) for t in duplicate],
            off_grid_rows=int((~aligned).sum()),
            missing_half_hours=len(missing),
            missing_intervals=[iso(t) for t in missing],
            incomplete_feature_hours=int((~np.isfinite(hourly).all(axis=1)).sum()),
        ),
    )
