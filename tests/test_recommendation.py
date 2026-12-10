import unittest
import numpy as np
from src.recommendation import backtest, schedule


class ScheduleChecks(unittest.TestCase):
    def test_fractional_last_hour(self):
        f = [120, 10, 20] + [500] * 21
        r = schedule(f, 0, 3.0, 2.0, 0, 86400)
        self.assertEqual(r["recommended"]["offset"], 1)
        self.assertEqual(r["recommended"]["emissions_g"], 40)
        self.assertEqual(r["earliest_feasible"]["emissions_g"], 250)
        self.assertEqual(r["duration_hours"], 1.5)
        self.assertIn("02:30:00", r["recommended"]["completion"])

    def test_max_duration_and_invalid(self):
        for e, p, a, b, cap in [
            (5, 0, 0, 86400, None),
            (5, 1, 0, 3600, None),
            (5, 1, 0, 86400, 4),
            (1, 1, 30, 3600, None),
            (1, 1, 0, 90000, None),
            (np.nan, 1, 0, 3600, None),
        ]:
            with self.subTest(inputs=(e, p, a, b, cap)), self.assertRaises(ValueError):
                schedule([5] * 24, 0, e, p, a, b, cap)

    def test_tiebreak_zero_emissions(self):
        r = schedule([0] * 24, 0, 1, 1, 3600, 86400)
        self.assertEqual(r["recommended"]["offset"], 1)
        self.assertIsNone(r["savings_percent"])
        self.assertEqual(r["feasible_count"], 23)

    def test_full_horizon(self):
        self.assertEqual(schedule([5] * 24, 0, 48, 2, 0, 86400)["feasible_count"], 1)

    def test_realized_loss_and_oracle(self):
        predicted = np.arange(24.0)[::-1]
        observed = np.arange(24.0)
        r, m = backtest(predicted[None, :], observed[None, :], [0])
        self.assertEqual(m["worse"], 1)
        self.assertLess(r[0]["savings_g"], 0)
        self.assertGreaterEqual(r[0]["regret_g"], 0)
