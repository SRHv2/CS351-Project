import numpy as np
from .config import FIELDS, START, VALID, TEST, END

LAGS = [1, 2, 3, 6, 12, 24, 25, 48, 168]
MIX_FEATURES = [
    "GENERATION",
    "RENEWABLE_perc",
    "FOSSIL_perc",
    "WIND_perc",
    "SOLAR_perc",
    "GAS_perc",
    "NUCLEAR_perc",
    "IMPORTS_perc",
]
NAMES = (
    [f"carbon_lag_{h}" for h in LAGS]
    + ["mean_3", "mean_24", "sd_24"]
    + MIX_FEATURES
    + [
        "hour",
        "weekday",
        "month",
        "weekend",
        "hour_sin",
        "hour_cos",
        "week_sin",
        "week_cos",
        "year_sin",
        "year_cos",
    ]
)
PERIODS = {"train": (START, VALID), "validation": (VALID, TEST), "test": (TEST, END)}


def features(hours, data):
    """Origin is the UTC start of the first unseen target hour, including one beyond the grid."""
    if len(hours) < 168 or not (np.diff(hours) == 3600).all():
        raise ValueError("A regular hourly grid with at least 168 slots is required")
    idx = np.arange(168, len(hours) + 1)
    origin = hours[0] + idx * 3600
    carbon = data[:, 0]
    window = np.lib.stride_tricks.sliding_window_view(carbon, 24)[idx - 24]
    hod = origin // 3600 % 24
    dow = (origin // 86400 + 3) % 7
    month = origin.astype("datetime64[s]").astype("datetime64[M]").astype(int) % 12 + 1
    angle = 2 * np.pi
    x = np.column_stack(
        [
            *(carbon[idx - lag] for lag in LAGS),
            window[:, -3:].mean(1),
            window.mean(1),
            window.std(1),
            *(data[idx - 1, FIELDS.index(s)] for s in MIX_FEATURES),
            hod,
            dow,
            month,
            dow >= 5,
            np.sin(angle * hod / 24),
            np.cos(angle * hod / 24),
            np.sin(angle * dow / 7),
            np.cos(angle * dow / 7),
            np.sin(angle * (month - 1) / 12),
            np.cos(angle * (month - 1) / 12),
        ]
    )
    return origin, idx, x


def samples(hours, data, horizon, stride=1):
    origin, idx, x = features(hours, data)
    keep = (idx + horizon <= len(data)) & np.isfinite(x).all(1) & (origin // 3600 % stride == 0)
    origin, idx, x = origin[keep], idx[keep], x[keep]
    offsets = np.arange(horizon)
    y = data[idx[:, None] + offsets, 0]
    day = data[idx[:, None] + offsets - 24, 0]
    good = np.isfinite(y).all(1) & np.isfinite(day).all(1)
    result = {}
    for name, (start, end) in PERIODS.items():
        m = good & (origin >= start) & (origin + horizon * 3600 <= end)
        result[name] = (x[m], y[m], day[m], origin[m])
    return result
