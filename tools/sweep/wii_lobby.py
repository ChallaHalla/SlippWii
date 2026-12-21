"""Private LAN matches. Dolphin stays restricted to loopback."""

import argparse
import asyncio
import ipaddress
import random
import secrets
import subprocess
import tempfile
from contextlib import AsyncExitStack
from pathlib import Path

import mac_lobby as lab
from websockets.asyncio.server import serve

LOCAL = "127.0.0.1"
BUILD = lab.LAB.parent / "wii-lab"


def private(value):
    ip = ipaddress.IPv4Address(value)
    if not any(
        ip in ipaddress.IPv4Network(net)
        for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Expected a private LAN IPv4 address")
    return str(ip)


class Bridge(asyncio.DatagramProtocol):
    def __init__(self, peer, profile=None, seed=0):
        self.peer = peer
        self.count = 0
        self.dropped = 0
        self.other = None
        self.profile = profile
        self.random = random.Random(seed)
        self.last_due = 0
        self.pending = set()

    def connection_lost(self, exc):
        for timer in self.pending:
            timer.cancel()
        self.pending.clear()

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if addr == self.peer and self.other:
            if self.profile is None:
                self.forward(data)
                return
            delay, jitter, loss = self.profile
            if self.random.random() < loss:
                self.dropped += 1
                return
            loop = asyncio.get_running_loop()
            due = max(
                self.last_due,
                loop.time() + (delay + self.random.uniform(0, jitter)) / 1000,
            )
            self.last_due = due

            def deliver():
                self.pending.discard(timer)
                if self.other:
                    self.forward(data)

            timer = loop.call_at(due, deliver)
            self.pending.add(timer)

    def forward(self, data):
        if self.other.transport.is_closing():
            return
        self.other.transport.sendto(data, self.other.peer)
        self.count += 1
        if self.count == 1:
            print("Received UDP on port", self.peer[1], flush=True)


class Logs(asyncio.DatagramProtocol):
    def __init__(self, wii, path):
        self.wii, self.path = wii, path

    def datagram_received(self, data, addr):
        if addr[0] == self.wii:
            with self.path.open("ab") as stream:
                stream.write(data.rstrip(b"\0\n") + b"\n")


async def main(args):
    lab.mixed = True
    lab.accounts[1]["displayName"] = "SlippWii Lab"
    host = (
        LOCAL if args.selftest else private((BUILD / "mac-ip.txt").read_text().strip())
    )
    wii = LOCAL if args.selftest else private(args.wii_ip)
    if not args.selftest and wii == host:
        raise SystemExit("The Wii and Mac must have distinct addresses")
    if args.sets < 1 or (args.sets > 1 and (args.selftest or not args.ranked)):
        raise SystemExit("Multiple sets require --ranked and --wii-ip")
    # Keep the Wii listener open while the previous Dolphin exits. The
    # next search can arrive before its final disconnect is logged.
    available = asyncio.Event()
    current = None

    async def wii_queue(ws):
        if ws.remote_address[0] != wii:
            return
        await asyncio.wait_for(available.wait(), 12)
        if current is not None:
            await current(ws)

    async with serve(wii_queue, host, 43180, close_timeout=2):
        number = 1
        # A Wii can retain a partial report after a lobby stops. Use a
        # distinct range per hardware session, including after a restart.
        match_base = 0 if args.selftest else secrets.randbelow(10**10) * 1000
        while number <= args.sets:
            match = lab.Match(
                match_base + number, check_join=args.selftest and args.ranked
            )
            match.set_number = number
            joined = asyncio.Event()

            async def accept(ws, match=match, joined=joined):
                await lab.queue(
                    ws,
                    seat=1,
                    endpoints=[host + ":41104", wii + ":41102"],
                    joined=joined,
                    match=match,
                )

            current = accept
            await play(args, host, wii, match, joined, available)
            if match.cancelled:
                print("Search ended before pairing. Retrying the same set.", flush=True)
            else:
                number += 1
            available.clear()
            current = None
            # DatagramTransport.close schedules socket release on the next loop turn.
            await asyncio.sleep(0)


async def play(args, host, wii, match, joined, available):
    run = Path(tempfile.mkdtemp(dir=lab.LAB, prefix="bridge-"))
    (run / "replays").mkdir()
    print(f"Set {match.set_number}/{args.sets}", run, flush=True)

    async def mac_queue(ws):
        await lab.queue(
            ws, seat=0, endpoints=[LOCAL + ":41101", LOCAL + ":41103"], match=match
        )

    loop = asyncio.get_running_loop()
    profile = (25, 5, 0.01) if getattr(args, "moderate_network", False) else None
    seed = getattr(args, "network_seed", 1) + (match.set_number - 1) * 2
    a = Bridge((LOCAL, 41101), profile, seed)
    b = Bridge((wii, 41102), profile, seed + 1)
    if profile:
        print(
            f"Relay: 25 ms each way, 0–5 ms extra jitter, 1% loss, seeds {seed}/{seed + 1}",
            flush=True,
        )
    sockets, procs = [], []
    receiver = None
    drop_at = None
    recovered = False
    injection = getattr(args, "drop_first_game", False) and match.set_number == 1
    result_stack = AsyncExitStack()
    try:
        for protocol, address in [
            (a, (LOCAL, 41103)),
            (b, (host, 41104)),
            (Logs(wii, run / "P2.log"), (host, 51450)),
        ]:
            transport, _ = await loop.create_datagram_endpoint(
                lambda protocol=protocol: protocol, local_addr=address
            )
            sockets.append(transport)
        a.other, b.other = b, a
        https = getattr(args, "https_reports", False)
        if https:
            from wii_https_receiver import HttpsResultReceiver

            receiver = HttpsResultReceiver(wii, match.number, run)
            await result_stack.enter_async_context(await receiver.listen(host))
        elif not injection and (
            getattr(args, "direct_reports", False)
            or getattr(args, "check_submission", False)
        ):
            from wii_result_receiver import Receiver

            receiver = Receiver(wii, match.number, run)
            await result_stack.enter_async_context(
                await asyncio.start_server(receiver.handle, host, 43181)
            )

        async with serve(mac_queue, LOCAL, 0, close_timeout=2) as server:
            available.set()
            print("Waiting for P2 to search", lab.label, flush=True)
            if args.selftest:
                peer = lab.launch_peer(43180, run)
                procs.append(peer)
            await asyncio.wait_for(joined.wait(), 15 if args.selftest else None)
            dolphin = lab.launch(
                0, server.sockets[0].getsockname()[1], run, idle=args.idle_bot
            )
            procs.append(dolphin)
            available.clear()
            second = 0
            setup_count = 0
            capture_until = 45
            while dolphin.poll() is None:
                if not match.ready.is_set():
                    try:
                        await asyncio.wait_for(match.ready.wait(), 1)
                    except TimeoutError:
                        pass
                else:
                    await asyncio.sleep(1)
                if match.cancelled:
                    break
                if args.selftest and (peer.poll() is not None or second >= 50):
                    break
                if args.sets > 1 or (args.ranked and not args.selftest):
                    log = (run / "P1.log").read_bytes()
                    if injection:
                        if (
                            drop_at is None
                            and b"Status: game_start_1" in log
                            and a.count > 600
                            and b.count > 600
                        ):
                            a.other = b.other = None
                            drop_at = loop.time()
                            print(
                                "Stopped gameplay traffic in both directions. Leave the Wii running.",
                                flush=True,
                            )
                        if drop_at is not None:
                            wii_log = (
                                (run / "P2.log").read_bytes()
                                if (run / "P2.log").exists()
                                else b""
                            )
                            lost = (
                                b"client: connected -> disconnected" in wii_log
                                or b"exi: no input from the opponent for 7 s; disconnecting"
                                in wii_log
                            )
                            idle = (
                                b"client: disconnected -> idle" in wii_log
                                or b"client: connected -> idle" in wii_log
                            )
                            if lost and idle:
                                recovered = True
                                print(
                                    "Wii detected loss and returned to idle.",
                                    flush=True,
                                )
                                break
                            if loop.time() - drop_at > 45:
                                raise SystemExit(
                                    "Wii recovery after traffic loss was not confirmed"
                                )
                            continue
                    if (
                        b"Reporting set completion:" in log
                        and b"Connection cleanup completed"
                        in log.split(b"Reporting set completion:", 1)[1]
                    ):
                        print("Set reported. Saving final diagnostics.", flush=True)
                        if receiver:
                            await asyncio.wait_for(
                                receiver.acknowledged.wait(), 40 if https else 8
                            )
                        if args.rank_refresh:
                            await asyncio.wait_for(receiver.profile_refreshed.wait(), 15)
                            if not receiver.initial_profile:
                                raise SystemExit("Initial Wii profile lookup was not observed")
                        await asyncio.sleep(3)
                        break
                    if b"Netplay client cleanup complete" in log:
                        break
                if args.screenshots and not args.selftest:
                    # Capture the counterpick screen after long games too.
                    with (run / "P1.log").open("rb") as log:
                        count = log.read().count(b"Status: game_setup_")
                    if count > setup_count:
                        setup_count = count
                        capture_until = second + 35
                if args.screenshots and second < capture_until:
                    await asyncio.to_thread(
                        lab.capture, dolphin.pid, run / f"{second:02}.png"
                    )
                second += 1
    finally:
        match.cancel()
        await result_stack.aclose()
        for t in sockets:
            t.close()
        for p in procs:
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        print("Forwarded datagrams from P1 and P2", a.count, b.count)
        if profile:
            print("Dropped datagrams from P1 and P2", a.dropped, b.dropped, flush=True)
    if args.selftest:
        if not a.count or not b.count or peer.returncode:
            raise SystemExit("Incomplete bridge run")
        lab.verify(run, lab.mode)
    elif injection and not match.cancelled:
        if not recovered:
            raise SystemExit("Traffic loss and Wii recovery were not both observed")
    elif args.ranked and not match.cancelled:
        from check_lab_reports import check

        try:
            p1, p2 = check(run)
            if https:
                receiver.verify()
                if args.rank_refresh:
                    wii_log = (run / "P2.log").read_text(errors="replace")
                    profiles = [
                        line for line in wii_log.splitlines()
                        if "ranked: profile request finished" in line and "(status 1)" in line
                    ]
                    if len(profiles) < 2:
                        raise ValueError("Wii did not confirm both profile responses")
                print(
                    "Wii HTTPS reports matched Dolphin and the replays. Retry verified.",
                    flush=True,
                )
            elif receiver:
                from wii_result_receiver import compare_batch

                wii_log = (run / "P2.log").read_text(errors="replace")
                events = []
                for line in wii_log.splitlines():
                    if "lab-report " in line:
                        events.append(line.partition("lab-report ")[2].strip())
                    elif "lab-player " in line:
                        events.append(
                            "player " + line.partition("lab-player ")[2].strip()
                        )
                compare_batch(run, events)
                print("Direct Wii report matches the diagnostic trace.", flush=True)
                if getattr(args, "check_submission", False):
                    from lab_result_submission import verify_console_submission

                    games, statuses = await asyncio.to_thread(
                        verify_console_submission, run
                    )
                    print(
                        f"Local service accepted {games} games and {statuses} statuses, "
                        "including retry and the requested replay.",
                        flush=True,
                    )
        except (ValueError, OSError, SystemExit) as error:
            print(f"Set unverified ({run.name}): {error}", flush=True)
            if https or getattr(args, "check_submission", False):
                raise SystemExit(1) from error
        else:
            print(
                f"Wii reports, Dolphin and replays agree: P1 {p1}–{p2} P2", flush=True
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--selftest", action="store_true")
    source.add_argument("--wii-ip")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ranked", action="store_true")
    mode.add_argument(
        "--idle-bot",
        action="store_true",
        help="Unranked P1 with neutral inputs after the countdown begins",
    )
    parser.add_argument("--screenshots", action="store_true")
    parser.add_argument(
        "--https-reports", action="store_true", help="Verify direct Wii HTTPS reports"
    )
    parser.add_argument(
        "--rank-refresh", action="store_true", help="Verify both local Wii profile requests"
    )
    parser.add_argument(
        "--moderate-network",
        action="store_true",
        help="Add 25 ms one-way delay, up to 5 ms jitter, and one percent loss",
    )
    parser.add_argument("--network-seed", type=int, default=1)
    parser.add_argument(
        "--drop-first-game",
        action="store_true",
        help="Interrupt gameplay traffic in set one, then verify a fresh set",
    )
    parser.add_argument(
        "--direct-reports",
        action="store_true",
        help="Receive direct reports from the Wii Lab build",
    )
    parser.add_argument(
        "--check-submission",
        action="store_true",
        help="Verify and submit the direct Wii report to the loopback fixture after each set",
    )
    parser.add_argument(
        "--sets", type=int, default=1, help="Number of consecutive private Ranked sets"
    )
    try:
        args = parser.parse_args()
        if args.rank_refresh and (not args.https_reports or args.sets != 1):
            parser.error("--rank-refresh requires --https-reports and one set")
        if args.check_submission and (not args.wii_ip or not args.ranked):
            parser.error("--check-submission requires --wii-ip and --ranked")
        if args.drop_first_game and (
            not args.wii_ip or not args.ranked or args.sets != 2
        ):
            parser.error("--drop-first-game requires a wired Ranked run with --sets 2")
        if args.moderate_network and (
            not args.wii_ip or not args.ranked or args.drop_first_game
        ):
            parser.error(
                "--moderate-network requires a Wii Ranked run without a forced disconnect"
            )
        if args.https_reports and (
            not args.wii_ip
            or not args.ranked
            or args.drop_first_game
            or args.check_submission
            or args.direct_reports
        ):
            parser.error("--https-reports requires a separate Wii Ranked run")
        asyncio.run(main(args))
    except KeyboardInterrupt:
        pass
