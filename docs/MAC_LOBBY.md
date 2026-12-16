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
opponent selection. Ranked also requires game_setup_1 and four distinct
stage strikes. For this test only, the driver calls the netplay preparation
functions directly. It receives steps 0, 2 and 4 from Dolphin, and sends 1
and 3. It ends after stage selection. There is no Melee instance on P2 and
no claim of synchronized gameplay or reporting. The next step is to drive
preparation through the game's EXI commands and apply the final selections.
