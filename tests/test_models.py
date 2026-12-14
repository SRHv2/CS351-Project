from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from src.config import dump
from src.estimators import forest, logistic, predict, ridge
from src.evaluation import drift, reg_scores, seasonal_reference
from src.pipeline import drift_gate
from src.exploration import distances, kmeans, silhouette
from src.registry import accepted, gates, promote
from tests.fixtures import fixture_release


class ModelChecks(unittest.TestCase):
    def test_ridge_multioutput_serialization(self):
        import json

        x = np.arange(100.0)[:, None]
        y = np.column_stack([x[:, 0] + j for j in range(24)])
        m = ridge(x, y, 0.01)
        p = predict(json.loads(json.dumps(m)), x)
        self.assertEqual(p.shape, (100, 24))
        self.assertLess(reg_scores(y, p)["mae"], 0.1)

    def test_softmax_probabilities(self):
        x = np.arange(60.0)[:, None]
        y = np.repeat([0, 1, 2], 20)
        p = predict(logistic(x, y, 0.001), x)
        np.testing.assert_allclose(p.sum(1), 1)
        self.assertTrue(np.isfinite(p).all())
        self.assertGreater((p.argmax(1) == y).mean(), 0.9)

    def test_random_forest_learns_signal(self):
        rng = np.random.default_rng(100)
        x = rng.normal(size=(400, 10))
        y = np.digitize(x[:, 0], [-0.4, 0.4])
        p = predict(forest(x, y, "classification", 4, trees=5), x)
        self.assertGreater((p.argmax(1) == y).mean(), 0.8)

    def test_kmeans(self):
        rng = np.random.default_rng(351)
        x = np.r_[rng.normal(0, 0.1, (50, 2)), rng.normal(4, 0.1, (50, 2))]
        centers, inertia = kmeans(x, 2, 351)
        self.assertLess(inertia, 5)
        self.assertGreater(silhouette(x, distances(x, centers).argmin(1)), 0.8)

    def test_drift(self):
        x = np.linspace(0, 10, 1000)[:, None]
        self.assertAlmostEqual(drift(x, x, ["feature"])[0]["psi"], 0)
        self.assertTrue(drift(x, x + 20, ["feature"])[0]["alert"])

    def test_seasonal_reference_selects_matching_months(self):
        from datetime import datetime, timezone

        def ts(y, m):
            return int(datetime(y, m, 15, tzinfo=timezone.utc).timestamp())

        ref = np.array(
            [ts(2023, m) for m in range(1, 13)] + [ts(2024, m) for m in range(1, 13)]
        )
        recent = np.array([ts(2025, 12), ts(2025, 11)])
        mask = seasonal_reference(ref, recent)
        kept = {datetime.fromtimestamp(int(t), timezone.utc).month for t in ref[mask]}
        self.assertEqual(kept, {11, 12})
        self.assertEqual(int(mask.sum()), 4)  # Nov and Dec of 2023 and 2024

    def test_drift_gate_pass_and_fail(self):
        def analysis(n_alert, n_total=15):
            return {
                "drift": [
                    dict(feature=f"f{i}", psi=1.0, alert=i < n_alert)
                    for i in range(n_total)
                ]
            }

        self.assertTrue(drift_gate(analysis(3)))  # few features drift -> release allowed
        self.assertTrue(drift_gate(analysis(5)))  # exactly one third is tolerated
        self.assertFalse(drift_gate(analysis(6)))  # just over one third is blocked
        self.assertFalse(drift_gate(analysis(14)))  # widespread drift -> blocked
        self.assertFalse(drift_gate({"drift": []}))  # no drift data -> not stable
        # features with too little data (alert=None) are ignored, not counted
        mixed = {"drift": [dict(feature="x", psi=None, alert=None), *analysis(1, 3)["drift"]]}
        self.assertTrue(drift_gate(mixed))

    def test_gate_detects_regression(self):
        records = [
            dict(task="regression", algorithm=s, validation={"mae": v})
            for s, v in (("Persistence", 10), ("Ridge", 9))
        ]
        c = gates(records, {"regression": "Ridge"}, {"regression": 7.5})
        self.assertTrue(c["regression_baseline"])
        self.assertFalse(c["regression_previous"])

    def test_rejected_or_corrupt_release_preserves_active(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = fixture_release(root)
            broken = root / "challenger"
            broken.mkdir()
            with self.assertRaises(ValueError):
                promote(root, broken, {"checks": {"gate": False}})
            self.assertEqual(accepted(root)[0], old)
            dump(old / "models.json", {})
            with self.assertRaisesRegex(ValueError, "checksum"):
                accepted(root)
