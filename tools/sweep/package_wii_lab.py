"""Build an isolated Homebrew Channel folder from the local Mac installation."""

import hashlib
import io
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import mac_lobby as lab
from wii_lobby import BUILD, private

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import make_release
import slippi_files as sf


def cache(src, dest, sha):
    data = src.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise SystemExit(f"Unexpected Slippi file {src.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)


def assets():
    src = lab.APP / "Contents/Resources/Sys"
    dest = sf.CACHE / "next"
    cache(src / sf.NEXT_CODESET[0], dest / "GALE01r2.ini", sf.NEXT_CODESET[1])
    for name, sha in sf.NEXT_GAME_FILES.items():
        cache(src / "GameFiles/GALE01" / name, dest / "GameFiles" / name, sha)
    files = sf.release_files(sf.open_disc(lab.ISO), "1.8.4", True)
    # Install only in the private lab codeset. Recompute the loader's CRC stamp.
    old = files["slippwii/netplay.gct"]
    code = (BUILD / "canvas.bin").read_bytes()
    if (
        len(code) != 92
        or code[:4] != bytes.fromhex("838dc2dc")
        or not old.endswith(sf.GCT_FOOTER)
    ):
        raise SystemExit("Unexpected canvas hook or codeset")
    hook = struct.pack(">II", 0xC23A5B20, (len(code) + 4) // 8) + code + bytes(4)
    new = old[:-8] + hook + sf.GCT_FOOTER
    if len(new) >= 65536 or old.count(hook[:4]):
        raise SystemExit("Lab hook conflict or size limit")

    def stamp(name, data):
        return f"copy {name} {len(data)} {zlib.crc32(data):08x}".encode()

    manifest = "slippwii/patches/manifest.txt"

    def replace_copy(name, data):
        key = "slippwii/" + name
        before = stamp(name, files[key])
        if files[manifest].count(before) != 1:
            raise SystemExit(f"Unexpected manifest for {name}")
        files[manifest] = files[manifest].replace(before, stamp(name, data))
        files[key] = data

    replace_copy("netplay.gct", new)
    # Only the lab package changes. Never mutate the pinned cache or Dolphin.
    setup = files["slippwii/files/GameSetup.dat"]
    patch = (BUILD / "counterpick.bin").read_bytes()
    if (
        hashlib.sha256(setup).hexdigest()
        != "7b3869a1f3097f6cce5a740f289a0278f5fdb5c55f199eab1df703d5266faa07"
        or len(patch) != 0x48
        or patch[56:60] != setup[0x66EC:0x66F0]
        or hashlib.sha256(patch).hexdigest()
        != "c64d3a892317894400344167551bdfe7abf06f67e27919142f104ac14394245f"
    ):
        raise SystemExit("Unexpected counterpick code or GameSetup revision")
    replace_copy("files/GameSetup.dat", setup[:0x66B4] + patch + setup[0x66FC:])
    return {
        name.replace("slippwii/", "slipplab/", 1): data for name, data in files.items()
    }


def main():
    files = assets()
    host = private((BUILD / "mac-ip.txt").read_text().strip())
    dol = (BUILD / "boot.dol").read_bytes()
    # The loader contains several ZIPs. Verify the kernel actually shipped in it.
    for entry in re.finditer(b"PK\x03\x04", dol):
        end = dol.find(b"PK\x05\x06", entry.start())
        with zipfile.ZipFile(io.BytesIO(dol[entry.start() : end + 22])) as embedded:
            if "kernel.bin" in embedded.namelist():
                kernel = embedded.read("kernel.bin")
                break
    else:
        raise SystemExit("Missing embedded kernel")
    if (BUILD / "g_online_boot.bin").read_bytes() not in kernel:
        raise SystemExit("Unexpected boot codes")
    for binary in (dol, kernel):
        if (
            b"/slippwii" in binary
            or b"slippwii/" in binary
            or b"/slipplab_nincfg.bin" not in binary
        ):
            raise SystemExit("Lab file paths are not isolated")
    for marker in [
        f"ws://{host}:43180/v1/queue",
        f"log_host={host}:51450",
        "local-test-uid-p2",
        "/slipplab/",
    ]:
        if marker.encode() not in kernel:
            raise SystemExit(f"Missing lab marker {marker}")
    app = ROOT / "release/apps/SlippWii"
    meta = ET.parse(app / "meta.xml")
    meta.find("name").text = "SlippWii Lab"
    meta.find("short_description").text = "Private LAN test with a dummy account"
    meta.find(
        "long_description"
    ).text = f"Private set test with the Mac at {host}. Wired LAN only. No public matchmaking or rating."
    prefix = "apps/SlippWii-Lab/"
    files[prefix + "meta.xml"] = ET.tostring(
        meta.getroot(), encoding="utf-8", xml_declaration=True
    )
    files[prefix + "icon.png"] = (app / "icon.png").read_bytes()
    files[prefix + "boot.dol"] = dol
    files["slipplab/user.json"] = json.dumps(
        dict(lab.accounts[1], displayName="SlippWii Lab")
    ).encode()
    files["slipplab/LICENSE.txt"] = (ROOT / "LICENSE").read_bytes()
    files["slipplab/NOTICE.txt"] = make_release.NOTICE_NEXT.format(
        version="1.8.4 Lab", source=sf.NEXT_COMMIT[:10]
    ).encode()
    sd = BUILD / "sd"
    archive = BUILD / "SlippWii-Lab.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            dest = sd / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            z.writestr(name, data)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None and set(z.namelist()) == set(files)
        assert all(z.read(name) == (sd / name).read_bytes() for name in files)
    print(archive, len(files), "files verified", host)


if __name__ == "__main__":
    main()
