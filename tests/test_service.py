import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import urlopen, Request
from http.server import ThreadingHTTPServer
import numpy as np
from scripts.offline_demo import handler
from src.config import iso
from src.features import NAMES
from src.service import Service, feature_row, stamp
from tests.fixtures import fixture_release


class InferenceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        fixture_release(Path(cls.tmp.name))
        cls.grid = Service(Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_forecast_and_previous_day_alignment(self):
        f = self.grid.forecast()
        t = stamp(f["origin"])
        starts = [stamp(r["start"]) for r in f["intervals"]]
        self.assertEqual(starts, list(range(t, t + 86400, 3600)))
        actual = self.grid.history(24, iso(t))
        np.testing.assert_allclose([r["intensity"] for r in f["intervals"]], [r["intensity"] for r in actual])

    def test_csv_success_and_errors(self):
        t = self.grid.forecast()["origin"]
        self.assertEqual(self.grid.batch(("origin\n" + t).encode())[0], self.grid.prediction(origin=t))
        for blob in (b"energy\n4", b"origin", b"origin\nhello", b"origin\n1,2", b"origin\n\xff", b"x" * 1000001):
            with self.subTest(blob=blob[:12]), self.assertRaises(ValueError):
                self.grid.batch(blob)

    def test_numeric_features(self):
        x = self.grid.replay(None)[1][0]
        payload = dict(zip(NAMES, x.tolist(), strict=True))
        self.assertEqual(self.grid.prediction(raw=payload), self.grid.prediction())
        payload["carbon_lag_1"] = float("inf")
        with self.assertRaises(ValueError):
            feature_row(payload)

    def test_outage_is_labeled(self):
        self.grid.cache.clear()
        with patch("src.live.recent_observations", side_effect=OSError("offline")):
            r = self.grid.forecast("live")
        self.assertEqual(r["source"], "Historical replay")
        self.assertIn("unavailable", r["fallback_reason"])

    def test_stale_history_is_labeled(self):
        self.grid.cache.clear()
        with patch("src.live.recent_observations", return_value=(self.grid.h, self.grid.d)):
            r = self.grid.forecast("live")
        self.assertEqual(r["source"], "Historical replay")
        self.assertIn("stale", r["fallback_reason"])

    def test_fresh_provider_and_missing_optional_mix(self):
        self.grid.cache.clear()
        hours, data = self.grid.h, self.grid.d.copy()
        data[-1, -1] = np.nan
        now = int(hours[-1] + 3600)
        with (
            patch("src.service.time", return_value=now + 180),
            patch("src.live.recent_observations", return_value=(hours, data)),
        ):
            forecast = self.grid.forecast("live")
            current = self.grid.current("live")
            self.assertEqual(forecast["source"], "Live NESO observations")
            self.assertEqual(forecast["observations_through"], iso(now))
            self.assertEqual(forecast["observation_age_hours"], 0.05)
            self.assertIsNone(current["mix"]["STORAGE"])
            json.dumps(current, allow_nan=False)
            with self.assertRaisesRegex(ValueError, "forecast changed"):
                self.grid.recommend(
                    12, 4, iso(now + 3600), iso(now + 86400), mode="live", expected_forecast_origin=iso(now - 3600)
                )
        self.grid.cache.clear()

    def test_analogs_prior_to_target(self):
        origin = stamp(self.grid.forecast()["origin"])
        neighbors = self.grid.analogs()
        self.assertEqual(len(neighbors), 5)
        self.assertTrue(all(stamp(r["origin"]) + 86400 <= origin for r in neighbors))

    def test_offline_http_schedule(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.grid))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            try:
                with urlopen(url, timeout=5) as res:
                    self.assertIn(b"Schedule a workload", res.read())
            except URLError as exc:
                if isinstance(exc.reason, PermissionError) and getattr(exc.reason, "winerror", None) == 10013:
                    self.skipTest(
                        "Windows rejected the loopback client with WinError 10013; wire tests run separately"
                    )
                raise
            t = stamp(self.grid.forecast()["origin"])

            def post(e):
                body = dict(energy_kwh=e, power_kw=4, earliest=iso(t), deadline=iso(t + 86400))
                return urlopen(
                    Request(url + "/schedule", json.dumps(body).encode(), {"Content-Type": "application/json"}),
                    timeout=5,
                )

            with post(12) as res:
                self.assertEqual(json.load(res)["duration_hours"], 3)
            with self.assertRaises(HTTPError) as error:
                post(-2)
            self.assertEqual(error.exception.code, 422)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
