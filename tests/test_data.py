import unittest
from urllib.error import HTTPError, URLError
import numpy as np
from src.config import FIELDS, TEST, VALID
from src.data import hourly_grid, invalid_value, numeric, validate_columns
from src.estimators import scaler, transform
from src.features import features, samples
from tests.fixtures import observations


class DataChecks(unittest.TestCase):
    def test_only_transient_download_errors_retry(self):
        from src.data import is_transient_download_error

        for status, retry in ((401, False), (404, False), (429, True), (503, True)):
            self.assertEqual(
                is_transient_download_error(HTTPError("https://example.test", status, "", {}, None)), retry
            )
        self.assertTrue(is_transient_download_error(URLError(TimeoutError())))
        self.assertFalse(is_transient_download_error(ValueError("Missing columns")))

    def test_schema(self):
        validate_columns(["DATETIME", *FIELDS])
        with self.assertRaises(ValueError):
            validate_columns(["DATETIME", "GAS"])

    def test_missing_and_nonfinite(self):
        for s in ("", "bad", "inf", "NaN"):
            self.assertTrue(np.isnan(numeric(s)))

    def test_signed_measurement(self):
        a = np.array([-15.0])
        self.assertFalse(invalid_value("IMPORTS_perc", a)[0])
        self.assertFalse(invalid_value("STORAGE", a)[0])
        self.assertTrue(invalid_value("GAS", a)[0])

    def test_pairs_sorted_and_averaged(self):
        t = np.array([1800, 0, 3600])
        _, a, q = hourly_grid(t, np.array([[20], [10], [99]]), 0, 7200)
        self.assertEqual(a[0, 0], 15)
        self.assertTrue(np.isnan(a[1, 0]))
        self.assertEqual(q["missing_half_hours"], 1)

    def test_ambiguous_duplicate_hour_quarantined(self):
        _, a, q = hourly_grid(np.array([0, 0, 1800]), np.ones((3, 1)), 0, 3600)
        self.assertTrue(np.isnan(a[0, 0]))
        self.assertEqual(q["duplicate_excess"], 1)

    def test_irregular_timestamp_quarantined(self):
        _, a, q = hourly_grid(np.array([0, 1800, 1900]), np.ones((3, 1)), 0, 3600)
        self.assertTrue(np.isnan(a[0, 0]))
        self.assertEqual(q["off_grid_rows"], 1)

    def test_scaler_is_frozen(self):
        train = np.array([[120.0, 1.0], [240.0, 1.0]])
        fitted = scaler(train)
        np.testing.assert_allclose(transform(np.array([[240.0, 1.0], [300.0, 1.0]]), fitted), [[1, 0], [2, 0]])
        self.assertEqual(fitted["mean"], [180, 1])

    def test_future_mutation_preserves_origin(self):
        h, a = observations()
        o, i, x = features(h, a)
        change = a.copy()
        change[i[5] :] += 1000
        y = features(h, change)[2]
        np.testing.assert_array_equal(y[:6], x[:6])
        self.assertNotEqual(y[6, 0], x[6, 0])
        self.assertEqual(x[5, 0], a[i[5] - 1, 0])
        self.assertEqual(o[5], h[i[5]])

    def test_gap_propagates(self):
        h, a = observations()
        a[200, 0] = np.nan
        _, i, x = features(h, a)
        self.assertFalse(np.isfinite(x[i == 201]).all())
        with self.assertRaises(ValueError):
            features(h[::2], a[::2])

    def test_partition_purging(self):
        h, a = observations(5100)
        h = h - h[0] + VALID - 170 * 3600
        ds = samples(h, a, 24, stride=6)
        self.assertTrue((ds["validation"][3] + 86400 <= TEST).all())
        self.assertTrue((ds["test"][3] >= TEST).all())
        self.assertGreater(len(ds["test"][3]), 0)
        for x, y, day, origin in ds.values():
            self.assertEqual(y.shape[1], 24)
            self.assertEqual(day.shape, y.shape)
            self.assertTrue((origin % 21600 == 0).all())
