from pathlib import Path
import hashlib
import json
import os
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/df_fuel_ckan.csv"
REGISTRY = Path(os.environ.get("GRIDSHIFT_MODELS", ROOT / "models"))
REPORTS = Path(os.environ.get("GRIDSHIFT_REPORTS", ROOT / "reports"))
RESOURCE = "f93d1835-75bc-43e5-84ad-12472b180a98"
CSV_URL = f"https://api.neso.energy/dataset/88313ae5-94e4-4ddc-a790-593554d8c6b9/resource/{RESOURCE}/download/df_fuel_ckan.csv"
MIX = ["GAS", "COAL", "NUCLEAR", "WIND", "WIND_EMB", "HYDRO", "IMPORTS", "BIOMASS", "OTHER", "SOLAR", "STORAGE"]
SHARES = [s + "_perc" for s in MIX]
TARGET = "CARBON_INTENSITY"
FIELDS = [TARGET, "GENERATION", "RENEWABLE_perc", "FOSSIL_perc", *SHARES]
START, VALID, TEST, END = [
    int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp())
    for d in ("2023-01-01", "2025-01-01", "2025-07-01", "2026-01-01")
]


def iso(t):
    return datetime.fromtimestamp(int(t), timezone.utc).isoformat()


def utc(s):
    d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return (
        int(d.astimezone(timezone.utc).timestamp())
        if d.tzinfo
        else int(d.replace(tzinfo=timezone.utc).timestamp())
    )


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False), encoding="utf8")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
