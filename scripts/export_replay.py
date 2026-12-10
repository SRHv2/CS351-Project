"""Build one self-contained browser file from the accepted model's real forecast."""

from pathlib import Path
import json
import numpy as np
from src.config import ROOT
from src.service import Service


def snapshot(grid):
    fc = grid.forecast()
    return dict(
        forecast=fc,
        current=grid.current(),
        history=grid.history(168, fc["origin"]),
        models=grid.manifest["selected"],
        metrics=grid.metrics["scheduling"],
        version=grid.manifest["version"],
        performance=[
            dict(task=r["task"], name=r["algorithm"], metrics=r["test"])
            for r in grid.metrics["experiments"]
            if r["algorithm"] == grid.manifest["selected"][r["task"]]
        ],
    )


def export():
    grid = Service()
    record = snapshot(grid)
    values = [r["intensity"] for r in record["forecast"]["intervals"]]
    record["cumulative_unit_emissions"] = np.r_[0, np.cumsum(values)].tolist()
    html = (ROOT / "dashboard/replay.html").read_text(encoding="utf8")
    data = json.dumps(record, ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
    adapter = (ROOT / "dashboard/local_replay.js").read_text(encoding="utf8")
    html = html.replace(
        "<script>",
        '<script id="archived-data" type="application/json">' + data + "</script>\n<script>\n" + adapter + "\n",
        1,
    )
    path = Path(ROOT / "GridShift_Replay.html")
    path.write_text(html, encoding="utf8")
    return path


if __name__ == "__main__":
    print(export())
