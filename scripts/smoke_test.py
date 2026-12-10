import json
from src.service import Service, stamp
from src.config import iso


def main():
    grid = Service()
    f = grid.forecast()
    t = stamp(f["origin"])
    assert len(f["intervals"]) == 24
    assert all(stamp(v["start"]) == t + i * 3600 for i, v in enumerate(f["intervals"]))
    r = grid.recommend(12, 4, iso(t), iso(t + 86400))
    assert r["duration_hours"] == 3 and r["savings_g"] >= 0
    assert grid.prediction()["category"] in ("low", "medium", "high")
    assert len(grid.analogs()) == 5
    print(
        json.dumps(
            {"version": grid.manifest["version"], "forecast_origin": f["origin"], "recommendation": r}, indent=2
        )
    )


if __name__ == "__main__":
    main()
