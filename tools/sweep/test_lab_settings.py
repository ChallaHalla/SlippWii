"""Check SlippWii Lab settings positions and clicks in a compiled boot codeset.

Pass the path to g_online_boot.bin. Run the CSS hook and hand callback in
Unicorn with stubbed Melee text calls and EXI, without loading a game.
"""

import struct
import sys
from pathlib import Path

import unicorn as uc
from unicorn import ppc_const as r


def check_layout(path):
    s = Path(path).read_bytes()
    i = s.index(bytes.fromhex("c2266834"))
    n = int.from_bytes(s[i + 4 : i + 8], "big") * 8
    body = s[i + 8 : i + 8 + n]
    base = 0x80700000
    ui = base + body.index(b"Delay Frames") - 0x58
    for mode, y in [(1, 65), (2, 110), (0, 130)]:
        c = uc.Uc(uc.UC_ARCH_PPC, uc.UC_MODE_PPC32 | uc.UC_MODE_BIG_ENDIAN)
        c.mem_map(0x80000000, 0x800000)
        c.mem_write(base, body)
        c.reg_write(r.UC_PPC_REG_MSR, 0x2000)
        c.reg_write(r.UC_PPC_REG_1, 0x80600000)
        c.mem_write(0x80479D30, bytes([8, 0, 0, 0]))
        c.mem_write(0x804D6640, bytes([mode]))
        c.mem_write(0x804A0BC0, struct.pack(">I", 0x80510000))
        coords = []
        requests = []

        def hook(cpu, a, size, _, coords=coords, requests=requests):
            if base <= a < base + n:
                return

            def g(k):
                return cpu.reg_read(r.UC_PPC_REG_0 + k)

            def fp(k):
                return round(
                    struct.unpack(
                        ">d", struct.pack(">Q", cpu.reg_read(r.UC_PPC_REG_FPR0 + k))
                    )[0],
                    2,
                )

            ret = 0
            if a == 0x803A6754:
                ret = 0x80500000
            elif a == 0x803A6B98:
                ret = len(coords)
                coords.append((fp(1), fp(2)))
            elif a == 0x800055F0:
                if g(5):
                    requests.append(tuple(cpu.mem_read(g(3), 2)))
                else:
                    cpu.mem_write(g(3), bytes([1]))
            elif a not in [0x803A74F0, 0x803A7548, 0x803A70A0, 0x803901F0, 0x80024030]:
                raise ValueError(hex(a))
            cpu.reg_write(r.UC_PPC_REG_3, ret)
            cpu.reg_write(r.UC_PPC_REG_PC, cpu.reg_read(r.UC_PPC_REG_LR))

        c.hook_add(uc.UC_HOOK_CODE, hook)
        c.emu_start(base, base + n - 4, count=3000)
        # Delay label, three delay buttons, then the labels and values of both switches.
        assert coords == [
            (-112, y),
            (-112, y + 20),
            (-84, y + 20),
            (-56, y + 20),
            (-112, y + 45),
            (-112, y + 65),
            (-32, y + 45),
            (-32, y + 65),
        ]
        c.mem_write(0x804C20C4, struct.pack(">I", 256))
        # In Ranked, clicks on the selector and badge must leave settings alone.
        for x, cy, req in [
            (-104, y + 41, (220, 255)),
            (-48, y + 41, (220, 1)),
            (-98, y + 86, (219, 0)),
            (-18, y + 86, (239, 0)),
            (72, 215, None),   # Zelda
            (107, 215, None),  # Sheik
            (-98, 151, None),
            (-18, 151, None),
        ]:
            if req is None and mode != 0:
                continue
            assert cy <= 220
            c.mem_write(0x8051000C, struct.pack(">ff", x * 0.1 - 4.9, -cy * 0.1))
            c.reg_write(r.UC_PPC_REG_LR, base + n)
            requests.clear()
            c.emu_start(ui + 0xA4, base + n, count=2000)
            assert requests == ([req] if req else []), (x, cy, requests, req)
        print(f"Mode {mode} passed draw and click checks")


if __name__ == "__main__":
    check_layout(sys.argv[1])
