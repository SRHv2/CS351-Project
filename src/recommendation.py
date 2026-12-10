import math
import numpy as np
from .config import iso


def schedule(intensities, origin, energy, power, earliest, deadline, max_duration=None):
    """Evaluate all UTC hour-aligned starts with an optional fractional final hour."""
    profile = np.asarray(intensities, dtype=float)
    if profile.shape != (24,) or not np.isfinite(profile).all() or np.any(profile < 0):
        raise ValueError("Expected 24 finite nonnegative hourly intensities")
    if not all(math.isfinite(v) and v > 0 for v in (energy, power)):
        raise ValueError("Energy and power must be finite and positive")
    duration = energy / power
    if max_duration is not None and (
        not math.isfinite(max_duration) or max_duration <= 0 or duration > max_duration
    ):
        raise ValueError("Required operating time exceeds the maximum duration")
    if origin % 3600 or earliest % 3600 or not origin <= earliest < deadline <= origin + 86400:
        raise ValueError("Choose an hourly start and a deadline inside the 24-hour forecast")
    if duration > 24 or duration * 3600 > deadline - earliest:
        raise ValueError("The requested energy cannot fit within the available time")
    slots = math.ceil(duration)
    kwh = power * np.clip(duration - np.arange(slots), 0, 1)
    windows = []
    for i in range((earliest - origin) // 3600, 25 - slots):
        start = origin + i * 3600
        finish = start + duration * 3600
        if finish <= deadline + 1e-8:
            from datetime import datetime, timezone

            windows.append(
                dict(
                    start=iso(start),
                    completion=datetime.fromtimestamp(finish, timezone.utc).isoformat(),
                    emissions_g=float(profile[i : i + slots] @ kwh),
                    offset=i,
                )
            )
    if not windows:
        raise ValueError("No feasible hourly start")
    baseline = windows[0]
    windows.sort(key=lambda row: (row["emissions_g"], row["offset"]))
    best = windows[0]
    savings = baseline["emissions_g"] - best["emissions_g"]
    return dict(
        recommended=best,
        earliest_feasible=baseline,
        alternatives=windows[1:4],
        feasible_count=len(windows),
        energy_kwh=energy,
        power_kw=power,
        duration_hours=duration,
        savings_g=savings,
        savings_percent=100 * savings / baseline["emissions_g"] if baseline["emissions_g"] else None,
    )


def backtest(forecasts, observed, origins):
    rows = []
    for pred, actual, t in zip(forecasts, observed, origins, strict=True):
        choice = schedule(pred, int(t), 12, 4, int(t), int(t) + 86400)["recommended"]["offset"]
        costs = 4 * np.convolve(actual, np.ones(3), mode="valid")
        rows.append(
            dict(
                origin=iso(t),
                selected_offset=choice,
                realized_g=float(costs[choice]),
                earliest_g=float(costs[0]),
                oracle_g=float(min(costs)),
                savings_g=float(costs[0] - costs[choice]),
                regret_g=float(costs[choice] - min(costs)),
            )
        )
    savings = np.array([r["savings_g"] for r in rows])
    return rows, dict(
        origins=len(rows),
        mean_savings_g=float(savings.mean()),
        median_savings_g=float(np.median(savings)),
        better=int((savings > 0).sum()),
        worse=int((savings < 0).sum()),
        tied=int((savings == 0).sum()),
        worst_savings_g=float(savings.min()),
        best_savings_g=float(savings.max()),
        mean_oracle_regret_g=float(np.mean([r["regret_g"] for r in rows])),
    )
