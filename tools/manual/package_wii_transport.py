"""Prepare only a new Homebrew Channel app for a card with Lab assets installed."""

import io
import ipaddress
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build/wii-lab/transport"
APP = ROOT / "release/apps/SlippWii"


def main():
    host = ipaddress.IPv4Address((BUILD / "mac-ip.txt").read_text().strip())
    if not host.is_private:
        raise SystemExit("Expected LAN log destination")
    dol = (BUILD / "boot.dol").read_bytes()
    elf = (BUILD / "kernel.elf").read_bytes()
    for name in (b"so_ws_open", b"so_tls_open", b"so_ws_close"):
        if name + b"\0" not in elf:
            raise SystemExit("Missing transport symbol")
    if b"so_ws_send_text\0" in elf:
        raise SystemExit("WebSocket text sender present")
    for entry in re.finditer(b"PK\x03\x04", dol):
        end = dol.find(b"PK\x05\x06", entry.start())
        with zipfile.ZipFile(io.BytesIO(dol[entry.start() : end + 22])) as z:
            if "kernel.bin" in z.namelist():
                kernel = z.read("kernel.bin")
                break
    else:
        raise SystemExit("No embedded kernel")
    for marker in (
        b"transport: result",
        b"PASS TLS and HTTP 101",
        b"matchmaking.slippi.gg",
        b"/v1/queue",
        f"log_host={host}:51450".encode(),
        (BUILD / "g_online_boot.bin").read_bytes(),
    ):
        if not marker or marker not in kernel:
            raise SystemExit("Wrong embedded kernel")
    for binary in (kernel, dol):
        if (
            b"/slippwii" in binary
            or b"slippwii/" in binary
            or b"/slipplab_nincfg.bin" not in binary
        ):
            raise SystemExit("Unexpected storage path")
    if b"Transport check only" not in dol:
        raise SystemExit("Missing test loader")
    meta = ET.parse(APP / "meta.xml")
    meta.find("name").text = "SlippWii Transport"
    meta.find("short_description").text = "One connection check. No matchmaking."
    meta.find(
        "long_description"
    ).text = "Use wired LAN. In Melee, select Ranked and start a search to check the Slippi WebSocket. This build cannot enter the queue."
    dest = BUILD / "sd/apps/SlippWii-Transport"
    dest.mkdir(parents=True, exist_ok=True)
    meta.write(dest / "meta.xml", encoding="utf-8", xml_declaration=True)
    (dest / "boot.dol").write_bytes(dol)
    (dest / "icon.png").write_bytes((APP / "icon.png").read_bytes())
    print("Verified transport-only package", dest)


if __name__ == "__main__":
    main()
