# Play Ranked on a Wii

**Use SlippWii Ranked from the `online-works` branch.** This experimental
app connects to Slippi's public service. A search can pair you with a real
opponent and affect your rating. For private tests, use [SlippWii Lab](MAC_LOBBY.md).

| Homebrew Channel app | What it does | Data folder |
|---|---|---|
| **SlippWii Ranked** | Public Ranked, Unranked, Direct, Teams and Party | `SD:/slipprnk/` |
| SlippWii | Standard release with Ranked disabled | `SD:/slippwii/` |
| SlippWii Lab | Private test server and dummy accounts | `SD:/slipplab/` |

Already set up? [Start a set](#start-a-set) or [update an existing install](#update-an-existing-install).

## What you need

- **Console and controls.** A Wii with the Homebrew Channel, IOS58 and a
  working GameCube controller. The tested setup uses a Wii with GameCube
  ports. Wii U's vWii is unverified.
- **Wired internet.** Connect a [Wii-compatible USB LAN adapter](../README.md#what-you-need)
  to your router by Ethernet. Configure and test the wired connection in
  Wii Settings → Internet → Connection Settings. The client refuses Wi-Fi.
- **Game and SD card.** Use a writable FAT32 SD card with room for the app,
  generated menu files and your own unmodified, uncompressed NTSC 1.02
  Melee ISO (`GALE01`, revision 2). The installer checks the exact path
  `SD:/games/Melee/game.iso` and compares its MD5 with the build. Use the
  same image to build, install and play.
- **Replay storage.** With the game on SD, put a writable Wii-compatible
  FAT32 USB drive with free space in the other USB port. Connect both
  drives before booting. The production loader enables Slippi Replays.
  The service can ask the Wii for a replay when it reports a game. A
  successful queue alone does not verify that replay saving works.
- **Account.** Sign in to [Slippi Launcher](https://slippi.gg/downloads)
  with your own account, launch netplay once and check that the account
  has Ranked access when you plan to play. Slippi controls eligibility
  and version checks. You need your private `user.json`, including the
  play key. Never paste its contents into an issue or include it in a ZIP.
- **Ranked software.** Use a complete matching Ranked installation, or
  [build and install from source on a Mac](#build-and-install-from-source-on-a-mac).
  The standard release ZIP and its account copier target the standard app.

Once installed, the Wii connects directly. You can turn off the computer.
No local server, Dolphin opponent on your LAN, Lucky Stats key, Priiloader
or diagnostic logging is required for public play.

## First install

If you have a complete Ranked package for your image, verify its expected
ISO hash against your dump. Copy its
`apps/SlippWii-Ranked/` and `slipprnk/` folders to the SD root. Add your
own Launcher `user.json` to `slipprnk/`. Common source locations are
`~/Library/Application Support/com.project-slippi.dolphin/Slippi/user.json`
on macOS and `%APPDATA%\Slippi Launcher\netplay\User\Slippi\user.json`
on Windows. If you have only a replacement
`boot.dol`, use the source installer for a first install.

Check the layout before ejecting. Keep the two folders from the same build.

```text
SD:/
  apps/SlippWii-Ranked/
    boot.dol
    icon.png
    meta.xml
  games/Melee/game.iso
  slipprnk/
    user.json
    netplay.gct
    files/
    patches/
      manifest.txt
      GameSetup_gui.dat.link
      ...
```

The source installer creates the app and data folders and copies the
account for you. The Wii generates additional menu files on first launch.
Let it finish. Keep the SD card and USB drive connected.

## Start a set

1. Open **Homebrew Channel → SlippWii Ranked**. Check the name at the top
   of the loader and confirm your account is selected. If necessary, press
   **B** at the game list and open **Slippi Settings → Slippi Account**.
2. Check **Slippi Replays** is on and the secondary drive has free space.
   Use **L** or **R** to change settings pages.
3. Select the verified **Melee** image on SD. On a new setup, play an
   offline game and check for a new `.slp` in `USB:/Slippi/` after a
   clean exit. Reconnect the drive before restarting the app.
4. Open **Online Play → Ranked**.
   Give the profile time to load. Unfinished placements can show an
   unranked icon. Search only when you're ready to play a full set.
5. After the last game, stay on character select with the network and
   drives connected while the Wii reports the result and refreshes your
   rating. Wait for any **Result Pending** message to clear. If the result
   is unclear, check your Slippi history before queuing again.

## Update an existing install

Ranked updates are manual. The **Ranked production** menu row does
not download updates. Back up the existing Ranked app and data privately.
For a compatible app-only update using the same ISO and menu files, replace
only `SD:/apps/SlippWii-Ranked/boot.dol`. Preserve `slipprnk/` and
`slipprnk_nincfg.bin`. If the build changes the menu assets, install the
matching full package. The source installer refuses to overwrite either
Ranked folder. Move both to a private backup first if reinstalling.

## Troubleshooting

| Symptom | Check |
|---|---|
| No Ranked option or a sample rating | Check the Homebrew app name and the two Ranked folders above. Lab ratings are fixtures. |
| No account or wrong name | Check `slipprnk/user.json` and the selected account. A standard SlippWii login stays in its own folder. |
| Wired LAN error or no connection | Test the Wii's wired connection. Check the Ethernet cable and adapter. |
| Client update required or search refused | Verify current access in Launcher. Use a compatible Ranked build if Slippi requires a newer version. |
| Missing replay or pending result | Keep the Wii connected. Check USB free space and replay files. A changed rating alone cannot confirm a requested replay upload. |
| Stage selection freezes after game 1 | Record the build, stage, strike order, characters and winner. Save the [Ranked logs](TROUBLESHOOTING.md#ranked-on-online-works) privately before retrying. |

## Build and install from source on a Mac

These steps are for a fresh install from this fork. With Git installed,
get the source below or use an existing `online-works` checkout. Run the
remaining commands from the repository root. They do not queue a match.

```sh
git clone --branch online-works https://github.com/ChallaHalla/SlippWii.git
cd SlippWii
```

1. Install Git, Python 3.14 and Docker Desktop with Linux AMD64 support.
   Check out [both pinned assembly repositories](BUILDING.md#building-slippwii)
   beside `tools/`. Install the matching Slippi Dolphin 3.7.0 through
   Launcher. The packager verifies the hashes of the code and game files
   in the app. An incompatible Launcher update can fail that check.
2. **Prepare the Wii toolchain.** The Mac script requires an existing
   toolchain directory with `replay-libogc/include/`,
   `replay-libogc/lib/wii/libogc.a` and `replay-ppc-rules/` containing
   `base_rules`, `base_tools` and `wii_rules`. These are external build
   inputs. A fresh clone and the Docker image alone are insufficient.
   The Windows toolchain fetcher does not create this layout.
3. Set the paths below. Point `SD` at the mounted volume, not its
   `apps` folder. Adjust the account path if Launcher stores it elsewhere.
   The example reads the ISO directly from the prepared card.

```sh
export SD="/Volumes/YOUR SD"
export SLIPPWII_ISO="$SD/games/Melee/game.iso"
export SLIPPI_DOLPHIN_APP="$HOME/Library/Application Support/Slippi Launcher/netplay/Slippi Dolphin.app"
export SLIPPWII_TOOLCHAIN="$PWD/.toolchain"
ACCOUNT="$HOME/Library/Application Support/com.project-slippi.dolphin/Slippi/user.json"
```

4. Prepare the build inputs. The reference NTSC 1.02 image used here
   has MD5 `0e63d4223b01d9aba596259dc155a174`. The build embeds the
   image hash in reports. If your image differs, verify your dump before
   proceeding. Do not substitute a different image's hash.

```sh
python3.14 -m venv build/mac/venv
build/mac/venv/bin/python -m pip install websockets==17.4 Pillow
docker pull --platform linux/amd64 nikhilnarayana/devkitpro-slippi:7
mkdir -p build/wii-lab/production
md5 -q "$SLIPPWII_ISO" > build/wii-lab/production/iso-md5.txt
cat build/wii-lab/production/iso-md5.txt
```

5. Build the production app with background character-select loading.
   The shared build script requires a private IPv4 address. Substitute
   your active interface for `en0` if needed. Production uses Slippi's
   servers. The address is only a build-script input here.

```sh
sh tools/sweep/build_wii_lab.sh "$(ipconfig getifaddr en0)" --production-async-css
```

6. After a successful build, confirm that `$SD` is the intended SD
   volume and already has an `apps/` directory. Create that directory
   on the card if needed. Run the installer in the same shell.

```sh
build/mac/venv/bin/python tools/manual/install_ranked_wii.py "$SD" "$ACCOUNT"
```

Wait for `Verified 22 files for SlippWii Ranked` with this revision,
then eject the card in Finder. The
installer checks the embedded production kernel and the SD image, copies
the account directly to SD and reads back the installed files. Keep the
account out of the repository. The compiled app alone is at
`build/wii-lab/production/boot.dol`.

See [Ranked readiness](RANKED_READINESS.md) for hardware evidence and
remaining reporting checks.
