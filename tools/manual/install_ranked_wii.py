"""Install the production experimental app and an existing Launcher account on SD."""

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/sweep"))
import package_wii_lab as lab_package

BUILD = ROOT / "build/wii-lab/production"
APP = Path("apps/SlippWii-Ranked")


def package():
    lab_package.BUILD = BUILD
    files = {
        name.replace("slipplab/", "slipprnk/", 1): data
        for name, data in lab_package.assets().items()
    }
    dol = (BUILD / "boot.dol").read_bytes()
    for entry in re.finditer(b"PK\x03\x04", dol):
        end = dol.find(b"PK\x05\x06", entry.start())
        with zipfile.ZipFile(io.BytesIO(dol[entry.start() : end + 22])) as embedded:
            if "kernel.bin" in embedded.namelist():
                kernel = embedded.read("kernel.bin")
                break
    else:
        raise ValueError("Missing embedded kernel")
    for marker in (
        b"wss://matchmaking.slippi.gg/v1/queue",
        b"internal.slippi.gg",
        b"storage.googleapis.com",
        b"/slipprnk/user.json",
        (BUILD / "iso-md5.txt").read_text().strip().encode(),
        (BUILD / "g_online_boot.bin").read_bytes(),
    ):
        if marker not in kernel:
            raise ValueError("Production build verification failed")
    if any(
        marker in kernel for marker in (b"dummy-2", b"ranked-lab.local", b"ws://192.")
    ):
        raise ValueError("Private Lab configuration present")
    release = ROOT / "release/apps/SlippWii"
    meta = ET.parse(release / "meta.xml")
    meta.find("name").text = "SlippWii Ranked"
    meta.find("short_description").text = "Experimental production Ranked client"
    meta.find(
        "long_description"
    ).text = "Wired Wii production matchmaking. Select the verified Melee image."
    files[str(APP / "meta.xml")] = ET.tostring(
        meta.getroot(), encoding="utf-8", xml_declaration=True
    )
    files[str(APP / "boot.dol")] = dol
    files[str(APP / "icon.png")] = (release / "icon.png").read_bytes()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", type=Path)
    parser.add_argument("account", type=Path)
    args = parser.parse_args()
    if not args.card.is_mount() or not (args.card / "apps").is_dir():
        raise SystemExit("Expected a mounted Wii SD card")
    if (args.card / APP).exists() or (args.card / "slipprnk").exists():
        raise SystemExit("Ranked installation already exists")
    with (args.card / "games/Melee/game.iso").open("rb") as image:
        if (
            hashlib.file_digest(image, "md5").hexdigest()
            != (BUILD / "iso-md5.txt").read_text().strip()
        ):
            raise SystemExit("The SD card Melee image does not match this build")
    files = package()
    # Read only in memory and copy directly to the mounted card.
    info = args.account.read_bytes()
    try:
        account = json.loads(info)
        if not all(
            isinstance(account.get(k), str) and account[k]
            for k in ("uid", "playKey", "connectCode", "displayName")
        ):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise SystemExit("Launcher account file is invalid") from None
    files["slipprnk/user.json"] = info
    for name, payload in files.items():
        target = args.card / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as dest:
            dest.write(payload)
            dest.flush()
            os.fsync(dest.fileno())
    if any((args.card / name).read_bytes() != data for name, data in files.items()):
        raise SystemExit("SD readback failed")
    subprocess.run(["sync"], check=True)
    print(f"Verified {len(files)} files for SlippWii Ranked")


if __name__ == "__main__":
    main()
