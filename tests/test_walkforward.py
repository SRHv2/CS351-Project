import unittest
from datetime import datetime, timezone

import numpy as np

from src.walkforward import _schedule_regret, _season_mask


def _epoch(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


class SeasonMask(unittest.TestCase):
    def test_winter_summer_overall(self):
        times = [_epoch(2026, 1, 15), _epoch(2026, 7, 15), _epoch(2026, 4, 15), _epoch(2026, 12, 1)]
        masks = _season_mask(times)
        self.assertEqual(masks["winter"].tolist(), [True, False, False, True])
        self.assertEqual(masks["summer"].tolist(), [False, True, False, False])
        self.assertTrue(masks["overall"].all())


class ScheduleRegret(unittest.TestCase):
    def test_regret_and_savings_against_known_profile(self):
        # Cheapest hours are in the middle; starting immediately (hour 0) is expensive.
        actual = np.array([100.0] * 3 + [10.0] * 3 + [100.0] * 18)
        rows = _schedule_regret(actual, actual, power=1.0)  # perfect forecast
        row = next(r for r in rows if r["duration_h"] == 3 and r["window_h"] == 24)
        self.assertAlmostEqual(row["oracle_g"], 30.0)  # hours 3..5 = 10+10+10
        self.assertAlmostEqual(row["chosen_g"], 30.0)  # perfect forecast finds the oracle
        self.assertAlmostEqual(row["regret_g"], 0.0)
        self.assertAlmostEqual(row["immediate_g"], 300.0)  # hours 0,1,2 = 100+100+100
        self.assertAlmostEqual(row["savings_g"], 270.0)  # 300 - 30

    def test_bad_forecast_has_regret(self):
        actual = np.array([10.0] + [100.0] * 23)  # truly cheapest is hour 0
        forecast = np.array([100.0] + [10.0] * 23)  # model wrongly thinks later is cheaper
        row = next(r for r in _schedule_regret(forecast, actual, power=1.0) if r["duration_h"] == 2 and r["window_h"] == 7)
        self.assertGreater(row["regret_g"], 0.0)  # it picked a worse-than-oracle window


if __name__ == "__main__":
    unittest.main()
