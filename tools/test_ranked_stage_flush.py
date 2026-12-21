"""Run with python tools/test_ranked_stage_flush.py and the pinned bootloader."""
import unittest

from build_online_boot import BOOTLOADER, flush_ranked_stage_read


class RankedStageFlush(unittest.TestCase):
    def setUp(self):
        self.boot = BOOTLOADER.read_bytes()
        self.start = self.boot.index(bytes.fromhex("c20055f00000002c")) + 8

    def test_only_transfer_hook_changes(self):
        new = flush_ranked_stage_read(self.boot)
        start = self.start
        self.assertEqual(len(new), len(self.boot) + 16)
        self.assertEqual(new[:start - 4], self.boot[:start - 4])
        self.assertEqual(int.from_bytes(new[start - 4:start], "big"), 46)
        self.assertEqual(new[start:start + 48], self.boot[start:start + 48])
        self.assertEqual(new[start + 64:], self.boot[start + 48:])

    def test_rejects_unknown_or_duplicate_hook(self):
        changed = bytearray(self.boot)
        changed[self.start + 56] ^= 1
        for data in (changed, self.boot * 2, flush_ranked_stage_read(self.boot)):
            with self.assertRaises(ValueError):
                flush_ranked_stage_read(data)

    def test_cache_line_selection(self):
        try:
            import unicorn as uc
            from unicorn import ppc_const as reg
        except ImportError:
            self.skipTest("Install unicorn for the PowerPC instruction test")
        cpu = uc.Uc(uc.UC_ARCH_PPC, uc.UC_MODE_32 | uc.UC_MODE_BIG_ENDIAN)
        cpu.mem_map(0x80000000, 0x200000)
        pc = 0x80001000
        start = self.start + 48
        cpu.mem_write(pc, flush_ranked_stage_read(self.boot)[start:start + 52])
        offsets = []

        def record(cpu, address, size, _):
            offsets.append(cpu.reg_read(reg.UC_PPC_REG_3))

        cpu.hook_add(uc.UC_HOOK_CODE, record, begin=pc + 28, end=pc + 28)
        for mode, length, flush in ((0, 1046369, True), (0, 1046368, False),
                                    (0, 1046370, False), (0, 32, False),
                                    (1, 33, True), (1, 1046369, True)):
            with self.subTest(mode=mode, length=length):
                offsets.clear()
                cpu.reg_write(reg.UC_PPC_REG_29, length)
                cpu.reg_write(reg.UC_PPC_REG_30, 0x80010000)
                cpu.reg_write(reg.UC_PPC_REG_31, mode)
                cpu.emu_start(pc, pc + 52, count=150000)
                self.assertEqual(cpu.reg_read(reg.UC_PPC_REG_PC), pc + 52)
                self.assertEqual(offsets, list(range(0, length, 32)) if flush else [])


if __name__ == "__main__":
    unittest.main()
