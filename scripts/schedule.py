"""Run the real scheduler locally with no web server or external API."""

import argparse
import json
from src.config import iso
from src.service import Service, stamp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--energy", type=float, default=12, help="Required energy in kWh")
    parser.add_argument("--power", type=float, default=4, help="Constant power in kW")
    parser.add_argument("--from-hour", type=int, default=0, help="Earliest UTC hour offset from forecast origin")
    parser.add_argument("--until-hour", type=int, default=24, help="Completion deadline in hours after origin")
    parser.add_argument("--max-duration", type=float)
    parser.add_argument("--origin", help="Optional UTC hour in the held-out period")
    args = parser.parse_args()
    svc = Service()
    try:
        t = stamp(svc.forecast(origin=args.origin)["origin"])
        r = svc.recommend(
            args.energy,
            args.power,
            iso(t + 3600 * args.from_hour),
            iso(t + 3600 * args.until_hour),
            args.max_duration,
            origin=iso(t),
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
