"""Exercise SlippiCSS's visibility branch with the two 0xE3 profiles."""

import struct

import unicorn as uc
from mac_lobby import LAB
from unicorn import ppc_const as reg


def check_visibility():
    css = (LAB.parent / "wii-lab/sd/slipplab/files/SlippiCSS.dat").read_bytes()
    # Immediately after the 16-byte read and free. Stop before any relocated
    # globals or external calls. r29 points to the rank response pointer.
    code = css[0x2724:0x2738]
    assert code[:4] == bytes.fromhex("815d0000")
    for visible in [0, 1, 2, 3]:
        cpu = uc.Uc(uc.UC_ARCH_PPC, uc.UC_MODE_PPC32 | uc.UC_MODE_BIG_ENDIAN)
        cpu.mem_map(0x80000000, 0x10000)
        cpu.mem_write(0x80002724, code)
        cpu.mem_write(0x80001000, struct.pack(">I", 0x80001100))
        cpu.mem_write(
            0x80001100, struct.pack(">BBBfIfb", visible, 1, 8, 1550, 20, 0, 0)
        )
        cpu.reg_write(reg.UC_PPC_REG_29, 0x80001000)
        cpu.emu_start(0x80002724, 0x80002738, count=5)
        expected = 0x80002738 if visible & 1 else 0x8000281C
        assert cpu.reg_read(reg.UC_PPC_REG_PC) == expected


if __name__ == "__main__":
    check_visibility()
    print("SlippiCSS enters rank display only with local visibility enabled")
