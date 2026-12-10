import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
import numpy as np
from scripts.offline_demo import handler
from src.config import FIELDS, START, TEST, VALID, iso
from src.exploration import association, explore
from src.service import Service, stamp
from tests.fixtures import fixture_release


class HttpReplayChecks(TestCase):
    """Exercise the actual HTTP parser, status line, response bytes and scheduler without a socket."""

    def test_wire_requests(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            fixture_release(root)
            grid = Service(root)

            def exchange(method, path, body=b""):
                wire = (
                    f"{method} {path} HTTP/1.0\r\nHost: localhost\r\nContent-Length: {len(body)}\r\n\r\n".encode()
                    + body
                )
                sock = Mock()
                sock.makefile.return_value = io.BytesIO(wire)
                handler(grid)(sock, ("127.0.0.1", 1000), Mock())
                return b"".join(c.args[0] for c in sock.sendall.call_args_list).split(b"\r\n\r\n", 1)

            status, page = exchange("GET", "/")
            self.assertIn(b"200 OK", status)
            self.assertIn(b"Schedule a workload", page)
            origin = grid.forecast()["origin"]
            body = dict(energy_kwh=12, power_kw=4, earliest=origin, deadline=iso(stamp(origin) + 86400))
            status, result = exchange("POST", "/schedule", json.dumps(body).encode())
            self.assertIn(b"200 OK", status)
            self.assertEqual(json.loads(result)["duration_hours"], 3)
            self.assertIn(b"422", exchange("POST", "/schedule", b"{}")[0])
            self.assertIn(b"404", exchange("GET", "/missing")[0])


class ExplorationChecks(TestCase):
    def sample(self):
        rng = np.random.default_rng(351)
        h = np.r_[START + np.arange(240) * 3600, VALID + np.arange(180) * 3600, TEST + np.arange(180) * 3600]
        a = rng.uniform(1, 90, (len(h), len(FIELDS)))
        a[:, 0] = a[:, FIELDS.index("GAS_perc")] * 3
        return h, a

    def test_pca_and_centroids(self):
        h, a = self.sample()
        r = explore(h, a)
        p, c = r["pca"], r["clusters"]
        self.assertAlmostEqual(sum(p["variance"]), 1)
        np.testing.assert_allclose(
            np.array(p["loadings"]) @ np.array(p["loadings"]).T, np.eye(len(p["features"])), atol=1e-8
        )
        self.assertTrue(all(z["train_hours"] > 0 for z in c["profiles"]))
        self.assertEqual(sum(z["hours"] for z in c["profiles"]), len(h))
        self.assertNotIn("CARBON_INTENSITY", p["features"])

    def test_apriori_support_confidence_lift(self):
        h, a = self.sample()
        cuts = np.quantile(a[h < VALID, 0], [1 / 3, 2 / 3])
        result = association(h, a, cuts)
        rule = next(r for r in result["rules"] if r["antecedent"] == "GAS_perc_high")
        gas = a[:, FIELDS.index("GAS_perc")] > result["cuts"]["GAS_perc"][1]
        high = a[:, 0] >= cuts[1]
        for sample, metrics in [(h < VALID, rule), (h >= TEST, rule["holdout"])]:
            support = np.mean((gas & high)[sample])
            self.assertAlmostEqual(metrics["support"], support)
            self.assertAlmostEqual(metrics["confidence"], support / gas[sample].mean())
            self.assertAlmostEqual(metrics["lift"], metrics["confidence"] / high[sample].mean())
