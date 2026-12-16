"""Private LAN matches. Dolphin stays restricted to loopback."""

import argparse
import asyncio
import ipaddress
import subprocess
import tempfile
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
    def __init__(self, peer):
        self.peer = peer
        self.count = 0
        self.other = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if addr == self.peer and self.other:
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
        while number <= args.sets:
            match = lab.Match(number)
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
    print(f"Set {match.number}/{args.sets}", run, flush=True)

    async def mac_queue(ws):
        await lab.queue(
            ws, seat=0, endpoints=[LOCAL + ":41101", LOCAL + ":41103"], match=match
        )

    loop = asyncio.get_running_loop()
    a, b = Bridge((LOCAL, 41101)), Bridge((wii, 41102))
    sockets, procs = [], []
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
                if args.sets > 1:
                    log = (run / "P1.log").read_bytes()
                    if (
                        b"Reporting set completion:" in log
                        and b"Connection cleanup completed"
                        in log.split(b"Reporting set completion:", 1)[1]
                    ):
                        print("Set reported. Saving final diagnostics.", flush=True)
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
    if args.selftest:
        if not a.count or not b.count or peer.returncode:
            raise SystemExit("Incomplete bridge run")
        lab.verify(run, lab.mode)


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
        "--sets", type=int, default=1, help="Number of consecutive private Ranked sets"
    )
    try:
        asyncio.run(main(parser.parse_args()))
    except KeyboardInterrupt:
        pass
