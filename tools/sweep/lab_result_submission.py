"""Send verified Lab fixtures to a loopback-only result service.

The Mac is the sender. The input is a Lab run directory, and replay bytes
come from Dolphin. This script has no production URL or account input.
"""

import argparse
import gzip
import io
import json
import math
import re
import struct
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from check_lab_reports import END, GAME, STATUS, check
from wii_result_receiver import HEADER, parse

GAME_MUTATION = """mutation ($report: OnlineGameReportInput!) {
  reportOnlineGame(report: $report) { success uploadUrl }
}"""
STATUS_MUTATION = """mutation ($report: OnlineMatchStatusReportInput!) {
  reportOnlineMatchStatus(report: $report)
}"""
PLAYER = re.compile(
    r"UID: ([^,]*), Port Type: (\d+), Stocks: (\d+), DamageDone: ([\d.]+), "
    r"CharId: (\d+), ColorId: (\d+), StartStocks: (\d+), StartPercent: (\d+)"
)
WII_PLAYER = re.compile(
    r"lab-player (\d+) (\d+) (\d+) (\d+) (\d+) ([\da-f]{8}) "
    r"(\d+) (\d+) (\d+) (\d+)$"
)
UIDS = ["local-test-uid-p1", "local-test-uid-p2", "", ""]
PLAYER_FIELDS = (
    "slotType",
    "stocksRemaining",
    "damageDone",
    "characterId",
    "colorId",
    "startingStocks",
    "startingPercent",
)
MAX_BODY = 10_000_000


def wii_players(trace, match):
    found = {}
    suffix = match.removeprefix("mode.ranked-lab-")
    for line in trace.splitlines():
        if "lab-player " not in line:
            continue
        record = WII_PLAYER.search(line)
        if not record or record[1] != suffix:
            raise ValueError("Malformed Wii player record")
        _, game, port, slot, stocks, damage, char, color, initial, percent = (
            record.groups()
        )
        key = int(game), int(port)
        value = struct.unpack(">f", bytes.fromhex(damage))[0]
        if key in found or not math.isfinite(value) or value < 0:
            raise ValueError("Duplicate or invalid Wii player record")
        found[key] = (
            int(slot),
            int(stocks),
            value,
            int(char),
            int(color),
            int(initial),
            int(percent),
        )
    return found


def fixtures(run, *, legacy_players=False):
    check(run)
    dolphin = (run / "P1.log").read_text(errors="replace")
    match = END.search(dolphin)[1]
    captured = wii_players((run / "P2.log").read_text(errors="replace"), match)
    # Synthetic reporter identity and disc hash. No real credentials or disc reads.
    identity = {"fbUid": UIDS[1], "playKey": "dummy-2", "matchId": match}
    games, statuses = [], []
    pending = None
    for line in dolphin.splitlines():
        if status := STATUS.search(line):
            statuses.append(dict(identity, status=status[2]))
        if report := GAME.search(line):
            if pending:
                raise ValueError("Missing Dolphin player records")
            frames, game, tie, winner, stage, method, lras = map(int, report.groups())
            pending = dict(
                identity,
                mode=0,
                isoHash="0" * 32,
                gameDurationFrames=frames,
                gameIndex=game,
                tiebreakIndex=tie,
                winnerIdx=winner,
                stageId=stage,
                gameEndMethod=method,
                lrasInitiator=lras,
                players=[],
            )
        if player := PLAYER.search(line):
            if not pending:
                raise ValueError("Unexpected Dolphin player record")
            port = len(pending["players"])
            if player[1] != UIDS[port]:
                raise ValueError("Unexpected Lab player")
            values = tuple(
                float(v) if i == 2 else int(v)
                for i, v in enumerate(player.groups()[1:])
            )
            if not legacy_players or captured:
                wii = captured.pop((pending["gameIndex"], port), None)
                if (
                    wii is None
                    or wii[:2] != values[:2]
                    or wii[3:] != values[3:]
                    or not math.isclose(wii[2], values[2], rel_tol=0, abs_tol=0.000001)
                ):
                    raise ValueError(
                        f"Wii player record disagrees in game {pending['gameIndex']}, port {port + 1}"
                    )
                values = wii
            pending["players"].append(
                dict(fbUid=UIDS[port], **dict(zip(PLAYER_FIELDS, values, strict=True)))
            )
            if len(pending["players"]) == 4:
                games.append(pending)
                pending = None
    replays = sorted((run / "replays").glob("*.slp"))
    if captured or pending or len(games) != len(replays):
        raise ValueError("Incomplete player or replay records")
    statuses.append(dict(identity, status="normal_completion"))
    return statuses, list(zip(games, replays, strict=True))


class ResultService(HTTPServer):
    def __init__(self, statuses, games):
        super().__init__(("127.0.0.1", 0), ResultHandler)
        self.statuses = {item["status"]: item for item in statuses}
        self.games = {item["gameIndex"]: item for item, _ in games}
        self.replays = {item["gameIndex"]: replay for item, replay in games}
        self.status_received = []
        self.game_received = {}
        self.upload_received = set()
        self.retry_seen = False


class ResultHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def body(self):
        size = int(self.headers.get("Content-Length", "-1"))
        if not 0 <= size <= MAX_BODY:
            raise ValueError("Invalid body size")
        return self.rfile.read(size)

    def reply(self, status, data=None):
        payload = b"" if data is None else json.dumps({"data": data}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        if self.path != "/graphql":
            self.reply(404)
            return
        try:
            doc = json.loads(self.body())
            report = doc["variables"]["report"]
            service = self.server
            if doc["query"] == STATUS_MUTATION:
                name = report["status"]
                remaining = list(service.statuses)[len(service.status_received) :]
                if (
                    not remaining
                    or name != remaining[0]
                    or report != service.statuses[name]
                ):
                    raise ValueError("Unexpected status")
                if name == "normal_completion" and (
                    service.game_received != service.games
                    or service.upload_received != {1}
                ):
                    raise ValueError(
                        "Completion before accepted results and requested upload"
                    )
                service.status_received.append(name)
                self.reply(200, {"reportOnlineMatchStatus": True})
            elif doc["query"] == GAME_MUTATION:
                index = report["gameIndex"]
                if (
                    report != service.games[index]
                    or f"game_start_{index}" not in service.status_received
                    or index > len(service.game_received) + 1
                ):
                    raise ValueError("Unexpected report")
                service.game_received[index] = report
                if index == 1 and not service.retry_seen:
                    # Accept the write, then return a transient error to exercise retry.
                    service.retry_seen = True
                    self.reply(503)
                    return
                upload = (
                    f"http://127.0.0.1:{service.server_port}/replay/{index}"
                    if index == 1
                    else None
                )
                self.reply(
                    200, {"reportOnlineGame": {"success": True, "uploadUrl": upload}}
                )
            else:
                raise ValueError("Unexpected operation")
        except (ValueError, KeyError, TypeError, IndexError):
            self.reply(400)

    def do_PUT(self):
        try:
            if (
                self.path != "/replay/1"
                or 1 not in self.server.game_received
                or self.headers.get("Content-Encoding") != "gzip"
            ):
                raise ValueError("Unexpected replay upload")
            replay = self.server.replays[1].read_bytes()
            with gzip.GzipFile(fileobj=io.BytesIO(self.body())) as source:
                if source.read(len(replay) + 1) != replay:
                    raise ValueError("Wrong replay")
        except (ValueError, OSError, EOFError):
            self.reply(400)
            return
        self.server.upload_received.add(1)
        self.reply(200)


def from_console_batch(run, expected_games):
    """Translate the Wii's EXI bytes into the local GraphQL request fields."""
    binary = (run / "Wii-results.bin").read_bytes()
    header = binary[: HEADER.size]
    identity = {
        "matchId": expected_games[0][0]["matchId"],
        "fbUid": UIDS[1],
        "playKey": "dummy-2",
    }
    statuses, games = [], []
    for record in parse(header, binary[HEADER.size :], identity["matchId"]):
        if record[0] == 0xC4:
            index = record[1]
            if 10 <= index <= 12:
                status = f"game_setup_{index - 9}"
            elif 20 <= index <= 22:
                status = f"game_start_{index - 19}"
            else:
                raise ValueError("Unsupported match status")
            statuses.append(dict(identity, status=status))
        elif record[0] == 0xC2:
            if record[1] != 0:
                raise ValueError("Expected a normal finish")
            statuses.append(dict(identity, status="normal_completion"))
        else:
            frames, game, tie, winner, method, lras = struct.unpack_from(
                ">IIIbBb", record, 2
            )
            players = []
            for port, uid in enumerate(UIDS):
                slot, stocks, damage = struct.unpack_from(
                    ">BBf", record, 0x15 + 9 * port
                )
                info = 0x39 + port * 0x24
                percent = struct.unpack_from(">H", record, info + 0x70)[0]
                players.append(
                    {
                        "fbUid": uid,
                        "slotType": slot,
                        "stocksRemaining": stocks,
                        "damageDone": damage,
                        "characterId": record[info + 0x60],
                        "colorId": record[info + 0x63],
                        "startingStocks": record[info + 0x62],
                        "startingPercent": percent,
                    }
                )
            if not 1 <= game <= len(expected_games) or not all(
                math.isfinite(player["damageDone"]) for player in players
            ):
                raise ValueError("Invalid Wii game record")
            games.append(
                (
                    dict(
                        identity,
                        mode=record[1],
                        isoHash="0" * 32,
                        gameDurationFrames=frames,
                        gameIndex=game,
                        tiebreakIndex=tie,
                        winnerIdx=winner,
                        stageId=struct.unpack_from(">H", record, 0x47)[0],
                        gameEndMethod=method,
                        lrasInitiator=lras,
                        players=players,
                    ),
                    expected_games[game - 1][1],
                )
            )
    return statuses, games


def submit(statuses, games, *, expected=None):
    opener = build_opener(ProxyHandler({}))
    with ResultService(
        *(expected if expected is not None else (statuses, games))
    ) as service:
        base = f"http://127.0.0.1:{service.server_port}"

        def graphql(query, report, *, retry=False):
            body = json.dumps(
                {"query": query, "variables": {"report": report}}
            ).encode()
            for attempt in range(3 if retry else 1):
                try:
                    request = Request(
                        base + "/graphql", body, {"Content-Type": "application/json"}
                    )
                    with opener.open(request, timeout=5) as response:
                        return json.load(response)["data"]
                except HTTPError as exc:
                    if exc.code != 503 or attempt == 2 or not retry:
                        raise
                    exc.close()

        worker = Thread(target=service.serve_forever)
        worker.start()
        try:
            for index, (game, replay) in enumerate(games):
                for status in statuses[2 * index : 2 * index + 2]:
                    if (
                        graphql(STATUS_MUTATION, status)["reportOnlineMatchStatus"]
                        is not True
                    ):
                        raise ValueError("Status rejected")
                reply = graphql(GAME_MUTATION, game, retry=True)["reportOnlineGame"]
                if reply["success"] is not True:
                    raise ValueError("Game rejected")
                if upload := reply["uploadUrl"]:
                    if upload != base + f"/replay/{index + 1}":
                        raise ValueError("Unexpected upload URL")
                    request = Request(
                        upload,
                        gzip.compress(replay.read_bytes()),
                        {
                            "Content-Encoding": "gzip",
                            "Content-Type": "application/octet-stream",
                        },
                        method="PUT",
                    )
                    with opener.open(request, timeout=5):
                        pass
            if (
                graphql(STATUS_MUTATION, statuses[-1])["reportOnlineMatchStatus"]
                is not True
            ):
                raise ValueError("Completion rejected")
            if (
                not service.retry_seen
                or service.upload_received != {1}
                or service.status_received != [status["status"] for status in statuses]
            ):
                raise ValueError("Incomplete round trip")
        finally:
            service.shutdown()
            worker.join()


def verify_console_submission(run):
    expected = fixtures(run)
    statuses, games = from_console_batch(run, expected[1])
    submit(statuses, games, expected=expected)
    return len(games), len(statuses)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--legacy-players",
        action="store_true",
        help="Use Dolphin player records for recordings made before Wii stat capture",
    )
    parser.add_argument(
        "--console-batch",
        action="store_true",
        help="Submit fields decoded from the direct Wii capture",
    )
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    for run in args.runs:
        statuses, games = fixtures(run, legacy_players=args.legacy_players)
        if args.console_batch:
            expected = statuses, games
            statuses, games = from_console_batch(run, games)
            submit(statuses, games, expected=expected)
        else:
            submit(statuses, games)
        print(
            f"{run.name} accepted {len(games)} games and {len(statuses)} statuses, "
            "retried game 1 and verified the requested replay upload"
        )
