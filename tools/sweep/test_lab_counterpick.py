"""Exercise the actual lab menu's 0xBF packet builder in PPC32 emulation."""

import struct

import unicorn as uc
from mac_lobby import APP, LAB
from unicorn import ppc_const as reg

BASE = 0x80BEDAE0  # Wii load address in the game-two crash log
SP = 0x804EEA40
PACKET = 0x80D93980
ROOT = BASE + 0x16A0
STAGES = (31, 8, 28, 32, 2, 3)
ORIGINAL = (APP / "Contents/Resources/Sys/GameFiles/GALE01/GameSetup.dat").read_bytes()
PATCHED = (LAB.parent / "wii-lab/sd/slipplab/files/GameSetup.dat").read_bytes()


def run(data, icons, steps, expect_fault=False, game=1):
    cpu = uc.Uc(uc.UC_ARCH_PPC, uc.UC_MODE_PPC32 | uc.UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0x80400000, 0x100000)
    cpu.mem_map(0x80B00000, 0x300000)
    write = cpu.mem_write

    def word(addr, value):
        write(addr, struct.pack(">I", value))

    write(BASE, data)
    # Resolve the table address and the game state pointer as the scene loader does.
    table = ROOT + 0x5B08
    write(0x80BF40D2, struct.pack(">H", (table + 0x8000) >> 16))
    write(0x80BF40DA, struct.pack(">H", table & 65535))
    slot = ROOT + 0x600
    state = 0x80D10000
    entries = state + 0x100
    write(0x80BF41DE, struct.pack(">H", slot & 65535))
    word(slot, state)
    word(state + 0x24, entries)
    word(state + 0x28, len(steps))
    word(state + 0x64, state + 0x900)
    write(state + 0x901, struct.pack(">H", game))
    write(0x80BF4332, struct.pack(">H", slot & 65535))
    word(state + 0xA0, state + 0x800)
    write(state + 0x803, b"\x01")
    for i, icon in enumerate(icons):
        if icon is None:
            continue
        obj = state + 0x1000 + i * 0x100
        word(state + 0x6C + i * 4, obj)
        if icon:
            word(obj + 0x20, obj + 0x40)
            word(obj + 0x54, STAGES.index(icon) + 2)
    for i, (player, kind, values) in enumerate(steps):
        row = entries + i * 0x38
        write(row, bytes([player]))
        word(row + 4, kind)
        word(row + 8, len(values))
        write(row + (0x32 if kind < 3 else 0x30), bytes(values))
    for n, v in [
        (1, SP),
        (3, PACKET),
        (24, slot),
        (25, SP + 4),
        (26, SP + 4),
        (29, (slot + 0x8000) & 0xFFFF0000),
        (31, 0),
    ]:
        cpu.reg_write(getattr(reg, "UC_PPC_REG_" + str(n)), v)
    faults = []

    def fault(cpu, access, address, size, value, context):
        faults.append((cpu.reg_read(reg.UC_PPC_REG_PC), address))
        return False

    cpu.hook_add(uc.UC_HOOK_MEM_READ_UNMAPPED, fault)
    try:
        cpu.emu_start(0x80BF4194, 0x80BF432C, count=2000)
    except uc.UcError:
        if expect_fault and faults == [(0x80BF41C4, 0x20)]:
            return
        raise
    assert not expect_fault and cpu.reg_read(reg.UC_PPC_REG_PC) == 0x80BF432C
    result = bytes(cpu.mem_read(PACKET, 15))
    # Skip the EXI write and provide the allocator's return value. Exercise
    # GameSetup's actual second command up to (but excluding) its send.
    cpu.emu_start(0x80BF4330, 0x80BF4384 if game == 1 else 0x80BF434C, count=10)
    if game == 1:
        assert cpu.reg_read(reg.UC_PPC_REG_PC) == 0x80BF4384
    else:
        assert cpu.reg_read(reg.UC_PPC_REG_PC) == 0x80BF434C
        assert cpu.reg_read(reg.UC_PPC_REG_3) == 9
        cpu.reg_write(reg.UC_PPC_REG_3, PACKET + 0x40)
        cpu.emu_start(0x80BF4350, 0x80BF437C, count=16)
        assert cpu.reg_read(reg.UC_PPC_REG_4) == 9
        assert bytes(cpu.mem_read(PACKET + 0x40, 9)) == bytes(
            [0xB5, 0, 20, 2, 1, 0, result[2], 1, 0]
        )
    return result


if __name__ == "__main__":
    assert len(ORIGINAL) == len(PATCHED)
    assert (
        ORIGINAL[:0x66B4] == PATCHED[:0x66B4] and ORIGINAL[0x66FC:] == PATCHED[0x66FC:]
    )
    chars = [(1, 3, [20, 2]), (0, 4, [8, 0])]

    def packet(stage):
        return bytes([0xBF, 0, stage, 1, 8, 0, 1, 20, 2, 0, 0, 0, 0, 0, 0])

    def picks(stage):
        return [(1, 1, [32]), (0, 2, [stage]), *chars]

    run(ORIGINAL, [None] * 5, picks(28), True)
    print("Reproduced the original fault at 80bf41c4 reading 0x20")
    for stage in STAGES[:5]:
        bans = [x for x in STAGES[:5] if x != stage]
        opener = chars + [(0, 1, bans[:1]), (1, 1, bans[1:3]), (0, 1, bans[3:])]
        assert (
            run(PATCHED, STAGES[:5], opener)
            == run(ORIGINAL, STAGES[:5], opener)
            == packet(stage)
        )
    for stage in STAGES:
        for missing in (None, 0):
            for mask in range(32):
                icons = [
                    s if mask & (1 << i) else missing for i, s in enumerate(STAGES[:5])
                ]
                for game in (2, 3):
                    assert run(PATCHED, icons, picks(stage), game=game) == packet(stage)
    print(
        "Five opener results unchanged. 768 counterpick cases (games 2 and 3) produced the expected stage, characters and colors."
    )
