# Towards Ranked

Use `online-works` as the base branch for Ranked feature work on this fork.

## Wii stage selection after game 1

Both production Ranked builds flush the destination before the EXI read
of the 1,046,369-byte stage menu archive. The check uses transfer size,
so another read of the same length also gets the flush. The ordinary
release boot codes stay unchanged.

On the Wii, after a Battlefield loss, the same texture loaded with
repeat bytes 32/32 hex before game 1 and 00/00 on counterpick. With
the flush and Lab logging, two sets completed three counterpicks with
the expected texture values. One set repeated the original opening
strikes. The logs do not identify the writer. Verify on hardware without
the probes, including a bot-first private set with Falco losing to Mario
on Battlefield after striking Dream Land and Yoshi's Story.

Run `python tools/test_ranked_stage_flush.py` with Unicorn installed to
check the patched PowerPC loop. This counts cache instructions and
does not model the Wii's CPU cache.

## Production integration on this fork

Contributors can develop and test Ranked directly against Slippi's production services
without first coordinating with the Slippi team. Service rules, version checks, account
eligibility and any refusal from the service still apply.

- Keep the Lab lobby, bots, automated tests and synthetic reports on private servers.
  Leave the Lab's dummy identity and destination checks intact.
- Run production checks separately. Start with a verified TLS and WebSocket connection
  without credentials. Record what was tested and distinguish transport, authentication,
  queue acceptance, gameplay and result acceptance.
- Use the player's own eligible account for live play. Only an intentional player search
  should enter the public queue. Never submit simulated results or queue a bot.
  Keep play keys out of diagnostics and local proxies.
- Before a rated set, verify complete result reporting and interruption handling locally
  so an opponent is not left with an unresolved match.

The regular release still disables Ranked. The Lab has played private sets and verified
normal result events locally. See [Mac and Wii tests](MAC_LOBBY.md) for current evidence.

## Production transport checks (2026-12-19)

The Mac opened a verified WebSocket to the production matchmaking service over TLS 1.3
and received HTTP 101. It closed without sending any application messages. A separate
TLS-only check with Python and OpenSSL restricted to TLS 1.2, P-256, the six roots in
`tools/make_tls_roots.py` and the suites in `so_tls.c` verified the hostname and chain
and negotiated ECDHE-RSA-CHACHA20-POLY1305. Neither check used an account.

The console result below verifies the same production endpoint through Wii hardware.
Account eligibility, Ranked queue acceptance and result submission remain unverified.

### Manual Mac check with SlippWii's own transport

The build command compiles the kernel's `so_tls.c`, `so_ws.c`, `so_ws_frame.c`
and formatting code against the host BearSSL library. macOS supplies DNS,
TCP, timers, memory and entropy. The tool has no account reader, matching
logic or user-selectable destination. Running the executable without the
explicit flag exits before DNS. Keep the second command out of automation.

```sh
sh tools/manual/build_slippi_transport.sh
build/mac/slippi-transport --production-handshake
```

One run connected in 14 ms, completed the TLS 1.2 handshake in 80 ms
(suite 0xCCA8) and received HTTP 101 from the production queue. The
client sent a WebSocket close frame without sending a join. These are
single Mac observations, not Wii timing measurements. The current
`so_ws_open` checks the HTTP status. It does not validate the server's
WebSocket accept header. This run only establishes that the server
accepted the upgrade request.

In the queue protocol, a fresh client sends its identity with the join
request. A successful join can lead straight to a match. Do not use a
join followed by immediate cancellation as an account-only check.

### Wii hardware check

SlippWii Transport passed on a wired Wii. The Mac received the console's
diagnostics confirming a 24 ms TCP connection, a 461 ms BearSSL TLS 1.2
handshake (suite 0xCCA8, BearSSL error 0), and HTTP 101 from Slippi's
production matchmaking service. The console closed after the upgrade
without authenticating or entering the queue.

## Historical assessment (November 2026)

The following notes describe an earlier client. The kernel now supports TLS and WebSocket
matchmaking, and the Lab implements stage selection and a sample rank display.

## What a guest owes the host

SlippWii is not Slippi's client, and its players meet Slippi's players. From what the Slippi team
has said in public about third-party clients, four things matter to them:

1. **A client that Slippi has moved on from must stop queueing.** A Slippi update may break a
   third-party client, and players would blame Slippi for the result.
2. **A client should say what it is**, so that Slippi can tell its games from Dolphin's.
3. **It must effectively never desync.**
4. **Its opponents must not get a worse game** than against Slippi Dolphin.

## Built (2026-11-13)

| Rule | What SlippWii does | Tested |
|---|---|---|
| Slippi's version gate | The Slippi version a build speaks (3.6.4) is compiled in: `app_version` in `config.ini` no longer changes it against Slippi's server. When the server turns the version away and names a newer one, that is kept on the card, the game is told "update required" (as Slippi Dolphin answers itself: the menu locks the online modes), and no search is sent again until a SlippWii for that version is installed. The menu's *Update* and *Exit* then go back to the Homebrew Channel, where SlippWii is updated. | `tools/test_online_gates.py` (the client built for Windows, against a server that turns 3.6.4 away): the lock, across a restart, and its lifting. On the Wii: `run_sweep.py --mm-turns-away 3.6.5`, then `--kernel test_latest_keep=1` |
| A client's name | Slippi's matchmaking has no field for one, in 3.6.4's `create-ticket` or in the `join` of Slippi's development source. Two forms are ready and off (`SO_CLIENT_NAME_MODE`): a `client` key (`"SlippWii/1.5.1"`), or build metadata after the version (`"3.6.4+slippwii.1.5.1"`). | Unit tests; `test_online_gates.py` |
| Wired only | A search is refused when the connection chosen in the Wii's settings is a wireless one and the link's state does not say wired (both read from IOS). | `test_online_gates.py`; on the Wii with `--kernel test_wifi=1` (the search refused, nothing sent). A console really on Wi-Fi: one check by hand, open |
| Slippi's match quality rule | Counted by the kernel for every game and written to its log (`so_mq.c`); scored for the PC opponent by `tools/sweep/match_quality.py`. | Unit tests against the rule in doubles (14000 intervals); the tool against the kernel (`--selftest`, 7000 intervals); on the Wii |

Which form of the name Slippi wants, if any, is theirs to say. A guess cannot be tried without
their server, and a wrong one could stop every SlippWii from being paired.

## Slippi's own yardstick

Slippi's development source (`slippi-rust-extensions`, `match-quality`; read 2026-11-13) ends a
Ranked match in play by a debt each client keeps of what it sees itself:

- Every 150 frames (2.5 s) from frame 120, three signals are judged: the interval's real time (10%,
  50%, 75% over), the average rollback depth (how far the game ran ahead of the opponent's newest
  input: 2, 3, 4.75 frames; Slippi's note: about 105, 140 and 200 ms of ping at 2 delay frames) and
  halts at the 7-frame rollback limit (an event of 5 passes or more, or shorter ones).
- The worst of the three counts: mild +4, bad +8, severe +15, a halt event +9, shorter halts +3; a
  healthy interval -1. At 30 the match is ended as "poor performance", for both players, and
  reported to Slippi's server. Other modes only log that a Ranked match would have been ended.

Which Slippi release carries it is not known here. It makes two questions answerable with numbers:

- **Does a PC player's Dolphin judge a game against a Wii as it would the same game against a PC?**
  `ab.py` plays the same games through the same simulated connection against a second Dolphin and
  against the Wii; its table has the PC player's depth, unhealthy intervals and debt.
- **Would a Wii end matches a PC would not?** The Wii's own count, in its log.

A player's rollback depth is set by the ping and by that player's *own* delay (Slippi's time sync
lines the players up by their pads' frames, which carry the delay). So a Wii that raises its own
delay makes its own rollbacks shallower, which is what its CPU needs at a high ping. It does not
make the PC player's shallower.

## Measured

2026-11-13 and 14, one Wii (wired) against Slippi Dolphin 3.6.4 on one PC, through a relay that
plays a connection (one-way delay, jitter, loss; ping is about twice the delay plus the jitter).
Both players are bots with random inputs, which change far more often than a person's: about 20
to 35 rollbacks a second at these pings. Delay 2 on both sides. One page of this for people outside
the project: [SLIPPI_GUEST_REPORT.md](SLIPPI_GUEST_REPORT.md).

### It stays in sync

| Run | Build | Games | Replays identical, frame for frame | Desyncs, crashes, hangs |
|---|---|---|---|---|
| Overnight, 7 hours (`soak-20261114-002227.md`): 110 games each at about 33, 65, 95 and 128 ms (the last with 1% loss) | 0fb3fc2 | 440 | 440 | 0 |
| The evening before, 2 hours (`soak-20261113-180354.md`): 30 games each at the same four | d92a1af | 120 | 120 | 0 |
| The comparisons below (the Wii as a player's: no replay stream to compare) | both | 110 | not compared | 0 by Slippi's own checksums |

672 games in all (2 more in a check of the exit), none with a line of trouble in the Wii's log.

### What the PC player gets: against a PC, against the Wii

The PC player's own Dolphin, by Slippi's rule (`match_quality.py`), 10 games a row
(`ab-20261113-162100.md` on d92a1af, `ab-20261113-221847.md` on 0fb3fc2; the two builds' netcode
is the same). Depth: how many frames the game ran ahead of the opponent's newest input, averaged.
An interval is unhealthy from 2.0.

| Ping, about | Depth against a PC | Against the Wii | Unhealthy intervals against a PC | Against the Wii |
|---|---|---|---|---|
| 33 ms | 0.00 | 0.00 | 0 of 147 | 0 of 150 |
| 65 ms | 0.33, 0.52 | 0.67, 0.72 | 0 of 342 | 0 of 297 |
| 71 ms | 0.88 | 0.95 | 0 of 213 | 0 of 150 |
| 77 ms | 0.99 | 0.95 | 0 of 222 | 0 of 146 |
| 83 ms | 1.00 | 0.98 | 0 of 223 | 0 of 144 |
| 89 ms | 1.01 | 1.05 | 0 of 227 | 0 of 149 |
| 95 ms | 1.14, 1.11 | 1.54, 1.47 | 0 of 434 | 0 of 298 |
| 128 ms, 1% loss | 2.26 | 2.58 | 204 of 227 | 146 of 147 |
| 158 ms, 1% loss | 3.05 | 3.41 | 279 of 279 | 148 of 148 |

- **A Wii opponent costs the PC player about a tenth of a frame of rollback depth.** Over the six
  connections from 65 to 95 ms, which step across one whole frame of delay, the depth averages
  0.92 against a PC and 1.02 against the Wii: what 3 ms more ping would do. The cause is known
  and measured by the relay (`tools/sweep/input_lateness.py`, and the "later by" column of
  `ab.py`): the Wii's input for a frame reaches its opponent 1 to 3 ms later than
  a PC's would (the Wii's network time in and out; by our reading Slippi's time sync shares it
  between the two players, as the Wii's own depth is up by about as much).
- **A single row can show more or less than that.** Depth counts whole frames, so it moves in
  steps as the ping grows: a connection that sits a millisecond or two under a step shows nearly
  all of the Wii's 1 to 3 ms as depth (65 and 95 ms above, 0.2 to 0.4 frames), one that sits past
  it shows none (77 and 83 ms). The same row also moves by about 0.2 from one run to another
  (65 ms against a PC: 0.33 and 0.52). The average over a frame is the number.
- **Slippi's rule draws its own line near 105 ms of ping at 2 delay frames**, whoever the
  opponent is: at 128 ms two PCs fail it too (a depth of 2 or more adds 4 to the debt each 2.5
  seconds; 30 ends the match). Against a Wii the line is a few milliseconds of ping lower.
- **Before "GO"** the PC waits 3 to 6 frames in the frozen countdown while the Wii finishes
  loading (18 at the lowest ping), against 0 to 2 with a PC. Slippi's rule leaves that stretch
  out, and nobody can move in it.

The overnight games give the same picture with more games (110 a connection, about 67 minutes
of play each; the PC player's score against the Wii): depth 0.00, 0.79, 1.59 and 2.59 at 33, 65,
95 and 128 ms; unhealthy intervals 0 of 1617, 0 of 1636, 4 of 1620 (highest debt 4 of 30) and
1596 of 1606.

### What the Wii's own count says

The kernel keeps the same debt for the Wii's side of every game and writes it to its log. In the
440 overnight games:

| Ping, about | The Wii's depth | Unhealthy intervals | By speed | By halts | By depth | Games past the limit |
|---|---|---|---|---|---|---|
| 33 ms | 0.00 | 0 of 1609 | 0 | 0 | 0 | 0 of 110 |
| 65 ms | 0.53 | 0 of 1630 | 0 | 0 | 0 | 0 of 110 |
| 95 ms | 1.43 | 25 of 1611 | 0 | 0 | 25 (mild) | 0 of 110 (highest debt 7 of 30) |
| 128 ms, 1% loss | 2.34 | 1470 of 1596 | 0 | 0 | 1437 mild, 33 bad | 107 of 110 |

By the two signals that are about the machine and not the connection, the console was never at
fault: no interval ran 10% over its time, and the game never halted at the 7-frame rollback
limit. Everything unhealthy came from depth, at the pings where a PC's game is unhealthy too.

## Open

- **The Wii at a high ping.** Its rollbacks cost it more than a frame from about 120 ms of ping:
  its own picture is then less smooth, and its inputs reach the opponent unevenly (at 158 ms one
  in ten a whole frame late). Slippi's rule does not see that as slowness (the Wii keeps its
  speed), and at those pings the rule ends a 2-delay match between two PCs as well; it is the
  Wii player's cost first.
- **The 1 to 3 ms.** The Wii's network time in and out is the whole measured difference for its
  opponent. Shortening it would close the gap; nothing has been tried yet.
- **A console really on Wi-Fi**: the refusal has been tested with a test switch and on the values a
  wired console reports. One start with the Wii set to a wireless connection is still to be seen.
- **Field numbers.** The diagnostic log now carries Slippi's judgement of every game; no player's
  log has been collected yet. Everything above is one console, one PC, a simulated connection
  and bots: not the internet, and not Slippi's servers.
- **Consoles not seen.** On the console tested both readings say wired (the chosen connection's
  flags `a7`, the link's state 3). A Wii U's Wii mode has not been looked at; a console whose
  settings cannot be read is not refused.

## What Ranked itself needs (not built)

- **Game set-up between the games of a set** (stage strikes and picks): EXI `0xBF`, `0xC0`, `0xC1`
  and netplay packet `0x85` (docs/EXI_DEVICE_SPEC.md).
- **Reporting results** to Slippi's server for every game and at a set's end, with the exchange
  that settles a disconnect or a desync (`0xC2`, `0xC4`, packet `0x86`). This is HTTPS, from the
  kernel, during play. The loader has TLS (for updates); the kernel has none, and its code region
  has about 7 KB free.
- **The rank**, fetched and shown.
- **Ending a match by the rule above**, with the disconnect reason the opponent's client shows.
- Slippi's development source also has a **new matchmaking service**, a WebSocket over TLS
  (`wss://matchmaking.slippi.gg/v1/queue`, with STUN). When Slippi moves to it, a SlippWii without
  TLS in play cannot queue in any mode. So TLS in the kernel is on the path whatever happens to
  Ranked.

The original test plan used a local server. The current fork policy is above.

### Ranked HTTP transport work

The kernel has a report request encoder, acknowledgment parser, and a
bounded HTTPS POST/PUT helper over the existing BearSSL stream. The helper
handles length-framed replies and basic chunked replies. It streams a
prepared gzip source for upload. Host tests covered fragmented headers and
bodies, an empty upload acknowledgment, a temporary HTTP failure, and
rejection of truncated or ambiguous responses.

The helper has not been connected to a Wii reporting worker. The worker
still needs to own the shared TCP stream, handle retry after a transient
failure, and supply the closed replay as gzip data. A full Wii run remains
pending.

### Experimental production app

The standalone production build uses its own `slipprnk` directory and
the release Slippi queue. Its installer copies the existing Launcher
account directly to SD after checking the Melee image against the hash
compiled into the reporter. The account is excluded from build outputs.

This version sends the captured game and status reports at character
select after the set. If the service asks for a replay, it looks for a
closed file on the secondary drive whose header matches the set, game and
tiebreak. It streams the file as gzip to the supported Google Storage
host. That production path has compiled successfully. Production
matchmaking acceptance, live result processing and the requested upload
are still unverified. Keep the replay drive attached and leave the
console at character select after the first set so it can finish reporting.

On the first live Wii run, the player reported that production Ranked
paired them with an opponent, that they completed the set, and that it
appeared in their Slippi profile's Ranked history. This confirms queue
acceptance, gameplay and a recorded set on the user's console. Profile
history alone does not identify which client reports Slippi accepted or
whether it requested a Wii replay. Those details still need the Wii logs.

### Rank display on the Wii

The stage-striking badges use the two ranks supplied in the official
matchmaking response, in controller-port order. The rank payload is
available during counterpicking as well as the opener. Unknown rank
records are hidden and incomplete placements use Slippi's unranked icon.

Character select uses the same profile lookup as Dolphin 3.7.0. The
console asks for the profile when the screen requests rank data and
refreshes it after reporting a set. The profile request uses the user's
ID over TLS and sends no play key. The UI shows the rating supplied by
the profile service. It does not yet show per-set rating changes or a
placement number. The private Lab may still use its clearly identified
sample rank.

Mac checks covered tier thresholds, port order, placement counts, a
missing rank, and a profile response for the wrong player. The production
profile endpoint returned the expected fields with the Wii's TLS 1.2
roots and suites in a Mac check. Rendering on a wired Wii remains to be
verified.

### Follow-up after the rank preview

The Mac preview used Slippi Dolphin, loopback matchmaking, and two dummy
profiles. It showed the local Gold 2 badge, division, and rating on ranked
character select, and Gold 2 and Platinum 2 badges on stage striking.
The two screenshots are in `Downloads/SlippWii Rank Preview` on the Mac.

The updated production build accepts Ranked, Unranked, Direct, Teams,
and Party. A host check exercised the production search gate and join
request for all five modes. The loopback Unranked test paired the Wii
client with Dolphin. Both host unit configurations passed 842 checks
each, and the production Wii build completed.

The Mac has `Downloads/SlippWii Ranked - All Online Modes.zip`, which
contains the replacement `apps/SlippWii-Ranked/boot.dol` for the existing
SD installation. The SD card was absent when the package was made.
Preserve the installed `slipprnk` directory and account file.

1. Install the updated `boot.dol` and check a public Unranked queue from
   the Wii. Check a Direct match, a Teams lobby, and a Party game with
   human peers. Automated tests use local matchmaking and dummy accounts.
2. In Ranked on Wii, check the local badge and rating on character select,
   both badges during the opener and a counterpick, and the refreshed
   rating after the set reports. Check the Wii logs for its report and any
   replay upload requested by the service. The earlier set was visible in
   profile history, which does not identify the reporting client.
3. Compare the audio and time to character select after the last game on
   the same Wii and SD card with the all-modes ZIP above and the new
   character-select cache build.
   The player described a crash-like sound. In an earlier private Ranked
   test, 2.309 seconds elapsed between the result report and the Slippi
   character-select GUI load. Eight game reads of `MnSlChr.usd` accounted
   for 3,811,424 of 3,835,744 requested disc bytes in that interval.
   The cache loads this archive at boot so those reads can use RAM.
   Enable Diagnostic Log for both builds and repeat with at least two
   sets per build. Check the updated build's log with
   `rg -F 'disc: kept MnSlChr.usd in RAM' /Volumes/"YOUR SD"/slipprnk/logs/log-*.txt`
   (substitute the mounted card's name). The audio and timing still need
   Wii measurements. Stage-striking instruction text still needs a fix.
   See [Stage screen load and audio](MAC_LOBBY.md#stage-screen-load-and-audio).

In the follow-up Wii run, the kernel logged 3,811,424 bytes of
`MnSlChr.usd` cached at boot. The player still heard the buzz when the
rank first appeared and after the set. The automatic disc report captured
a 554 ms command for 53,536 bytes early in the boot, but ended before the
set. A separate report from the previous build recorded a 500 ms command
for 237,792 bytes during submission. All logged HTTPS requests in that
submission returned HTTP 200, and the batch finished on its first attempt.
The rank lookup and submissions run on the network thread, and the game's
rank query returns the status already in memory.

With Diagnostic Log enabled, the next build records disc offsets and
separate filesystem lock and read/copy times for reads taking at least
50 ms. It also records when each rank lookup finishes. Keep logging on
through the first rank display and the post-set refresh so one log covers
both sounds. After the refresh, return to the Homebrew Channel to let the
log finish writing.
