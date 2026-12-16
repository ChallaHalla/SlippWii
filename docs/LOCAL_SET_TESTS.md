# Local set tests

From the repository root on macOS or Linux with a C compiler installed, run

```sh
sh Nintendont/kernel/slippi_online/tests/run_local_set.sh
sh Nintendont/kernel/slippi_online/tests/run_tests.sh
```

The first command uses two in-memory netplay contexts and dummy identities.
It builds join messages, parses fixed match replies and replaces ENet delivery
with a memory copy. The kernel sends and reads preparation packets (0x85),
clears the step queue on game start and exchanges recovery state (0x86).
The test also delivers incomplete packets. No account file, server or Wii is used.

The six possible best-of-three win sequences cover 16 scripted games. A test-only
scorer checks matching reports, rejects duplicates and stops on a simulated
disconnect. The game winners, selection order and disconnect are supplied by the
test. The scorer does not model official disconnect adjudication or ratings.

This does not run the menu, EXI device, real network transport or result service.
The shipping Ranked restriction remains in place. The next integration test
should drive the game-facing commands with a fake game and verify both clients'
results against an independent local receiver. Use dummy accounts throughout.
