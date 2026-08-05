# Notes & Explanations

Reference-style write-up of the "why" behind decisions and findings -
separate from `PROGRESS_LOG.md`, which tracks *what changed* chronologically.
This is the *reasoning*, organized by topic instead of by date, so it's
findable later without scrolling through session history. Updated whenever
something worth remembering gets explained.

---

## Why isn't telnet "just a socket" - or is it?

It already is. `fgcore/network/telnet_client.py` opens a plain TCP socket
directly (`socket.create_connection`) and speaks FlightGear's own
line-based `get`/`set` property protocol over it. "Telnet" is just what
FlightGear calls that protocol - it's not the OS telnet client, and there's
no heavyweight layer sitting between us and the socket. There's nothing to
swap out to "use a socket instead."

## Can we get 0ms latency?

No - not literally. Every round trip over a socket costs something, even
on loopback (127.0.0.1). What's actually achievable is removing every bit
of delay that's *ours*, and being honest about what's left over:

- `TelnetPropertyClient.set()` has a **fixed, deterministic 150ms wait**
  after every call (`_drain_pending(quiet_for=0.15)` in `telnet_client.py`).
  This is 100% our own code, not FlightGear or the network - confirmed by
  benchmarking (see below). It exists to catch a stray reply FlightGear
  might send after a `set`, so it doesn't corrupt the next `get`'s read.
  Candidate for shortening (not done yet - see PROGRESS_LOG's open items).
- `get()` has no artificial padding - its round-trip time is real network +
  FlightGear's own processing time, whatever that is. Measure it with
  `scripts/benchmark_telnet.py` against real FlightGear.
- The KAP 140 engage sequence (`engage_kap140_heading`/`_altitude` in
  `controller.py`) adds its own deliberate 400ms wait
  (`_KAP140_ACTIVATE_SETTLE_SEC`) when activating the panel from standby -
  required because FlightGear's own `kap140-proprules.xml` debounces the
  AP button for 0.25s, so we wait a bit longer than that to be safe.

## Why didn't Heading Hold actually turn the aircraft?

The user's aircraft (c172p) has a **Bendix/King KAP 140** autopilot
overlay, not just FlightGear's generic autopilot. The generic lock
property (`/autopilot/locks/heading`) may not be read by the KAP 140's own
control logic at all, or worse, can actively fight it for control of the
same surfaces - this was confirmed as the cause of the aircraft turning
continuously instead of leveling out after Fly To engaged the generic lock.

Real property paths for the KAP 140 (reverse-engineered from FlightGear's
own `Aircraft/c172p/Models/Interior/Panel/Instruments/kap140/{kap140-dlg.xml,
kap140-proprules.xml}`, since there's no official telnet-facing docs for
aircraft-specific autopilots): panel state machine at
`/autopilot/kap140/panel/state` (6 = active, 5 = standby), mode selection
at `/autopilot/kap140/settings/lateral-mode` / `vertical-mode`, activated
via a debounced button-press property. See `controller.py`'s KAP140_*
constants for the full set and the reasoning comment above them.

**Not yet confirmed live** that this actually moves the control surfaces -
next test should watch `/autopilot/kap140/panel/state` and
`/autopilot/internal/logic/*-active` via the Custom Property panel right
after triggering it.

## Why did telemetry never show up with real FlightGear?

Root cause was an invalid XML comment in
`fgcore/protocol/telemetry_protocol.xml`: it contained the literal text
`--generic=socket,out,...` inside a `<!-- -->` comment, and a double
hyphen is illegal anywhere inside an XML comment per spec. FlightGear's
strict parser (expat) rejected the whole file, so the UDP telemetry
channel was never created - not a bind error, not a malformed packet,
just nothing being sent at all, which is why our app never logged anything
useful about it either.

Found precisely (not guessed) by reading the user's own FlightGear log at
`%APPDATA%\flightgear.org\fgfs.log`, which pointed at the exact line and
column. Lesson: when telnet/network debugging on our side turns up nothing,
FlightGear's own log is the next place to look, since it has visibility we
don't.

## Why did the KAP 140 show "FAIL"?

FlightGear-side, not app-side: the KAP 140 only completes its power-on
self-test once `/autopilot/kap140/powered` goes true, which needs the
aircraft's battery/avionics master switches on. A cold-and-dark start (the
FlightGear default) leaves it permanently in the failed state.

Fixed by adding `--altitude=3000 --vc=100 --heading=270` to the launch
flags (see README) - starting airborne makes `Aircraft/c172p/Nasal/c172p.nas`
run its own full startup sequence (`state_manager()`) automatically,
powering everything on and starting the engine, so the KAP 140 passes its
self-test without any manual switch-flipping in the cockpit.

## FlightGear paths on this machine (for reference)

- **Program:** `G:\Flight gear\folder 1\FlightGear 2024.1\bin` (this
  install has no bundled data folder - it only works pointed at the
  separate data folder below via `--fg-root` / the launcher's root field)
- **Data (FG_ROOT):** `G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1`
- **FlightGear's own logs:** `%APPDATA%\flightgear.org\fgfs.log` (current)
  and `fgfs_0.log` through `fgfs_10.log` (rotated older sessions)
- **Launcher settings:** `%APPDATA%\flightgear.org\FlightGear\FlightGear_2024.1.ini`
  (this is where the configured `--fg-root` and extra launch flags actually
  live - useful to check directly if something launched isn't behaving as
  the visible launcher UI suggests)
