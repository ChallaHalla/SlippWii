"""Private TLS fixture for direct console game and status reports."""

import asyncio
import json
import math
import ssl
from pathlib import Path

from lab_result_submission import fixtures


class HttpsResultReceiver:
    def __init__(self, wii, number, run):
        self.wii = wii
        self.match = f"mode.ranked-lab-{number}"
        self.run = run
        self.received = []
        self.first_game = None
        self.retried = False
        self.acknowledged = asyncio.Event()
        self.initial_profile = False
        self.profile_refreshed = asyncio.Event()

    async def listen(self, host):
        certs = Path(__file__).resolve().parents[2] / "build/wii-lab/report-tls/certs"
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(certs / "chain.pem", certs / "leaf.key")
        return await asyncio.start_server(self.handle, host, 43182, ssl=tls)

    async def handle(self, reader, writer):
        try:
            if writer.get_extra_info("peername")[0] != self.wii:
                return
            async with asyncio.timeout(5):
                head = (await reader.readuntil(b"\r\n\r\n")).split(b"\r\n")
                if head[0] == b"GET /user/local-test-uid-p2?additionalFields=rank HTTP/1.1":
                    await self.reply_profile(writer)
                    return
                if head[0] != b"POST /graphql HTTP/1.1":
                    return
                lengths = [
                    line.split(b":", 1)[1]
                    for line in head
                    if line.lower().startswith(b"content-length:")
                ]
                if len(lengths) != 1 or not 0 < int(lengths[0]) <= 2048:
                    return
                doc = json.loads(await reader.readexactly(int(lengths[0])))
                report = doc["variables"]["report"]
                if (report["matchId"], report["fbUid"], report["playKey"]) != (
                    self.match,
                    "local-test-uid-p2",
                    "dummy-2",
                ):
                    return
                await self.reply(writer, doc["query"], report)
        except (OSError, ValueError, KeyError, TypeError, EOFError, TimeoutError):
            pass
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 2)
            except (OSError, TimeoutError):
                pass

    async def reply_profile(self, writer):
        refreshed = self.acknowledged.is_set()
        # Leave time to observe the screen while a local request is pending.
        await asyncio.sleep(0.75)
        rating = 1610.0 if refreshed else 1550.0
        body = {
            "uid": "local-test-uid-p2",
            "rank": {
                "ratingOrdinal": rating,
                "ratingUpdateCount": 21 if refreshed else 20,
            },
        }
        await self.write_json(writer, body)
        print(f"Wii profile served fixture rating {rating:.1f}", flush=True)
        if refreshed:
            self.profile_refreshed.set()
        else:
            self.initial_profile = True

    @staticmethod
    async def write_json(writer, doc):
        body = json.dumps(doc).encode()
        writer.write(
            f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        await writer.drain()

    async def reply(self, writer, query, report):
        if "reportOnlineGame(" in query:
            if report["gameIndex"] == 1:
                if self.first_game is None:
                    self.first_game = report
                    self.received.append(report)
                    writer.write(
                        b"HTTP/1.1 503 Busy\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                    )
                    await writer.drain()
                    return
                if self.first_game != report:
                    return
                self.retried = True
            else:
                self.received.append(report)
            data = {"reportOnlineGame": {"success": True, "uploadUrl": None}}
        elif "reportOnlineMatchStatus(" in query:
            self.received.append(report)
            data = {"reportOnlineMatchStatus": True}
        else:
            return
        await self.write_json(writer, {"data": data})
        if report.get("status") == "normal_completion":
            self.acknowledged.set()

    def verify(self):
        statuses, games = fixtures(self.run)
        expected = []
        for i, (game, _) in enumerate(games):
            expected.extend((*statuses[i * 2 : i * 2 + 2], game))
        expected.append(statuses[-1])
        if not self.retried or len(expected) != len(self.received):
            raise ValueError("Incorrect HTTPS report count or missing retry")
        for actual, want in zip(self.received, expected, strict=True):
            # The Wii serializer rounds damage to six decimal places.
            for a, b in zip(
                actual.get("players", []), want.get("players", []), strict=True
            ):
                if not math.isclose(
                    a["damageDone"], b["damageDone"], abs_tol=0.00000051, rel_tol=0
                ):
                    raise ValueError("HTTPS report damage disagrees")
                b["damageDone"] = a["damageDone"]
            if actual != want:
                raise ValueError(
                    "HTTPS report disagrees with Wii diagnostics and Dolphin"
                )
