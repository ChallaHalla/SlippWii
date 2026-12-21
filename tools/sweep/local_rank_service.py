"""Loopback profile API for checking Slippi Dolphin's ranked UI with dummy users.

Run with: python tools/sweep/local_rank_service.py [--port 8765] [--delay 0.75]
It implements the user-info route requested by Dolphin's Rust rank fetcher. It
never accepts or logs a play key and binds only to 127.0.0.1.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import time
from urllib.parse import urlsplit


class Handler(BaseHTTPRequestHandler):
    delay = 0.75

    def do_GET(self):
        route = urlsplit(self.path).path
        parts = route.strip("/").split("/")
        if len(parts) != 2 or parts[0] != "user" or not parts[1].startswith("local-test-"):
            self.send_error(404)
            return
        uid = parts[1]
        if uid.endswith("-p1"):
            display_name, connect_code = "Lab P1", "LAB#001"
        elif uid.endswith("-p2"):
            display_name, connect_code = "Lab P2", "LAB#002"
        else:
            display_name, connect_code = "Local Rank Test", "LOCAL#001"
        time.sleep(self.delay)
        body = json.dumps({
            "uid": uid,
            "displayName": display_name,
            "connectCode": connect_code,
            "latestVersion": "3.7.0",
            "chatMessages": ["gg"] * 16,
            "rank": {
                "ratingOrdinal": 1660.0,
                "ratingUpdateCount": 20,
                "dailyGlobalPlacement": 0,
                "dailyRegionalPlacement": 0,
            },
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        print(f"served rank fixture for {uid} ({len(body)} bytes)", flush=True)

    def log_message(self, fmt, *args):
        # Avoid printing request headers, which may carry identity data.
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--delay", type=float, default=0.75,
                        help="hold the response this long so the pending UI is observable")
    args = parser.parse_args()
    Handler.delay = max(0, args.delay)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"local rank fixture listening at http://127.0.0.1:{args.port}/user/<local-test-uid>", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
