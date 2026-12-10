"""Run portable unittest cases (also collected by pytest) and persist measured evidence."""

from datetime import datetime, timezone
import unittest
from src.config import ROOT
from src.registry import atomic_json

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    atomic_json(
        ROOT / "reports/tests.json",
        dict(
            runner="unittest",
            timestamp=datetime.now(timezone.utc).isoformat(),
            run=result.testsRun,
            passed=result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
            failed=len(result.failures),
            errors=len(result.errors),
            skipped=len(result.skipped),
            skip_reasons=sorted({reason for _, reason in result.skipped}),
            state="passed with skips"
            if result.wasSuccessful() and result.skipped
            else "passed"
            if result.wasSuccessful()
            else "failed",
        ),
    )
    raise SystemExit(0 if result.wasSuccessful() else 1)
