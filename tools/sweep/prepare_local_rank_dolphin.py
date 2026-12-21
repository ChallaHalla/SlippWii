"""Create a disposable macOS Dolphin copy whose rank API points to loopback.

This changes no installed files or system trust settings. Start
local_rank_service.py, then run the printed app executable with the returned
User folder (the script writes a dummy user profile there).
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build/local-rank-service"
SOURCE = BUILD / "slippi-rust-extensions"
INSTALLED = Path.home() / "Library/Application Support/Slippi Launcher/netplay/Slippi Dolphin.app"
APP = Path("/tmp/Slippi-Dolphin-Local-Rank.app")
USER = BUILD / "User"
HOME = BUILD / "home"
PORT = 8765
ISO = Path.home() / "ISOs/Super Smash Bros. Melee (v1.02).iso"


def main():
    if not SOURCE.exists():
        subprocess.run(["git", "clone", "--depth", "1",
                        "https://github.com/project-slippi/slippi-rust-extensions.git", str(SOURCE)], check=True)
    user_lib = SOURCE / "user/src/lib.rs"
    original = 'const USER_API_URL: &\'static str = "https://users-rest-dot-slippi.uc.r.appspot.com/user";'
    replacement = f'const USER_API_URL: &\'static str = "http://127.0.0.1:{PORT}/user";'
    source_text = user_lib.read_text()
    if replacement not in source_text:
        if source_text.count(original) != 1:
            sys.exit("upstream rank URL changed; inspect user/src/lib.rs before patching")
        user_lib.write_text(source_text.replace(original, replacement))
    subprocess.run(["rustup", "target", "add", "x86_64-apple-darwin"], cwd=SOURCE, check=True)
    subprocess.run(["cargo", "build", "--release", "-p", "slippi_rust_extensions",
                    "--target", "x86_64-apple-darwin"], cwd=SOURCE, check=True)
    if APP.exists():
        shutil.rmtree(APP)
    shutil.copytree(INSTALLED, APP, copy_function=shutil.copy)
    dylib = APP / "Contents/Frameworks/libslippi_rust_extensions.dylib"
    built = SOURCE / "target/x86_64-apple-darwin/release/libslippi_rust_extensions.dylib"
    shutil.copy2(built, dylib)
    subprocess.run(["xattr", "-cr", str(APP)], check=True)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(APP)], check=True)
    if USER.exists():
        shutil.rmtree(USER)
    for folder in ("Config", "Slippi", "GameSettings", "GC", "Logs"):
        (USER / folder).mkdir(parents=True, exist_ok=True)
    profile = {
        "uid": "local-test-uid-rank",
        "playKey": "dummy-play-key-rank",
        "displayName": "Local Rank Test",
        "connectCode": "LOCAL#001",
        "latestVersion": "3.7.0",
    }
    (USER / "Slippi/user.json").write_text(json.dumps(profile))
    shared_user = HOME / "Library/Application Support/com.project-slippi.dolphin/Slippi/user.json"
    shared_user.parent.mkdir(parents=True, exist_ok=True)
    shared_user.write_text(json.dumps(profile))
    (USER / "Config/Dolphin.ini").write_text("[Display]\nFullscreen = False\nRenderToMain = True\n[DSP]\nVolume = 0\n")
    print(f"App: {APP}")
    print(f"User folder: {USER}")
    print(f"Profile folder: {shared_user.parent}")
    print("Run this exact command after starting local_rank_service.py:")
    print(f"env HOME='{HOME}' CFFIXED_USER_HOME='{HOME}' /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip \"localhost:*\"))(deny network-inbound)' '{APP}/Contents/MacOS/Slippi Dolphin' -u '{USER}/' -b -e '{ISO}'")


if __name__ == "__main__":
    main()
