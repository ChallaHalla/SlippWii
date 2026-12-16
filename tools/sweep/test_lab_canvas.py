"""Run the faulting Melee lookup from the user's ISO under Unicorn PPC32."""

import struct

import unicorn as uc
from mac_lobby import ISO, LAB
from unicorn import ppc_const as reg

BUILD = LAB.parent / "wii-lab"
HOOK = 0x803A5B20
STUB = 0x80700000
SP = 0x804EEA60
R13 = 0x804DB6A0
CANVAS = 0x80510000


def branch(src, dst):
    return struct.pack(">I", 0x48000000 | ((dst - src) & 0x3FFFFFC))


def lookup(scene, existing=0, patched=True, font=0, index=0):
    cpu = uc.Uc(uc.UC_ARCH_PPC, uc.UC_MODE_PPC32 | uc.UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0x80000000, 0x800000)
    with ISO.open("rb") as f:
        f.seek(0x420)
        dol = int.from_bytes(f.read(4), "big")
        f.seek(dol)
        header = struct.unpack(">54I", f.read(216))
        for i in range(18):
            start = header[18 + i]
            if start <= HOOK < start + header[36 + i]:
                f.seek(dol + header[i] + HOOK - start)
                cpu.mem_write(HOOK, f.read(0x100))
                break
    code = (BUILD / "canvas.bin").read_bytes()
    assert cpu.mem_read(HOOK, 8) == code[:4] + bytes.fromhex("a01c000a")
    if patched:
        cpu.mem_write(HOOK, branch(HOOK, STUB))
        cpu.mem_write(STUB, code + branch(STUB + len(code), HOOK + 4))
    cpu.mem_write(0x80479D30, bytes([scene[0], 0, 0, scene[1]]))
    cpu.mem_write(R13 - 0x3D24, existing.to_bytes(4, "big"))
    cpu.mem_write(CANVAS + 8, bytes.fromhex("000900000d000102"))
    for n, v in [(1, SP), (13, R13), (31, font), (4, index)]:
        cpu.reg_write(getattr(reg, "UC_PPC_REG_" + str(n)), v)
    cpu.reg_write(reg.UC_PPC_REG_LR, 0x803A6780)
    cpu.emu_start(HOOK, 0x803A5B6C, count=60)
    assert cpu.reg_read(reg.UC_PPC_REG_PC) == 0x803A5B6C
    assert cpu.reg_read(reg.UC_PPC_REG_LR) == 0x803A6780
    return tuple(
        cpu.reg_read(getattr(reg, "UC_PPC_REG_" + str(n))) for n in (3, 4, 5, 28)
    )


if __name__ == "__main__":
    for kwargs in [
        {"scene": (8, 5), "patched": False},
        {"scene": (8, 2)},
        {"scene": (2, 5)},
        {"scene": (8, 5), "font": 1},
        {"scene": (8, 5), "index": 1},
    ]:
        try:
            lookup(**kwargs)
        except uc.UcError as exc:
            assert exc.errno == uc.UC_ERR_READ_UNMAPPED
        else:
            raise AssertionError(kwargs)
    assert lookup((8, 5), CANVAS) == lookup((8, 5), CANVAS, False) == (9, 13, 0, CANVAS)
    assert lookup((8, 5)) == (0, 0, 0, STUB + 64)
    print(
        "Original fault reproduced. Lab lookup reached object creation. Existing canvas and other contexts unchanged."
    )
