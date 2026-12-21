# Two local Dolphin clients on macOS

For public matches, follow [Play Ranked on a Wii](RANKED.md). This page
covers private testing with dummy accounts. Keep real account files out
of the Lab and use the dedicated production installer for public play.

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

## Local result capture

The reporting build records Ranked setup, game start, game result and set
completion on the existing Lab log stream. Only the numeric suffix of the
local match ID and numeric result fields are included. No account data or
replays are uploaded. A one-byte set completion transfer still has two
readable bytes because EXI.c synchronizes the command's full request size.

For a wired Wii run, start the lobby with --ranked and finish the set
normally. Wait for the verification line before starting another search.
The Mac compares the ordered Wii reports with the Dolphin log and the saved
replays. It marks a missing packet or an abnormal finish unverified. This
is a diagnostic check over UDP, with no retry or authoritative rating
service. It cannot decide a disconnect or a disputed game.

Run the checker with --legacy only for recordings predating Wii result
capture. Without that flag, the absence of result events fails the check.
The Mac self-test supplies a synthetic game result at 360 frames and an
abnormal set ending. It does not claim a completed set.

```sh
python3 tools/sweep/test_lab_reports.py
python3 tools/sweep/check_lab_reports.py --legacy build/mac/bridge-EXAMPLE
```

### Wii results on 2026-12-19

One wired Lab Reports session completed two consecutive sets. P2 (Wii)
won 2–0 and 2–1. Strict validation passed for both sets. The Wii sent all
17 expected events, including two normal set endings. All five Dolphin
replays matched the Wii's stages, characters, costumes and starting seeds.
The Wii reported zero differences in 11,463 frame checksum comparisons.
This covers normal finishes against a local bot. No official server was
contacted. Abandonment and disconnect handling still need hardware tests.

## Dolphin 3.7.0 compatibility check (2026-12-19)

Run the Ranked self-test above. It checks the actual queue join from each
sandboxed client against the loopback case of the
[3.7.0 protocol](https://github.com/project-slippi/slippi-rust-extensions/blob/934f373d3cbcbca9ea3ceb68b53bda875c96abfb/matchmaking/src/protocol.rs).
Both clients sent the expected eight top-level fields, user field names,
mode 0, an empty search code, version 3.7.0, and their respective local
ports and host candidates. The fixed loopback checks apply only to this
self-test. Do not apply them to LAN or internet addresses. No join request
or credential is stored by this check.

This does not verify production authentication, entitlement, NAT traversal,
or acceptance of a third-party client. The upstream
[service test](https://github.com/project-slippi/slippi-rust-extensions/blob/934f373d3cbcbca9ea3ceb68b53bda875c96abfb/matchmaking/tests/live_service.rs)
expects a developer-provided service. Keep the Lab on dummy accounts.

The two hardware sets verified the seven numeric game outcome fields and
the sequence of status reports. Compared with the upstream
[report types](https://github.com/project-slippi/slippi-rust-extensions/blob/934f373d3cbcbca9ea3ceb68b53bda875c96abfb/game-reporter/src/types.rs)
and [report queue](https://github.com/project-slippi/slippi-rust-extensions/blob/934f373d3cbcbca9ea3ceb68b53bda875c96abfb/game-reporter/src/queue.rs),
the Lab log still lacks the four player records and disc hash. No server
acknowledgements, retries or conditional replay uploads are implemented.
Next compare each slot's type, damage, ending stocks, fighter, costume,
initial stocks and percent with Dolphin locally. Keep player identity
mapping local to the dummy lobby. Separately test interrupted-game state
exchange, abandonment and match-quality termination before evaluating
live readiness.

## Manual Wii transport check

Use a card with the Lab assets already installed. This separate app uses
the kernel's IOS DNS and TCP calls, BearSSL, and WebSocket upgrade on a
wired Wii. The build replaces the queue worker in a disposable container,
skips account loading, and omits the WebSocket text sender. No local lobby
or bot runs during this check. The Mac only receives numeric diagnostics.

```sh
sh tools/sweep/build_wii_lab.sh "$(ipconfig getifaddr en0)" --transport
python3 tools/manual/package_wii_transport.py
python3 -u tools/manual/receive_wii_transport.py "${WII_IP:?set WII_IP}"
```

Copy only the new directory under `build/wii-lab/transport/sd/apps` into
the card's apps directory. The destination for logs is fixed at build time.
Launch SlippWii Transport, choose Melee, select Online → Ranked, choose a
character and press Start once. This triggers a single production connection
per launch. The result uses Slippi's existing error message box, including
on success. Look for `PASS TLS and HTTP 101`. Leave the game open briefly
so the Mac can receive the result on UDP 51450. A pass says nothing about
account eligibility, queue acceptance or ratings.

## Local result submission

After a normal private set, run the following against the bridge directory
printed by the lobby.

```sh
python3 tools/sweep/lab_result_submission.py build/mac/bridge-EXAMPLE
```

The command compares the four Wii player records for each game with Dolphin
before sending game and status payloads to a loopback HTTP fixture. The
fixture acknowledges the reports, returns a temporary error once after it
records game one, and asks for that game's gzip-compressed Dolphin replay.
The report uses a dummy identity, play key and disc hash. This checks the
request sequence, retries, and requested upload on the Mac. The Wii still
supplies its data through the Lab log stream. Wii HTTPS submission and Wii
replay upload are separate implementation work.

Use `--legacy-players` for the archived hardware sets recorded before the
Wii captured per-player stats. This uses Dolphin's player stats while still
requiring the original Wii game and set events.

The first fresh Lab Results run passed strict validation. Wii P2 won 2–0.
All eight Wii player records matched Dolphin across two games. The local
receiver accepted two game reports and five status updates, including
normal completion. The Mac retried Game 1 after the simulated HTTP 503
and verified the requested Dolphin replay upload byte for byte.

### Direct report delivery from the Wii

Run the private lobby with `--ranked --direct-reports` and finish a set
normally. After the console returns to character selection, it sends the
captured EXI reports over TCP to the same private Mac address used for
Lab logs, on port 43181. The receiver stores the first batch and
deliberately closes before acknowledging it. It acknowledges only an
identical retry and compares the stored bytes with the Wii's independent
diagnostic trace. The ordinary set checker also verifies those diagnostics
against Dolphin and the replays.

This is a bounded Lab transport for normal best-of-three sets. It sends
raw report events without credentials, uses one batch at a time, and
gives up after three attempts. The test does not exercise the official
result API or replay upload from Wii storage.

The first direct Wii hardware run passed. The console delivered seven
records from a normal 2–0 set. The Mac stored one batch, dropped the first
acknowledgment, and acknowledged the identical retry. The captured batch
matched the console's diagnostic trace and the game results agreed with
Dolphin's logs and replays.

The combined traffic-loss and reporting run passed on the wired Wii. After
the relay stopped forwarding gameplay in both directions, the Wii detected
the loss and returned to idle. A new search paired and finished 2–0 for
Dolphin. The Mac verified the seven directly delivered records, acknowledged
one identical retry, and submitted two games and five statuses to the local
fixture using the captured Wii bytes. The replay upload used Dolphin's file.
This tested local recovery and requeue, without production adjudication.

The manual Ranked forfeit test was skipped after the Wii player reported
that L + R + A + Start had no effect in Ranked. The player confirmed the
shortcut works in Unranked. Deliberate Ranked forfeits remain unverified.

Both Wii-generated replays from the moderate-network run were recovered
from the Wii's USB drive. Each matched its direct report by match ID, game
index, stage and result. The Mac then submitted the game and status reports
and uploaded Game 1's Wii replay to the loopback fixture on request. The
fixture verified the decompressed bytes against the original Wii file.
This covers the console's replay format and association with result data.
The HTTP upload ran on the Mac.

### Direct HTTPS report test

The separate HTTPS Lab build uses the Wii's BearSSL and IOS TCP stack to
send captured game and status records after returning to character
select. It connects to the private Mac on port 43182 with a build-time
test root and dummy Lab account. The fixture simulates HTTP 503 after
accepting Game 1 and checks that the retry has the same payload. It
compares the received sequence and player stats against Dolphin and the
Wii diagnostics. This test uses a dummy disc hash.

The fixture replies without requesting an upload. Streaming an actual Wii
replay still requires associating a closed replay with the report and
feeding it into the uploader as gzip data. Production reporting and
queueing remain separate.

Run the lobby with `--wii-ip "$WII_IP" --ranked --https-reports`. Give the
Wii time to send the reports at character select before starting another
search.

Use `--rank-refresh` with that command for a single set that also checks
the rank before and after reporting. In the HTTPS Lab build, wait on
Ranked character select until the dummy rating of 1550.0 appears, then
start searching. After the set, wait for 1610.0. The same private HTTPS
fixture serves both ratings with a 750 ms response delay and changes the
rating after accepting the completion report. Note whether the buzz
occurs before the first rating, while reporting, or when 1610.0 appears.
The harness checks for both successful lookups in the Wii log.

The first local rank load reproduced the pause before matchmaking. The Wii
logged a 1,073 ms read at byte offset `0x4e360000`. In the test ISO that
range is the 313,338-byte `PlMhNr.dat` archive (313,344 bytes with DMA
padding). The profile request finished successfully in 1,795 ms. Two
later visits to the same screen used the cached profile and did not log a
disc command over 500 ms. The first visit overlapped both operations, so
the local run has yet to isolate which one produced the audible pause.

The `--async-css` Lab build keeps the Online Play menu running on the
first Ranked selection while the prefetch thread reads `PlMhNr.dat` in
64 KiB chunks. The menu opens Ranked only after the kernel publishes the
complete archive. Backing out or changing the selection cancels the
transition. A failed read leaves the menu available and logs the failure.
Run the same `--https-reports --rank-refresh` lobby. From a fresh boot,
press A once and check that the transition completes on its own, that
audio continues while waiting, and that the first rating appears. Check
that `disc: background PlMhNr.dat ready` precedes the first rank query in
the Wii log. A second fresh boot can check canceling with B while the
read is pending.

In the first background-load run, `PlMhNr.dat` was ready at 53.007 s and
the first rank query arrived at 53.369 s. The pause recurred. The disc
command logged at 54.533 s took 908 ms and requested 16 KiB at
`0x4e3d8000`, inside `PlMhAJ.dat`. The next candidate reads the contiguous
range covering `PlMh.dat`, `PlMhNr.dat`, and `PlMhAJ.dat` and logs
`disc: background PlMh archives ready` when the whole range is available.
With the whole range cached, the next boot logged the ready message at
169.951 s and entered Ranked. The profile lookup failed in under 1 ms and
the Mac fixture did not receive an HTTP request. The Lab build now retries
connection failures twice with one second between attempts and logs the
connection result. A fresh Wii run is needed to check the lookup and the
audio together.

The successful retry build still buzzed. The archives were ready at
54.661 s and the first rank query arrived at 55.022 s. A 16 KiB read from
`menu01.hps` took 932 ms at 56.219 s, with no measured filesystem lock
wait. The rank request took 1,937 ms and returned HTTP 200 at 57.041 s.
The next Lab candidate starts the initial HTTPS lookup three seconds
after the first rank query. Compare whether the buzz stays with screen
entry or moves to the later request. Set submission and refresh still
use the previous ordering.

On the delayed run, character select opened without a pause or buzz.
The rank request began at 58.143 s and finished at 59.959 s. During
the request, a 32-byte read from `menu02.hps` waited 883 ms for the
filesystem lock and took less than 1 ms to read and copy. The player
heard the buzz before the rating appeared. The next Lab candidate keeps
the delay for comparison and runs profile and report HTTPS below the
threads that service the disc and can hold its lock. Long lock waits
also record the caller holding the lock when the disc request arrived.
With HTTPS at priority `0x18`, the Wii timed out on all three attempts.
The fixture received no profile request. Each attempt lasted 5.4–5.9 s
and returned `SO_TCP_TIMEOUT`. The next candidate uses `0x44`, just below
disc prefetch at `0x48`, and logs TCP and TLS setup times separately.

The first direct HTTPS hardware set passed. The Wii submitted two games
and five status events against the private TLS fixture. It retried Game 1
after HTTP 503, and the fixture accepted the identical retry without
counting a second game. Both sides agreed on the set and all 1,984 frame
checksum comparisons matched. The fixture did not request an upload.

### Stage screen load and audio

On the wired Wii, loading the 1,046,369-byte `GameSetup_gui.dat` archive
from storage took 522–548 ms in earlier runs. The EXI transfer holds
off game interrupts, which can repeat the last audio buffer.

The Ranked Lab build prioritizes this archive in the existing 6 MiB
RAM cache. The four Pokémon Stadium transformations retain first
priority. With the pinned archives, the ordinary stage-select archive
(`MnSlMap.usd`) falls back to storage.

With the original text canvas and the new preload, a three-game
private set completed. Each stage GUI load took 8 ms, all 4,581 frame
checksum comparisons matched, and the player heard no crashing noise.

The instruction-line rendering issue remains. The higher render link
did not fix the text and a test of that candidate hit a texture assertion
before Game 2. The candidate was removed. Separately, a prior run read
3,811,401 bytes of vanilla `MnSlChr.usd` when returning to character
select. The stage GUI preload does not change that disc read.
