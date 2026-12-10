import json
import os
from pathlib import Path
import tempfile

from .config import REGISTRY, dump, sha


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    os.close(fd)
    try:
        dump(Path(tmp), value)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def accepted(root=REGISTRY):
    marker = root / "active.json"
    if not marker.exists():
        raise FileNotFoundError("No accepted release. Run the training pipeline first.")
    version = json.loads(marker.read_text())["version"]
    if Path(version).name != version or version in (".", ".."):
        raise ValueError("Invalid version")
    folder = root / version
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, checksum in manifest["files"].items():
        if sha(folder / name) != checksum:
            raise ValueError(f"Release checksum mismatch: {name}")
    return folder, manifest


def gates(logs, selected, prior=None):
    checks = {}
    for task, winner in selected.items():
        rows = {r["algorithm"]: r["validation"] for r in logs if r["task"] == task}
        if task == "classification":
            score = rows[winner]["macro_f1"]
            checks[task + "_baseline"] = score >= max(rows[k]["macro_f1"] for k in ("Majority", "Last category"))
            if prior:
                checks[task + "_previous"] = score >= prior[task] - 0.02
        else:
            score = rows[winner]["mae"]
            baseline = min(
                rows[k]["mae"]
                for k in (("Persistence", "Previous day") if task == "forecast" else ("Persistence",))
            )
            checks[task + "_baseline"] = score <= baseline
            if prior:
                checks[task + "_previous"] = score <= prior[task] * 1.05
    return checks


def validate_candidate(folder, manifest):
    if not manifest["checks"] or not all(manifest["checks"].values()):
        raise ValueError(f"Candidate rejected: {manifest['checks']}")
    for name, expected in manifest["files"].items():
        if sha(folder / name) != expected:
            raise ValueError(f"Damaged candidate: {name}")


def promote(root, folder, manifest):
    validate_candidate(folder, manifest)
    atomic_json(root / "active.json", {"version": folder.name})
