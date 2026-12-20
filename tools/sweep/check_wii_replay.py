"""Check that a closed Wii replay belongs to the corresponding direct report."""

import argparse
import struct
from pathlib import Path

from check_lab_reports import read_events
from wii_result_receiver import HEADER, parse


def check(batch_path, replay_path):
    batch = batch_path.read_bytes()
    header = batch[: HEADER.size]
    match = HEADER.unpack(header)[1].rstrip(b"\0").decode("ascii")
    reports = [r for r in parse(header, batch[HEADER.size :], match) if r[0] == 0xBD]
    events = read_events(replay_path)
    if not events or events[0][0] != 0x36 or events[-1][0] != 0x39:
        raise ValueError("Expected a complete replay")
    start, end = events[0][1], events[-1][1]
    if len(start) < 0x2F9 or len(end) < 7:
        raise ValueError("Incomplete replay metadata")
    if start[0x2BE:0x2F1].split(b"\0")[0] != match.encode():
        raise ValueError("Replay belongs to another match")
    game, tie = struct.unpack_from(">II", start, 0x2F1)
    matching = [r for r in reports if struct.unpack_from(">II", r, 6) == (game, tie)]
    if len(matching) != 1:
        raise ValueError("Expected one report for the replay's game index")
    report = matching[0]
    if (
        start[0x13:0x15] != report[0x47:0x49]
        or end[1] != report[15]
        or end[2] != report[16]
        or sorted(end[3:5]) != [0, 1]
        or end[3:5].index(0) != report[14]
    ):
        raise ValueError("Replay stage or result disagrees with the Wii")
    return game


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("replays", type=Path, nargs="+")
    args = parser.parse_args()
    for replay in args.replays:
        print(f"Game {check(args.batch, replay)} matched")
