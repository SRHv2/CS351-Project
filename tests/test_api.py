from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from src.config import iso
from src.features import NAMES
from src.service import stamp
from tests.fixtures import fixture_release


@unittest.skipUnless(find_spec("fastapi") and find_spec("httpx"), "Requires FastAPI and httpx")
class FastApiChecks(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from api.main import create_app

        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = Path(self.root.name)
        fixture_release(self.path)
        self.client = self.enterContext(TestClient(create_app(self.path)))

    def test_routes_and_json(self):
        for path in (
            "/health",
            "/models",
            "/grid/current",
            "/grid/history",
            "/forecast",
            "/metrics",
            "/analytics/clusters",
            "/analytics/associations",
            "/analytics/pca",
            "/monitoring",
            "/recommend/analogs",
            "/docs",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        r = self.client.post("/predict/classification", json={})
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(sum(r.json()["probabilities"].values()), 1)
        self.assertEqual(self.client.post("/predict/regression", json={"features": {"hour": 1}}).status_code, 422)
        self.assertIn("/recommend/schedule", self.client.get("/openapi.json").json()["paths"])
        f = self.client.get("/forecast").json()
        t = stamp(f["origin"])
        self.assertEqual([stamp(row["start"]) for row in f["intervals"]], list(range(t, t + 86400, 3600)))
        self.assertEqual(f["observations_through"], f["origin"])
        features = self.client.app.state.grid.replay(None)[1][0].tolist()
        r = self.client.post("/predict/regression", json={"features": dict(zip(NAMES, features, strict=True))})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["version"], self.client.get("/health").json()["version"])

    def test_live_outage_and_separate_provider(self):
        with patch("src.live.recent_observations", side_effect=OSError("offline")):
            r = self.client.get("/forecast", params={"mode": "live"}).json()
        self.assertEqual(r["source"], "Historical replay")
        self.assertIn("unavailable", r["fallback_reason"])
        with patch("src.live.get_json", return_value={"data": [{"intensity": {"forecast": 80}}]}):
            provider = self.client.get("/grid/official", params={"kind": "forecast"})
        self.assertEqual(provider.status_code, 200)
        self.assertEqual(provider.json()["source"], "Official national provider forecast")

    def test_schedule_roundtrip(self):
        t = stamp(self.client.get("/forecast").json()["origin"])
        body = dict(energy_kwh=12, power_kw=4, earliest=iso(t), deadline=iso(t + 86400))
        request = self.client.post("/recommend/schedule", json=body)
        self.assertEqual(request.status_code, 200)
        self.assertEqual(request.json()["duration_hours"], 3)
        fractional = self.client.post("/recommend/schedule", json={**body, "energy_kwh": 3, "power_kw": 2})
        self.assertEqual(fractional.json()["duration_hours"], 1.5)
        self.assertEqual(self.client.post("/recommend/schedule", json={**body, "power_kw": 0}).status_code, 422)
        self.assertEqual(
            self.client.post("/recommend/schedule", json={**body, "deadline": iso(t + 3600)}).status_code, 422
        )

    def test_batch_errors(self):
        t = self.client.get("/forecast").json()["origin"]
        for content, code in [(("origin\n" + t).encode(), 200), (b"bad", 422), (b"x" * 1000001, 413)]:
            r = self.client.post("/predict/batch", files={"file": ("input.csv", content, "text/csv")})
            self.assertEqual(r.status_code, code)

    def test_missing_model(self):
        from fastapi.testclient import TestClient
        from api.main import create_app

        with TestClient(create_app(self.path / "empty")) as client:
            self.assertEqual(client.get("/health").status_code, 503)
