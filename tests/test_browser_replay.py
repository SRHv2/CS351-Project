from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest
from src.config import ROOT
from src.recommendation import schedule


@unittest.skipUnless(shutil.which("node"), "Node.js is required to compare the browser calculator with Python")
class BrowserArithmeticChecks(unittest.TestCase):
    def test_archived_browser_schedules_match_python(self):
        # Synthetic test-only intensities. Check all hourly, quarter-hour and half-hour durations.
        values = [float((i * 13 + 19) % 47) for i in range(24)]
        prefix = [0.0]
        for value in values:
            prefix.append(prefix[-1] + value)
        snapshot = {"forecast": {"origin": "1970-01-01T00:00:00Z"}, "cumulative_unit_emissions": prefix}
        cases = []
        for d in [0.25, 0.5, 1, 1.5, 2.25, 3, 5, 7.5, 12, 23.5, 24]:
            for first in [0, 1, 4]:
                if first + d > 24:
                    continue
                from src.config import iso

                cases.append(
                    dict(energy_kwh=d * 2.4, power_kw=2.4, earliest=iso(first * 3600), deadline=iso(86400))
                )
        source = (ROOT / "dashboard/local_replay.js").read_text(encoding="utf8")
        runner = (
            source
            + "\nconst [record, cases]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));\nconsole.log(JSON.stringify(cases.map(c=>archiveSchedule(record,c))));"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "compare.cjs"
            path.write_text(runner, encoding="utf8")
            result = subprocess.run(
                [shutil.which("node"), str(path)],
                input=json.dumps([snapshot, cases]),
                text=True,
                capture_output=True,
                check=True,
                timeout=20,
            )
        from src.service import stamp

        results = json.loads(result.stdout)
        self.assertEqual(len(results), len(cases))
        for settings, actual in zip(cases, results, strict=True):
            ref = schedule(
                values, 0, settings["energy_kwh"], settings["power_kw"], stamp(settings["earliest"]), 86400
            )
            self.assertEqual(actual["recommended"]["offset"], ref["recommended"]["offset"])
            self.assertAlmostEqual(actual["savings_g"], ref["savings_g"])
            self.assertAlmostEqual(actual["recommended"]["emissions_g"], ref["recommended"]["emissions_g"])
