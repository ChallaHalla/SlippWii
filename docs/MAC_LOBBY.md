# Two local Dolphin clients on macOS

This test runs the installed Slippi Dolphin 3.7.0 twice with fresh home and User
directories. The matchmaking server binds to loopback. The macOS sandbox restricts
both clients to local networking and denies access to the usual Dolphin account
folder. Keep these restrictions in place. The server accepts only two dummy
identities on UDP ports 41101 and 41102. Run one test at a time.

The first run needs Docker Desktop, the existing devkitPro image used by
build_mac_bots.sh, Python 3.14 and Xcode command line tools. For screenshots,
allow screen capture for the terminal running the test. From the lab root run

```sh
python3 -m venv build/mac/venv
build/mac/venv/bin/python -m pip install websockets==17.4
sh tools/sweep/build_mac_bots.sh
swiftc tools/sweep/mac_window.swift -o build/mac/window
export SLIPPWII_ISO="$HOME/ISOs/Super Smash Bros. Melee (v1.02).iso"
build/mac/venv/bin/python tools/sweep/mac_lobby.py --screenshots
build/mac/venv/bin/python tools/sweep/mac_lobby.py --ranked --screenshots
```

Each run prints its output directory under build/mac. Screenshots capture
P1's window when visible. The test closes both processes after its observation
period and checks both logs for connection success and frame 150. Ranked also
requires game_setup_1 and game_start_1. A missing rank is expected because the
lab has no rank service. This tests the first game only. Menu inputs are timed
and a strike may time out. Check the images for the actual sequence.

Neither client is the Wii kernel. This establishes a Dolphin reference for
future Wii tests. There is no official matchmaking, result submission or rating
verification. This loopback server cannot accept a Wii over the LAN.

## Dolphin against the SlippWii client

After the setup above, run these from the lab root. The first command builds
BearSSL if needed, then compiles the PC test client with Apple Clang.

```sh
sh Nintendont/kernel/slippi_online/tests/pc/build_mac.sh
python3 tools/sweep/test_mac_peer.py
build/mac/venv/bin/python tools/sweep/mac_lobby.py --wii-client --screenshots
build/mac/venv/bin/python tools/sweep/mac_lobby.py --wii-client --ranked --screenshots
```

P1 runs Dolphin. P2 runs SlippWii's client, WebSocket, ENet and EXI code with
macOS threads and sockets. The test uses a fresh dummy card, loopback only
and a Mac-only build flag. The normal Wii build still refuses Ranked.

The driver sends 0xB5 and 0xB4 as Fox and polls 0xB3 for the ready flags,
ports and match ID. Both tests require Dolphin to log the connection and
opponent selection. The Ranked test continues through the first 360 input
frames. It reads setup steps 0, 2 and 4 through 0xC1 and sends steps 1 and 3
through 0xC0. The driver checks a partial overwrite and a short write, applies
the final stage and characters through 0xBF, and reads 0xB3 twice. To try
different strikes, prefix the Ranked command with `SO_LAB_ALT_STRIKES=1`.

Only Dolphin runs Melee. P2 issues 0xB0 input polls in lockstep at delay 2
with scripted X presses. It has no simulated game state to checksum. In the
run directory, compare `card/buttons.csv` with Dolphin's replay in `replays/`.
The harness verifies the stage, characters, colors, initial seed and each
player's physical button bits against the final replay events. P1's received
buttons correspond to the current frame. P2's sent buttons are applied after
the configured delay. The comparison excludes analog inputs and frames after
the scripted sequence. Dolphin can stall at the rollback limit as the peer
exits. The test does not measure pacing, rollback correctness, synchronization
of two game engines, game results or a complete set.

## Private set test with a wired Wii on a private LAN

Use the separate lab checkout. The Mac needs the Dolphin installation, Melee
1.02 ISO, bot files and peer above, Pillow in the virtual environment, both
pinned assembly checkouts, and Docker. The build expects the local
`replay-libogc` and `replay-ppc-rules` directories under
`../SlippWii/.toolchain` or `$SLIPPWII_TOOLCHAIN`. It stages the changes in a
disposable container. Rebuild and recopy if the Mac's LAN address changes.
Use the interface on the Wii's network in place of en0 if needed.

```sh
sh tools/sweep/build_wii_lab.sh "$(ipconfig getifaddr en0)"
build/mac/venv/bin/python tools/sweep/package_wii_lab.py
build/mac/venv/bin/python tools/sweep/wii_lobby.py --selftest --ranked --screenshots
```

The self-test uses the native Mac peer and verifies 360 frames of buttons
against Dolphin's replay. It bypasses the Wii executable and physical LAN.
Copy the two folders `apps/SlippWii-Lab` and `slipplab` from
`build/wii-lab/sd` to the same paths on the card. Keep the supplied dummy
user. Leave the regular app and account alone. Use your existing Melee 1.02
game. Eject the card and insert it in the Wii.

Set WII_IP to the wired Wii's IPv4 address and run this on the Mac.

```sh
build/mac/venv/bin/python tools/sweep/wii_lobby.py --wii-ip "${WII_IP:?set WII_IP}" --ranked --screenshots
```

The Mac listens on TCP 43180 for the queue and UDP 41104 and 51450 for
game traffic and logs. Keep these on the LAN. No router port forwarding is
needed. Wait for the P2 prompt. Open SlippWii Lab in the Homebrew Channel,
pick Melee and check for LAB#002. Stop if a personal account appears.
Open Online → Ranked. Before searching, check that SlippWii Lab shows
Gold 2 with a rating of 1550.0. This is a fixed sample for LAB#002. The
Lab kernel sends the native SlippiCSS screen a 16-byte 0xE3 response
with local visibility, 20 updates and zero changes. It never fetches a
personal rating. Check that Unranked still looks the same and that the
sample remains unchanged after a set. The Mac peer checks the bytes
before searching but cannot verify the rendered Wii screen.

Start searching in Ranked. Dolphin starts
automatically as P1. Follow the stage prompts and play through the first
countdown. Check for movement on both displays. After game one, follow the ban, counterpick and character prompts.
Look for game_setup_2 followed by game_start_2 in P1.log, plus a second
game on the Wii and the same stage and characters in the replay. Stop
with Ctrl-C after the set. Restart both sides for another attempt.
The lab has no public matchmaking, rating or disconnect recovery.

The printed build/mac/bridge-* directory holds Mac screenshots, P1.log,
the replay if saved, and P2.log if diagnostics arrive from the Wii. Look for
both queue joins, UDP in both directions and game_start_1 in P1.log.
The hardware run has no simulated button trace. Check the Wii screen too.

### First Wii run and stage menu regression test

The first hardware attempt matched both players and exchanged selections.
Dolphin reached game_setup_1. The Wii logged a DSI at 803a5b24 with DAR
0000000a, r28 zero, LR 803a6780 and caller 80bef4a4 after loading
GameSetup_gui.dat. The font and canvas index were both zero. The first
lookup read the canvas before checking for a null pointer.

The lab package appends a Gecko hook assembled from lab_canvas.s. Only
in online minor scene 5 with an empty list and font and index zero does it
supply a temporary record with zero rendering parameters. To exercise the
faulting instructions with address zero unmapped, install unicorn in the
Mac virtual environment and run the following after building.

```sh
build/mac/venv/bin/python tools/sweep/test_lab_canvas.py
```

The check stops at object creation. On the Wii verify the stage icons,
text, cursor and strikes on both displays, then check for game_start_1.
The ordinary Mac self-test uses a simulated P2 that skips the Wii UI.


### Wii game two

After the canvas change the Wii played game one through a stock finish.
Its log compared 3,571 frame checksums with zero differences. Dolphin
reported game_setup_2, then the ban stalled. The lab handler ignored
preparation whenever last_frame was nonzero, including after game one.

A full 0xBD game report now reopens preparation until the next game starts.
The input frame counter stays intact for the final polls. The normal
first-frame reset clears the preparation queue. Stage 3 (Stadium) is
accepted as a counterpick. All changes are confined to the lab build.
The Mac peer tests a ban and Stadium overwrite before and after a synthetic
report following 360 input frames. This verifies the command handler only.
The wired test reached the counterpick crash described below.

### Counterpick crash after the ban

The next wired run finished game one with 2,993 matching frame checksums,
sent setup steps 0 and 2 and received P1's stage 28 selection. The Wii then
reported a DSI at 80bf41c4 reading address 0x20, before sending 0xBF.
GameSetup.dat was loaded at 80bedae0. In its five-icon loop the first
object pointer was null. The disconnect came about 15 seconds later.

The private package now replaces 72 bytes at file offset 0x66b4 in its
copy of GameSetup.dat. The patch checks both pointers, treating absent
icons as excluded. It preserves the stage ID lookup and explicit pick.
The original files in the Mac installation and pinned cache stay unchanged.

Run `build/mac/venv/bin/python tools/sweep/test_lab_counterpick.py` after
packaging. The test uses the installed original and the staged menu,
synthetic icon lists and selections, and the register layout from the
Wii crash. It checks the original fault, five opening outcomes and 768
game-two and game-three cases through creation of the 0xBF and 0xB5
commands. It skips network writes. Verify both consoles display the
same game-two stage, characters and colors, and check the frame checksums
after play.

### Completed wired tests, 2026-12-15

With both menu fixes, a two-game set completed on Battlefield and Final
Destination with zero differences in 2,278 frame checks. A fresh lobby then
completed a three-game set with both counterpick roles. Dolphin's three
replays matched the Wii log for stages, character IDs, colors and seeds.

| Stage | Winner | Stocks left | Wii ping | Matching checks | Wii stalls at rollback limit |
|---|---|---:|---:|---:|---:|
| Battlefield | Dolphin | 4 | 7.7 ms | 728/728 | 53 |
| Pokémon Stadium | Wii | 3 | 7.0 ms | 3,252/3,252 | 0 |
| Dream Land | Dolphin | 4 | 6.7 ms | 831/831 | 0 |

Dolphin logged set completion and the Wii returned to idle. Game one
included a 733 ms wait at frame 11. These are functional results on a
private LAN with a bot. No comparison against main was run. The lobby
retains the occupied seats after cleanup, so restart it before a new set.

### Deferred CRT input latency comparison (2026-12-15)

Resume after private set testing. The player noticed a difference from
regular SlippWii. With matched settings the stationary Unranked run
(build/mac/bridge-n2654cdr) stayed at step 0 for 76 seconds with no rollback
restores. The active bot previously finished at step 1. Neither run
measured controller read to video refresh.

- Keep the current app on the card until the test. Back it up before
  temporarily installing build/wii-lab/latency/boot.dol. Check the Mac IP
  first. Rebuild if needed with
  `sh tools/sweep/build_wii_lab.sh "$(ipconfig getifaddr en0)" --latency`.
  The probe omits the ping display. See tools/latency/README.md.
- Use the same controller, CRT, stage, characters and one-frame online
  delay. Compare offline, idle Unranked, active Unranked and private
  Ranked. Start fresh for each condition to avoid opponent timing history.
  Repeat with at least two seeds and a matched main baseline.
- Sample isolated presses of A, X, Y and shield about once per second for
  two minutes per run. Confirm LAT and LATx lines are collected. Run
  `python3 tools/latency/analyze.py build/mac/bridge-RUN/P2.log` per run.
  Compare median and p90, polling phase, refreshes, repeats and jumps.
  Separate measured read-to-retrace from estimated physical latency.
- Restore and verify the normal Lab executable afterward.

## Hardware checkpoint and report checks

The first rank build stopped at “Checking storage devices” on the test Wii.
The previous build started again, and the build with startup progress
messages reached character selection and showed the sample rank. The cause
of the hang is still unknown. The Lab staging script retains those messages.
The separate settings layout was tested in emulation. Confirm the spacing
and cursor reach on a CRT after installing it.

For a completed two-player set, pass a single bridge directory per set. The
checker compares Dolphin's event order and results with replay placements
and the Wii's logged frame counts and stages. It verified six local sets
(13 games). It rejects incomplete games, tiebreaks and nonstandard endings
until those cases have their own checks. It does not submit results.

```sh
build/mac/venv/bin/python tools/sweep/test_lab_settings.py build/wii-lab/g_online_boot.bin
python3 tools/sweep/check_lab_reports.py build/mac/bridge-EXAMPLE
```
