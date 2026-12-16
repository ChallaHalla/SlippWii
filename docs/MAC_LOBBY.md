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
