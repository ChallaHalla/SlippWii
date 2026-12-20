"""Receive one console report batch on the private LAN and force an ACK retry."""

import asyncio
import re
import struct

HEADER = struct.Struct(">4s30sH")


def parse(header, payload, match):
    magic, identity, size = HEADER.unpack(header)
    if (
        magic != b"SLR1"
        or identity.rstrip(b"\0") != match.encode()
        or size != len(payload)
    ):
        raise ValueError("Unexpected result header")
    records = []
    while payload:
        if len(payload) < 3:
            raise ValueError("Truncated result record")
        size = int.from_bytes(payload[:2], "big")
        record = payload[2 : 2 + size]
        if (
            len(record) != size
            or not record
            or {0xBD: 369, 0xC4: 2, 0xC2: 2}.get(record[0]) != size
        ):
            raise ValueError("Invalid result record")
        payload = payload[2 + size :]
        records.append(record)
    if not records or records[-1][0] != 0xC2 or any(r[0] == 0xC2 for r in records[:-1]):
        raise ValueError("Expected one final completion record")
    return records


class Receiver:
    def __init__(self, wii, number, run):
        self.wii = wii
        self.match = f"mode.ranked-lab-{number}"
        self.path = run / "Wii-results.bin"
        self.received = None
        self.acknowledged = asyncio.Event()

    async def handle(self, reader, writer):
        try:
            if writer.get_extra_info("peername")[0] != self.wii:
                return
            async with asyncio.timeout(2):
                header = await reader.readexactly(HEADER.size)
                size = HEADER.unpack(header)[2]
                if not 0 < size <= 1280:
                    return
                payload = await reader.readexactly(size)
                records = parse(header, payload, self.match)
                batch = header + payload
                if self.received is None:
                    self.path.write_bytes(batch)
                    self.received = batch
                    print(
                        f"Stored {len(records)} Wii records. Simulating lost acknowledgment.",
                        flush=True,
                    )
                    return
                if self.received != batch:
                    return
                writer.write(b"K")
                await writer.drain()
                self.acknowledged.set()
                print("Acknowledged the Wii retry. One batch stored.", flush=True)
        except (OSError, ValueError, asyncio.IncompleteReadError, TimeoutError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()


def compare_batch(run, report_events):
    """Compare the independent TCP result with the existing EXI trace."""
    batch = (run / "Wii-results.bin").read_bytes()
    header = batch[: HEADER.size]
    match = HEADER.unpack(header)[1].rstrip(b"\0").decode("ascii")
    if not re.fullmatch(r"mode\.ranked-lab-\d+", match):
        raise ValueError("Invalid Lab match")
    number = match.rsplit("-", 1)[1]
    actual = []
    for r in parse(header, batch[HEADER.size :], match):
        if r[0] == 0xC4:
            actual.append(f"{number} status {r[1]}")
        elif r[0] == 0xC2:
            actual.append(f"{number} end {r[1]}")
        else:
            frames, game, tie, winner, method, lras = struct.unpack_from(
                ">IIIbBb", r, 2
            )
            stage = struct.unpack_from(">H", r, 0x47)[0]
            actual.append(
                f"{number} game {frames} {game} {tie} {winner} {stage} {method} {lras}"
            )
            for port in range(4):
                slot, stocks, damage = struct.unpack_from(">BBI", r, 0x15 + port * 9)
                info = 0x39 + port * 0x24
                percent = struct.unpack_from(">H", r, info + 0x70)[0]
                actual.append(
                    f"player {number} {game} {port} {slot} {stocks} {damage:08x} "
                    f"{r[info + 0x60]} {r[info + 0x63]} {r[info + 0x62]} {percent}"
                )
    if actual != report_events:
        raise ValueError("Wii TCP batch and diagnostic reports differ")
