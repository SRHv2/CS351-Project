"""Local historical dashboard served by the standard library, using the accepted bundle."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlsplit
from src.config import ROOT
from scripts.export_replay import snapshot
from src.service import Service


def handler(grid):
    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body, mime="application/json"):
            raw = body if isinstance(body, bytes) else json.dumps(body, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            route = urlsplit(self.path).path
            if route == "/":
                return self.send(200, (ROOT / "dashboard/replay.html").read_bytes(), "text/html; charset=utf-8")
            if route == "/snapshot":
                return self.send(200, snapshot(grid))
            return self.send(404, {"detail": "Unknown route"})

        def do_POST(self):
            if self.path != "/schedule":
                return self.send(404, {"detail": "Unknown route"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    return self.send(413, {"detail": "Expected a small JSON workload"})
                params = json.loads(self.rfile.read(size))
                if not isinstance(params, dict) or set(params) != {
                    "energy_kwh",
                    "power_kw",
                    "earliest",
                    "deadline",
                }:
                    raise ValueError("Expected energy, power, start and deadline")
                return self.send(200, grid.recommend(**params))
            except (ValueError, TypeError, OverflowError) as exc:
                return self.send(422, {"detail": str(exc)})

    return Handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(Service()))
    print(f"Historical replay dashboard: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
