"""Shared inference service used by the HTTP routes, CLI and offline demonstration."""

import csv
import io
import json
import threading
from time import monotonic, time
import numpy as np
from . import live
from .config import FIELDS, REGISTRY, REPORTS, SHARES, TEST, iso, utc
from .estimators import predict, transform
from .features import NAMES, features
from .learning import output
from .recommendation import schedule
from .registry import accepted

LABELS = ["low", "medium", "high"]


def known_number(value):
    return float(value) if np.isfinite(value) else None


def stamp(value):
    from datetime import datetime

    if isinstance(value, int):
        return value
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.microsecond:
        raise ValueError("Use timezone-aware timestamps at whole-second precision")
    return utc(str(value))


def feature_row(raw):
    if set(raw) != set(NAMES):
        raise ValueError("Feature columns must match GET /models feature_names exactly")
    if any(isinstance(raw[k], bool) for k in NAMES):
        raise ValueError("Expected numeric feature values")
    x = np.array([float(raw[k]) for k in NAMES], float)
    if not np.isfinite(x).all() or np.max(np.abs(x)) > 1e8:
        raise ValueError("Features must be finite and within a realistic numeric range")
    vals = dict(zip(NAMES, x, strict=True))
    for k, v in vals.items():
        if (k.startswith(("carbon_", "mean_", "sd_")) or k == "GENERATION") and v < 0:
            raise ValueError("Negative value for " + k)
        if k.endswith("_perc") and not (-100 if k == "IMPORTS_perc" else 0) <= v <= 100:
            raise ValueError("Percentage out of range for " + k)
        if k.endswith(("_sin", "_cos")) and abs(v) > 1:
            raise ValueError("Cyclical feature out of range")
    for k, low, high in (("hour", 0, 23), ("weekday", 0, 6), ("month", 1, 12), ("weekend", 0, 1)):
        if vals[k] % 1 or not low <= vals[k] <= high:
            raise ValueError("Invalid calendar value for " + k)
    return x[None, :]


class Service:
    def __init__(self, root=REGISTRY):
        self.folder, self.manifest = accepted(root)

        def read(name):
            return json.loads((self.folder / (name + ".json")).read_text(encoding="utf8"))

        self.models, self.analytics, self.metrics, self.audit = [
            read(k) for k in ("models", "analytics", "metrics", "audit")
        ]
        with np.load(self.folder / "history.npz", allow_pickle=False) as data:
            self.h, self.d = data["hours"], data["data"]
        with np.load(self.folder / "analogs.npz", allow_pickle=False) as data:
            self.ax, self.ay, self.at = data["x"], data["y"], data["t"]
        self.origins, self.idx, self.x = features(self.h, self.d)
        self.cache = {}
        self.lock = threading.Lock()

    def cached(self, key, loader, ttl=150):
        with self.lock:
            if key in self.cache:
                until, value, error = self.cache[key]
                if monotonic() < until:
                    if error:
                        raise ValueError(error)
                    return value
            try:
                value = loader()
            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                self.cache[key] = (monotonic() + 30, None, "Provider data unavailable: " + type(exc).__name__)
                raise ValueError(self.cache[key][2]) from exc
            self.cache[key] = (monotonic() + ttl, value, None)
            return value

    def replay(self, origin):
        t = int(self.h[-24]) if origin is None else stamp(origin)
        pos = int(np.searchsorted(self.origins, t))
        if t < TEST or pos >= len(self.x) or self.origins[pos] != t or not np.isfinite(self.x[pos]).all():
            raise ValueError("Choose an eligible whole-hour replay origin in the final test period")
        idx = self.idx[pos]
        day = self.d[idx - 24 : idx, 0]
        if not np.isfinite(day).all():
            raise ValueError("Previous-day profile is incomplete")
        return t, self.x[pos : pos + 1], day[None, :], self.d[idx - 1], "Historical replay", None

    def context(self, mode="replay", origin=None):
        if mode == "replay":
            return self.replay(origin)
        if mode != "live" or origin is not None:
            raise ValueError("Use replay mode for a specified origin")
        try:
            h, d = self.cached("history", live.recent_observations)
            origins, idx, x = features(h, d)
            now = int(time())
            # Require the latest closed hour so every returned forecast slot still covers now or later.
            target = now // 3600 * 3600
            pos = int(np.searchsorted(origins, target))
            if pos >= len(idx) or origins[pos] != target or not np.isfinite(x[pos]).all():
                raise ValueError("Latest completed hourly inputs are missing or stale")
            j = idx[pos]
            day = d[j - 24 : j, 0]
            if not np.isfinite(day).all():
                raise ValueError("Seasonal history is incomplete")
            return int(origins[pos]), x[pos : pos + 1], day[None, :], d[j - 1], "Live NESO observations", None
        except (ValueError, OSError) as exc:
            return (*self.replay(None)[:-1], str(exc))

    def forecast(self, mode="replay", origin=None):
        t, x, day, _, source, reason = self.context(mode, origin)
        vals = output(self.models["forecast"], x, day, "forecast")[0]
        return dict(
            origin=iso(t),
            observations_through=iso(t),
            observation_age_hours=round((time() - t) / 3600, 2),
            source=source,
            fallback_reason=reason,
            model=self.models["selected"]["forecast"],
            version=self.manifest["version"],
            unit="gCO2/kWh",
            intervals=[dict(start=iso(t + i * 3600), intensity=float(v)) for i, v in enumerate(vals)],
        )

    def current(self, mode="replay", origin=None):
        t, _, _, last, source, reason = self.context(mode, origin)
        return dict(
            interval_start=iso(t - 3600),
            interval_end=iso(t),
            source=source,
            fallback_reason=reason,
            intensity=float(last[0]),
            renewable_share=float(last[2]),
            mix={k.removesuffix("_perc"): known_number(last[FIELDS.index(k)]) for k in SHARES},
            age_hours=round((time() - t) / 3600, 2),
        )

    def history(self, hours=168, end=None):
        t = stamp(end) if end else int(self.h[-1] + 3600)
        ix = (self.h >= t - hours * 3600) & (self.h < t)
        return [
            dict(
                start=iso(o),
                intensity=known_number(v[0]),
                renewable_share=known_number(v[2]),
            )
            for o, v in zip(self.h[ix], self.d[ix], strict=True)
        ]

    def prediction(self, raw=None, origin=None):
        if raw is not None and origin is not None:
            raise ValueError("Supply either a replay origin or features")
        x = feature_row(raw) if raw is not None else self.replay(origin)[1]
        pr = predict(self.models["classification"], x)[0]
        return dict(
            intensity=float(predict(self.models["regression"], x)[0, 0]),
            category=LABELS[int(pr.argmax())],
            probabilities=dict(zip(LABELS, pr.tolist(), strict=True)),
            version=self.manifest["version"],
        )

    def batch(self, content):
        if len(content) > 1_000_000:
            raise ValueError("CSV exceeds 1 MB")
        try:
            reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), strict=True)
            names = reader.fieldnames or []
            if names != ["origin"] and (len(names) != len(NAMES) or set(names) != set(NAMES)):
                raise ValueError("CSV header must be origin or the complete named feature set")
            rows = []
            for i, row in enumerate(reader, start=2):
                if i > 1001:
                    raise ValueError("Limit is 1000 data rows")
                try:
                    if None in row or None in row.values():
                        raise ValueError("Incorrect number of fields")
                    rows.append(
                        self.prediction(origin=row["origin"]) if names == ["origin"] else self.prediction(raw=row)
                    )
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"CSV line {i}: {exc}") from exc
            if not rows:
                raise ValueError("CSV has no data rows")
            return rows
        except (UnicodeDecodeError, csv.Error) as exc:
            raise ValueError("Invalid UTF-8 CSV") from exc

    def recommend(
        self,
        energy_kwh,
        power_kw,
        earliest,
        deadline,
        max_duration=None,
        mode="replay",
        origin=None,
        expected_forecast_origin=None,
    ):
        forecast = self.forecast(mode, origin)
        t = stamp(forecast["origin"])
        if expected_forecast_origin is not None and t != stamp(expected_forecast_origin):
            reason = forecast["fallback_reason"]
            detail = f" Current source: {forecast['source']}. {reason or ''}".rstrip()
            raise ValueError(
                "The forecast changed. Refresh the forecast and choose the time window again." + detail
            )
        a, b = stamp(earliest), stamp(deadline)
        if forecast["source"].startswith("Live") and a < time():
            raise ValueError("Choose an hourly start in the future")
        res = schedule(
            [r["intensity"] for r in forecast["intervals"]], t, energy_kwh, power_kw, a, b, max_duration
        )
        return dict(
            **res,
            source=forecast["source"],
            origin=forecast["origin"],
            fallback_reason=forecast["fallback_reason"],
            model=forecast["model"],
            version=forecast["version"],
        )

    def analogs(self, origin=None, mode="replay"):
        t, x, *_ = self.context(mode, origin)
        eligible = np.flatnonzero(self.at + 86400 <= t)
        z = transform(x, self.models["analog_scale"])[0]
        distances = np.linalg.norm(self.ax[eligible] - z, axis=1)
        idx = np.argsort(distances)[:5]
        return [
            dict(
                origin=iso(self.at[eligible[j]]),
                distance=float(distances[j]),
                observed_next_24h=self.ay[eligible[j]].tolist(),
            )
            for j in idx
        ]

    def monitoring(self, mode="replay"):
        def state(name):
            path = REPORTS / name
            return json.loads(path.read_text(encoding="utf8")) if path.exists() else {"state": "unavailable"}

        rows = self.analytics["drift"]
        period = "Held-out test window versus the matching season of training"
        if mode == "live":
            from .evaluation import drift, seasonal_reference
            from .config import VALID

            try:
                h, d = self.cached("history", live.recent_observations)
                if len(h) < 168 or int(time()) - int(h[-1] + 3600) > 3600 or not np.isfinite(d[-1]).all():
                    raise ValueError("Recent observations are stale or incomplete")
                train = self.h < VALID
                reference = train & seasonal_reference(self.h, h[-168:])
                rows = drift(self.d[reference], d[-168:], FIELDS)
                period = f"NESO observations through {iso(h[-1] + 3600)} versus the matching season of training"
            except (ValueError, OSError) as exc:
                period += " (historical fallback: " + str(exc) + ")"
        return dict(
            release=self.manifest,
            quality={
                k: self.audit[k]
                for k in (
                    "period_rows",
                    "usable_target_hours",
                    "missing_half_hours",
                    "duplicate_excess",
                    "out_of_order",
                    "incomplete_feature_hours",
                )
            },
            drift=rows,
            drift_period=period,
            workflow=state("workflow.json"),
            tests=state("tests.json"),
        )
