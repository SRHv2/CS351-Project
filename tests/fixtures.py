"""Deterministic synthetic data for tests only. Never called by production training."""

import numpy as np
from src.config import FIELDS, TEST, dump, sha
from src.estimators import scaler
from src.features import NAMES
from src.registry import atomic_json


def observations(n=320):
    hours = np.arange(n, dtype=np.int64) * 3600 + TEST
    data = np.ones((n, len(FIELDS)))
    data[:, 0] = 110 + 20 * np.sin(np.arange(n) * 2 * np.pi / 24)
    data[:, 1] = 34000
    data[:, 2] = 37
    return hours, data


def fixture_release(root):
    d = root / "synthetic-tests-only"
    d.mkdir()
    h, a = observations()
    np.savez(d / "history.npz", hours=h, data=a)
    width = len(NAMES)
    dummy = scaler(np.zeros((2, width)))
    np.savez(d / "analogs.npz", x=np.zeros((6, width)), y=np.ones((6, 24)), t=TEST - np.arange(1, 7) * 86400)
    models = dict(
        forecast={"kind": "seasonal"},
        regression={"kind": "persistence"},
        classification={"kind": "dummy", "class": 1},
        selected={"forecast": "Previous day", "classification": "Majority", "regression": "Persistence"},
        analog_scale=dummy,
        thresholds=[100, 120],
        features=NAMES,
    )
    for name, obj in (
        ("models", models),
        ("metrics", {}),
        ("analytics", {"pca": {}, "clusters": {}, "associations": {}, "drift": []}),
        (
            "audit",
            {
                k: 0
                for k in (
                    "period_rows",
                    "usable_target_hours",
                    "missing_half_hours",
                    "duplicate_excess",
                    "out_of_order",
                    "incomplete_feature_hours",
                )
            },
        ),
    ):
        dump(d / (name + ".json"), obj)
    manifest = dict(
        version=d.name,
        selected=models["selected"],
        files={p.name: sha(p) for p in d.iterdir()},
        checks={"fixture": True},
    )
    dump(d / "manifest.json", manifest)
    atomic_json(root / "active.json", {"version": d.name})
    return d
