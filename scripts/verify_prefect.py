"""Run the normal Prefect flow twice against an isolated copy of the active release."""

from pathlib import Path
from urllib.error import URLError
import io
import json
import os
import shutil
import tempfile
from unittest.mock import patch


def main():
    from prefect.testing.utilities import prefect_test_harness

    root = Path(__file__).resolve().parents[1]
    existing = Path(os.environ.get("GRIDSHIFT_MODELS", root / "models"))
    pointer = (existing / "active.json").read_bytes()
    original = json.loads(pointer)["version"]
    if Path(original).name != original or original in (".", ".."):
        raise ValueError("Invalid active version")
    cache = root / "data" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="prefect-review-", dir=cache))
    registry = evidence / "models"
    reports = evidence / "reports"
    shutil.copytree(existing / original, registry / original)
    (registry / "active.json").write_bytes(pointer)
    print("Review artifacts:", evidence, flush=True)
    env = {
        "GRIDSHIFT_MODELS": str(registry),
        "GRIDSHIFT_REPORTS": str(reports),
        "EMAIL_USER": "",
        "EMAIL_PASSWORD": "",
        "PREFECT_SERVER_ANALYTICS_ENABLED": "false",
    }

    def recorded_status():
        value = json.loads((reports / "workflow.json").read_text(encoding="utf8"))
        assert value["flow_run_id"]
        return value

    with patch.dict(os.environ, env):
        from flows import training_flow as workflow
        from src.config import RAW
        from src.registry import accepted, atomic_json

        with prefect_test_harness():
            accepted(registry)
            version = workflow.training_flow(path=str(RAW))
            success = recorded_status()
            assert success["state"] == "success"
            path, manifest = accepted(registry)
            assert path.name == version != original
            assert all(manifest["checks"].values())
            assert any(name.startswith("figures/") for name in manifest["files"])

            errors = [URLError("temporary"), TimeoutError("temporary"), io.BytesIO(b"bad,header\n1,2\n")]
            bad = evidence / "malformed.csv"
            with (
                patch.object(workflow, "ingest", workflow.ingest.with_options(retry_delay_seconds=0)),
                patch("src.data.urllib.request.urlopen", side_effect=errors) as download,
            ):
                failed = workflow.training_flow(path=str(bad), refresh=True, return_state=True)
            failure = recorded_status()
            assert failed.is_failed() and failure["state"] == "failure"
            assert "Missing columns" in str(failed.result(raise_on_failure=False))
            assert download.call_count == 3
            assert accepted(registry)[0] == path

        assert (existing / "active.json").read_bytes() == pointer
        result = dict(success=success, failure=failure, acquisition_attempts=3, project_pointer_preserved=True)
        atomic_json(evidence / "verification.json", result)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
