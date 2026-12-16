"""Negative tests for the local-only SlippWii peer. Build it with build_mac.sh first."""

import json
import subprocess
import tempfile
from pathlib import Path

PEER = Path(__file__).resolve().parents[2] / "build/mac/slippwii-peer"


def check(host, uid):
    with tempfile.TemporaryDirectory() as tmp:
        card = Path(tmp)
        (card / "test-user.json").write_text(
            json.dumps(
                {
                    "uid": uid,
                    "playKey": "dummy-2",
                    "connectCode": "LAB#002",
                    "displayName": "SlippWii",
                    "latestVersion": "3.7.0",
                }
            )
        )
        (card / "config.ini").write_text(
            f"mm_url=ws://{host}:43100/v1/queue\nlocal_port=41102\n"
            "user_path=/slippwii/test-user.json\nboot_quiet_s=0\nstun_hosts=\n"
        )
        result = subprocess.run(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                "(version 1)(allow default)(deny network-outbound)",
                PEER,
                card,
                "ranked",
            ],
            capture_output=True,
            timeout=5,
            check=False,
        )
        if (
            result.returncode != 1
            or b"lab: refused unexpected" not in result.stdout
            or b"find opponent" in result.stdout
        ):
            raise AssertionError("Invalid fixture was not rejected before matchmaking")


def test_wrong_account():
    check("127.0.0.1", "unexpected")


def test_wrong_server():
    check("192.0.2.1", "local-test-uid-p2")


if __name__ == "__main__":
    test_wrong_account()
    test_wrong_server()
    print("Wrong account and nonlocal server refused before search")
