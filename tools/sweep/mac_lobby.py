"""Loopback-only Slippi Dolphin integration test for macOS."""

import asyncio
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

HOME = Path.home()
LAB = Path(__file__).resolve().parents[2] / "build/mac"
APP = Path(os.getenv("SLIPPI_DOLPHIN_APP", HOME / "Library/Application Support/Slippi Launcher/netplay/Slippi Dolphin.app"))
ISO = Path(os.getenv("SLIPPWII_ISO", HOME / "ISOs/Super Smash Bros. Melee (v1.02).iso"))
accounts = [
    {
        "uid": f"local-test-uid-p{i}",
        "playKey": f"dummy-{i}",
        "displayName": f"Lab P{i}",
        "connectCode": f"LAB#{i:03}",
        "latestVersion": "3.7.0",
    }
    for i in (1, 2)
]
mode = 0 if "--ranked" in sys.argv else 1
label = "unranked" if mode else "ranked"
mixed = "--wii-client" in sys.argv
if mixed:
    accounts[1]["displayName"] = "SlippWii Lab"


class Match:
    def __init__(self, number=1, *, check_join=False):
        self.check_join = check_join
        self.number = number
        self.players = {}
        self.ready = asyncio.Event()
        self.cancelled = False

    def cancel(self):
        if not self.ready.is_set():
            self.cancelled = True
            self.ready.set()

    async def wait_for_pair(self, ws):
        # A Wii cancellation can close the socket while Dolphin is booting.
        # After pairing, normal clients also close the queue to play over UDP.
        paired = asyncio.create_task(self.ready.wait())
        closed = asyncio.create_task(ws.wait_closed())
        try:
            await asyncio.wait(
                (paired, closed), timeout=30, return_when=asyncio.FIRST_COMPLETED
            )
            self.cancel()
        finally:
            paired.cancel()
            closed.cancel()
            await asyncio.gather(paired, closed, return_exceptions=True)
        return not self.cancelled


def check_ranked_join(msg, seat):
    """Dolphin v3.7.0 loopback fixture only. Never log the request or identity."""
    if set(msg) != {
        "type",
        "user",
        "search",
        "appVersion",
        "port",
        "ipAddressLan",
        "candidates",
        "natType",
    }:
        raise ValueError("join field set")
    user = msg["user"]
    if (
        not isinstance(user, dict)
        or set(user) != {"uid", "playKey", "displayName", "connectCode"}
        or not all(isinstance(v, str) for v in user.values())
    ):
        raise ValueError("identity shape")
    if (
        msg["type"] != "join"
        or msg["search"] != {"mode": 0, "connectCode": []}
        or type(msg["search"]["mode"]) is not int
    ):
        raise ValueError("ranked search")
    if msg["appVersion"] != "3.7.0":
        raise ValueError("client version")
    port = 41101 + seat
    if (
        type(msg["port"]) is not int
        or msg["port"] != port
        or msg["ipAddressLan"] != f"127.0.0.1:{port}"
    ):
        raise ValueError("local endpoint")
    if msg["natType"] != "unknown" or msg["candidates"] != [
        {"ip": "127.0.0.1", "port": port, "type": "host"}
    ]:
        raise ValueError("loopback candidates")


default_match = Match()


async def queue(ws, *, seat=None, endpoints=None, joined=None, match=default_match):
    players, ready = match.players, match.ready
    msg = json.loads(await asyncio.wait_for(ws.recv(), 12))
    if msg.get("type") != "join" or msg["search"]["mode"] != mode:
        print("Unexpected search type or mode", flush=True)
        return
    i = next(
        (
            j
            for j, a in enumerate(accounts)
            if all(
                a[k] == msg["user"].get(k) for k in ("uid", "playKey", "connectCode")
            )
        ),
        None,
    )
    if (
        i is None
        or (seat is not None and seat != i)
        or match.cancelled
        or i in players
        or msg["port"] != 41101 + i
    ):
        print("Rejected unexpected account or port", flush=True)
        return
    if match.check_join:
        check_ranked_join(msg, i)
        print(
            f"P{i + 1} matches the Dolphin 3.7.0 Ranked loopback join fixture.",
            flush=True,
        )
    try:
        await ws.send(
            json.dumps(
                {"type": "joined", "ticketId": f"test-{i}", "token": f"local-{i}"}
            )
        )
    except ConnectionClosed:
        # A search can end while the previous set is saving diagnostics.
        # No seat has been assigned yet, so leave this match open.
        print(f"P{i + 1} left before queue acknowledgement", flush=True)
        return
    print(f"P{i + 1} joined local queue", flush=True)
    players[i] = ws
    if joined is not None:
        joined.set()
    if len(players) == 2:
        ready.set()
    if not await match.wait_for_pair(ws):
        return
    participants = []
    for j, a in enumerate(accounts):
        addr = f"127.0.0.1:{41101 + j}"
        if endpoints:
            addr = endpoints[j]
        participants.append(
            {
                "uid": a["uid"],
                "displayName": a["displayName"],
                "connectCode": a["connectCode"],
                "port": j + 1,
                "ipAddress": addr,
                "ipAddressLan": addr,
                "isLocalPlayer": i == j,
                "isBot": False,
                "chatMessages": ["ggs"] * 16,
            }
        )
    await ws.send(
        json.dumps(
            {
                "type": "match",
                "matchId": f"mode.{label}-lab-{match.number}",
                "isHost": i == 0,
                "players": participants,
                # Ranked validates the final counterpick against this list.
                "stages": [2, 3, 8, 28, 31, 32] if mode == 0 else [3, 8, 28, 31, 32],
            }
        )
    )
    print(f"P{i + 1} sent match", flush=True)
    await ws.wait_closed()


def launch_peer(port, run):
    card = run / "card"
    card.mkdir()
    (card / "test-user.json").write_text(json.dumps(accounts[1]))
    (card / "config.ini").write_text(
        f"mm_url=ws://127.0.0.1:{port}/v1/queue\nlocal_port=41102\n"
        "user_path=/slippwii/test-user.json\nboot_quiet_s=0\nstun_hosts=\nrollback=0\ndelay=2\n"
    )
    profile = '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))'
    with (run / "P2.log").open("w") as log:
        return subprocess.Popen(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                profile,
                LAB / "slippwii-peer",
                card,
                label,
            ],
            cwd=card,
            stdout=log,
            stderr=log,
        )


def launch(i, port, run, *, idle=False):
    if mixed and i == 1:
        return launch_peer(port, run)
    user = run / f"P{i + 1}/User"
    for d in ["Slippi", "Config", "GC", "Logs", "GameSettings"]:
        (user / d).mkdir(parents=True, exist_ok=True)
    (user / "Slippi/user.json").write_text(json.dumps(accounts[i]))
    (user / "Config/Dolphin.ini").write_text(f"""[Core]
EnableCheats = True
CPUThread = False
GFXBackend = OGL
SlippiForceNetplayPort = True
SlippiNetplayPort = {41101 + i}
SlippiForceLanIp = True
SlippiLanIp = 127.0.0.1
SlippiEnableSpectator = False
SlippiSaveReplays = {mixed and mode == 0}
SlippiReplayDir = {run / "replays"}
SlippiReplayMonthFolders = False
SlippiJukeboxEnabled = False
SIDevice0 = 6
SIDevice1 = 0
SIDevice2 = 0
SIDevice3 = 0
[Display]
Fullscreen = False
RenderToMain = True
[DSP]
Volume = 0
[Interface]
ConfirmStop = False
""")
    (user / "Config/Logger.ini").write_text(
        "[Options]\nWriteToFile = True\nVerbosity = 4\n[Logs]\nSLIPPI_ONLINE = True\n"
    )
    bot_name = "idle" if idle else label
    bot = (LAB / f"bots/{bot_name}{i + 1}.gecko.txt").read_text()
    enabled = "".join(
        s.split(" [")[0] + "\n" for s in bot.splitlines() if s.startswith("$")
    )
    (user / "GameSettings/GALE01.ini").write_text(
        "[Gecko]\n" + bot + "\n[Gecko_Enabled]\n" + enabled
    )
    profile = f"""(version 1)(allow default)
    (deny network-outbound)(allow network-outbound (remote ip "localhost:*") (remote unix-socket))
    (deny network-inbound)(allow network-inbound (local ip "localhost:*") (local unix-socket))
    (deny file-read* file-write* (subpath "{HOME}/Library/Application Support/com.project-slippi.dolphin"))
    (deny file-write* (subpath "{APP}"))"""
    home = user.parent / "home"
    shared = home / "Library/Application Support/com.project-slippi.dolphin/Slippi"
    shared.mkdir(parents=True)
    (shared / "user.json").write_text(json.dumps(accounts[i]))
    env = dict(
        os.environ,
        HOME=str(home),
        CFFIXED_USER_HOME=str(home),
        SLIPPI_MM_URL=f"ws://127.0.0.1:{port}/v1/queue",
    )
    with (run / f"P{i + 1}.log").open("w") as log:
        return subprocess.Popen(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                profile,
                str(APP / "Contents/MacOS/Slippi Dolphin"),
                "-u",
                str(user) + "/",
                "-b",
                "-e",
                str(ISO),
            ],
            env=env,
            cwd=user.parent,
            stdout=log,
            stderr=log,
        )


def capture(pid, path):
    win = subprocess.check_output([LAB / "window", str(pid)], text=True).strip()
    if win.isdigit():
        subprocess.run(["screencapture", "-x", "-o", "-l", win, path], check=False)


async def main():
    LAB.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(dir=LAB, prefix="run-"))
    (run / "replays").mkdir()
    print(run, flush=True)
    procs = []
    async with serve(queue, "127.0.0.1", 0) as server:
        try:
            for i in range(2):
                procs.append(launch(i, server.sockets[0].getsockname()[1], run))
                await asyncio.sleep(2)
            print([p.pid for p in procs], flush=True)
            for second in range(50):
                await asyncio.sleep(1)
                if mixed and procs[1].poll() == 0 and procs[0].poll() is None:
                    break
                if any(p.poll() is not None for p in procs):
                    print([p.poll() for p in procs], flush=True)
                    raise SystemExit("Dolphin exited early. Check the local run logs.")
                if "--screenshots" in sys.argv:
                    await asyncio.to_thread(
                        capture, procs[0].pid, run / f"{second:02}.png"
                    )
        finally:
            for p in procs:
                if p.poll() is None:
                    p.terminate()
            for p in procs:
                try:
                    p.wait(4)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()

    verify(run, mode)


def verify_game(run, wii):
    from check_lab_reports import verify_reports
    from lab_result_submission import wii_players

    # slp_compare keeps the last copy of each frame after any rollbacks.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from slp_compare import index

    replays = list((run / "replays").glob("*.slp"))
    if len(replays) != 1:
        raise SystemExit("Expected exactly one Dolphin replay")
    start, events = index(replays[0])
    setup = re.search(
        rb"lab: final EXI stage (\d+) characters (\d+) (\d+) colors (\d+) (\d+) seed (\d+)",
        wii,
    )
    if not setup or not start or len(start) < 0x141:
        raise SystemExit("Missing game setup in trace or replay")
    expected = tuple(map(int, setup.groups()))
    actual = (
        int.from_bytes(start[0x13:0x15], "big"),
        start[0x65],
        start[0x89],
        start[0x68],
        start[0x8C],
        int.from_bytes(start[0x13D:0x141], "big"),
    )
    verify_reports(
        wii.decode(errors="replace"),
        "mode.ranked-lab-1",
        [(360, 1, 0, 1, actual[0], 2, -1)],
        end_mode=1,
    )
    players = wii_players(wii.decode(errors="replace"), "mode.ranked-lab-1")
    if players != {
        (1, port): (0 if port < 2 else 3, port, 12.5, 8 + port, port, 4, 200 + port)
        for port in range(4)
    }:
        raise SystemExit("Synthetic report player stats disagree")
    print("Verified synthetic game report, four player records and abnormal set end.")
    if expected != actual:
        raise SystemExit(f"Game setup differs: EXI {expected}, replay {actual}")
    with (run / "card/buttons.csv").open() as trace:
        rows = list(csv.DictReader(trace))
    if len(rows) != 360:
        raise SystemExit("Expected 360 input frames")
    active = [0, 0]
    for frame, row in enumerate(rows, 1):
        if int(row["frame"]) != frame:
            raise SystemExit(f"Frame gap at {frame}")
        # P1 is read for this frame. P2's controller is sent for frame + delay.
        # Slippi's pre-frame events use the game's countdown origin of -123.
        for player, field in enumerate(("p1_received", "p2_sent")):
            replay_frame = frame - 123 + player * int(row["delay"])
            pre = events.get((replay_frame, 0x37, player, 0))
            if not pre or len(pre) < 0x33:
                raise SystemExit(f"Missing P{player + 1} replay frame {replay_frame}")
            buttons = int.from_bytes(pre[0x31:0x33], "big")
            if buttons != int(row[field]):
                raise SystemExit(f"P{player + 1} button mismatch at EXI frame {frame}")
            active[player] += bool(buttons)
    if not all(active):
        raise SystemExit("No button activity from one or both players")
    print(
        f"Dolphin replay agrees on stage {actual[0]}, characters, colors, seed and 360 button frames per player."
    )


def verify(run, mode):
    if mixed:
        wii = (run / "P2.log").read_bytes()
        dolphin = (run / "P1.log").read_bytes()
        expected = f"mode.{label}-lab-1"
        if (
            f"lab: EXI ready P2 vs P1 {expected}".encode() not in wii
            or b"Connection success!" not in dolphin
            or b"Received selections from opponent" not in dolphin
            or (
                mode == 0
                and f"{expected}, Status: game_setup_1".encode() not in dolphin
            )
        ):
            raise SystemExit("Missing connection or selection evidence")
        if mode == 0:
            if b"lab: four distinct strikes" not in wii:
                raise SystemExit("Incomplete stage strikes")
            if b"Status: game_start_1" not in dolphin or b"[Frame 360]" not in dolphin:
                raise SystemExit("Dolphin did not reach frame 360")
            print("Four stage strikes verified.")
            verify_game(run, wii)
            _, before, probe = wii.partition(b"lab: testing in-game rejection")
            playing, after, between = probe.partition(
                b"lab: testing post-game acceptance"
            )
            if not before or not after:
                raise SystemExit("Missing transition probe. Rebuild the Mac peer.")
            for marker in (
                b"lab: sent step 1, stages 31/0",
                b"lab: final stage 3, characters 8/2",
            ):
                if marker in playing or between.count(marker) != 1:
                    raise SystemExit("Unexpected stage action across the game report")
            print("Ban and Stadium selection gated by a simulated end report.")
        print("SlippWii and Dolphin exchanged selections.")
        return
    for player in ("P1", "P2"):
        log = (run / f"{player}.log").read_bytes()
        markers = [b"Connection success!", b"[Frame 150]"]
        if mode == 0:
            markers += [
                b"mode.ranked-lab-1, Status: game_setup_1",
                b"mode.ranked-lab-1, Status: game_start_1",
            ]
        if not all(key in log for key in markers):
            raise SystemExit(
                f"{player} did not reach the expected game markers. Check {run}"
            )
    print("Both Dolphins connected and reached frame 150.")


if __name__ == "__main__":
    asyncio.run(main())
