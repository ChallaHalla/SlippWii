"""Offline cross-check for normal two-player Lab sets. No network or account input."""

import argparse
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slp_compare import read_events

GAME = re.compile(
    r"Mode: 0 / 0, Frames: (\d+), GameIdx: (\d+), TiebreakIdx: (\d+), "
    r"WinnerIdx: (-?\d+), StageId: (\d+), GameEndMethod: (\d+), LRASInitiator: (-?\d+)"
)
STATUS = re.compile(r"Reporting match status update: (\S+), Status: (\S+)")
END = re.compile(r"Reporting set completion: (\S+)")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_reports(wii, match, reports, end_mode=0):
    """Compare the ordered Lab events. Never infer completion from the score."""
    number = match.removeprefix("mode.ranked-lab-")
    require(
        match == f"mode.ranked-lab-{number}" and number.isdecimal(), "invalid Lab ID"
    )
    expected = []
    for i, report in enumerate(reports, 1):
        expected.extend(
            [
                f"{number} status {9 + i}",
                f"{number} status {19 + i}",
                f"{number} game " + " ".join(map(str, report)),
            ]
        )
    expected.append(f"{number} end {end_mode}")
    actual = [
        line.partition("lab-report ")[2].strip()
        for line in wii.splitlines()
        if "lab-report " in line
    ]
    for index, (got, want) in enumerate(zip(actual, expected), 1):
        require(got == want, f"Wii event {index} disagrees, expected {want}")
    require(
        len(actual) == len(expected),
        f"expected {len(expected)} Wii events, got {len(actual)}",
    )


def check(run, *, require_reports=True):
    wii = (run / "P2.log").read_text(errors="replace")
    dolphin = (run / "P1.log").read_text(errors="replace")
    matches = END.findall(dolphin)
    require(
        len(matches) == 1 and re.fullmatch(r"mode\.ranked-lab-\d+", matches[0]),
        "expected one local set completion",
    )
    match = matches[0]
    timeline = []
    reports = []
    for line in dolphin.splitlines():
        if status := STATUS.search(line):
            require(status[1] == match, "wrong status match ID")
            timeline.append(status[2])
        elif game := GAME.search(line):
            reports.append(tuple(map(int, game.groups())))
            timeline.append("report")
        elif END.search(line):
            timeline.append("complete")
    frames = list(map(int, re.findall(r"game over: (\d+) frames", wii)))
    stages = list(map(int, re.findall(r"exi: the game: mode 0, stage (\d+),", wii)))
    files = sorted((run / "replays").glob("*.slp"))
    require(
        2 <= len(reports) <= 3
        and len(reports) == len(frames) == len(stages) == len(files),
        "incomplete or duplicate game records",
    )
    expected = []
    wins = [0, 0]
    for i, path in enumerate(files, 1):
        expected.extend([f"game_setup_{i}", f"game_start_{i}", "report"])
        events = read_events(path)
        require(
            events and events[0][0] == 0x36 and events[-1][0] == 0x39,
            "incomplete replay",
        )
        start, end = events[0][1], events[-1][1]
        require(len(start) >= 0x2F9 and len(end) >= 7, "short replay record")
        require(
            start[0x2BE:0x2F1].split(b"\0")[0] == match.encode(),
            "wrong replay match ID",
        )
        require(
            struct.unpack_from(">II", start, 0x2F1) == (i, 0),
            "game order or unsupported tiebreak",
        )
        require(
            end[1:3] == bytes([2, 255]) and sorted(end[3:5]) == [0, 1],
            "requires a normal two-player finish",
        )
        winner = end[3:5].index(0)
        stage = struct.unpack_from(">H", start, 0x13)[0]
        require(
            stage == stages[i - 1]
            and reports[i - 1] == (frames[i - 1], i, 0, winner, stage, 2, -1),
            f"game {i} result mismatch",
        )
        require(max(wins) < 2, "extra game after set won")
        wins[winner] += 1
    require(
        max(wins) == 2 and timeline == expected + ["complete"],
        "incomplete or out-of-order set",
    )
    if require_reports or "lab-report " in wii:
        verify_reports(wii, match, reports)
    return wins


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="Allow older logs without Wii result events",
    )
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    for folder in args.runs:
        a, b = check(folder, require_reports=not args.legacy)
        scope = "legacy allowed" if args.legacy else "Wii + Dolphin + replay"
        print(f"{folder.name} verified P1 {a}–{b} P2 ({scope})")
