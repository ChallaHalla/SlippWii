"""Listen for one Wii transport result. Discard unrelated LAN log lines."""

import ipaddress
import re
import socket
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parents[2] / "build/wii-lab/transport"
RESULT = re.compile(
    rb"transport: result (-?\d+) http (\d+) tls (-?\d+) version (\d+) suite (\d+) "
    rb"tcp_ms (\d+) tls_ms (\d+) cancelled (\d+)"
)


def receive(sock, wii):
    while True:
        data, (sender, _) = sock.recvfrom(2048)
        if sender != wii or not data.startswith(b"SLPWII LOGS\n"):
            continue
        for line in data.rstrip(b"\x00").splitlines():
            if dns := re.search(rb"transport: resolve (-?\d+)$", line):
                rc = int(dns[1])
                print(f"Wii DNS result {rc}", flush=True)
                if rc:
                    return False
            if m := RESULT.search(line):
                rc, status, tls, version, suite, tcp_ms, tls_ms, cancelled = map(
                    int, m.groups()
                )
                print(
                    f"Result {rc}, HTTP {status}, BearSSL {tls}, TLS {version:#06x}, suite {suite:#06x}, TCP {tcp_ms} ms, TLS {tls_ms} ms, cancelled {cancelled}",
                    flush=True,
                )
                return (rc, status, tls, version, cancelled) == (0, 101, 0, 0x0303, 0)


if __name__ == "__main__":
    host = ipaddress.IPv4Address((BUILD / "mac-ip.txt").read_text().strip())
    wii = ipaddress.IPv4Address(sys.argv[1])
    if not host.is_private or not wii.is_private or wii == host:
        raise SystemExit("Expected separate LAN addresses")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((str(host), 51450))
        print("Waiting for the Wii transport check", flush=True)
        ok = receive(sock, str(wii))
        print("PASS" if ok else "FAIL", flush=True)
        sys.exit(0 if ok else 1)
