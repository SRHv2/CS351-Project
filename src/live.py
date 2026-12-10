"""Read-only provider clients. Keep live observations and published forecasts separate."""

import json
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import numpy as np
from .config import FIELDS, RESOURCE, iso, utc
from .data import hourly_grid, invalid_value, numeric, validate_columns


def get_json(url):
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "GridShift-CS351/1.0"})
    with urlopen(req, timeout=6) as response:
        return json.load(response)


def recent_observations(now=None):
    now = int(datetime.now(timezone.utc).timestamp()) if now is None else now
    params = urlencode(dict(resource_id=RESOURCE, limit=410, sort="DATETIME desc"))
    payload = get_json("https://api.neso.energy/api/3/action/datastore_search?" + params)
    rows = payload["result"]["records"]
    if not rows:
        raise ValueError("NESO returned no recent history")
    validate_columns(rows[0])
    end = now // 3600 * 3600
    start = end - 192 * 3600
    times, a = [], []
    for row in rows:
        t = utc(row["DATETIME"])
        if start <= t < end:
            times.append(t)
            a.append([numeric(row[s]) for s in FIELDS])
    if not a:
        raise ValueError("No recent completed observations")
    a = np.array(a)
    for j, name in enumerate(FIELDS):
        a[invalid_value(name, a[:, j]), j] = np.nan
    h, d, _ = hourly_grid(times, a, start, end)
    return h, d


def official(kind):
    base = "https://api.carbonintensity.org.uk"
    if kind == "current":
        interval = get_json(base + "/intensity")["data"][0]
        mix = get_json(base + "/generation")["data"]
        return dict(
            source="Official Carbon Intensity API",
            interval=interval,
            generation=mix,
            retrieved_at=iso(datetime.now(timezone.utc).timestamp()),
        )
    t = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    data = get_json(f"{base}/intensity/{t}/fw24h")["data"]
    return dict(
        source="Official national provider forecast",
        intervals=data,
        retrieved_at=iso(datetime.now(timezone.utc).timestamp()),
    )
