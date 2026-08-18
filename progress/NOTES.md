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

- ~~`TelnetPropertyClient.set()` has a **fixed, deterministic 150ms wait**
  after every call~~ **Resolved session 14:** `_drain_pending` now reads
  until FlightGear's own dangling `"/> "` prompt terminator instead of a
  fixed quiet window, so `set()` returns as soon as the real reply
  arrives - benchmarked back down to match `get()`'s timing almost
  exactly against the dev simulator (both ~0.1ms/call). See PROGRESS_LOG
  session 14 and the entry below.
- `get()` has no artificial padding - its round-trip time is real network +
  FlightGear's own processing time, whatever that is. Measure it with
  `scripts/benchmark_telnet.py` against real FlightGear.
- The KAP 140 engage sequence (`engage_kap140_heading`/`_altitude` in
  `controller.py`) adds its own deliberate 400ms wait
  (`_KAP140_ACTIVATE_SETTLE_SEC`) when activating the panel from standby -
  required because FlightGear's own `kap140-proprules.xml` debounces the
  AP button for 0.25s, so we wait a bit longer than that to be safe.

## `set()`'s 150ms drain can still be too short under real FlightGear load

Found live (session 12) while verifying the airborne emitter script: a
burst of several `set()` calls in a row (writing lat/lon/altitude/heading
one property at a time), immediately followed by a `get()` on one of the
same properties, occasionally read back a stray reply from one of the
earlier `set()`s instead of the `get()`'s real answer (e.g. reading back
the literal text `"true"` where a float was expected) - `telnet_client.py`
raising `ValueError` trying to parse it as a number. This didn't show up
against `scripts/simulate_fg.py` in earlier sessions because the dev
simulator doesn't reproduce real FlightGear's variable reply timing under
load (this happened shortly after launch, with TerraSync and weather
subsystems still initializing).

Not fixed in `telnet_client.py` itself this session (worked around with a
retry-with-delay loop in the one-off verification script instead, not
shipped in the app) - flagged here as a real, reproducible edge case for
whoever next touches `_drain_pending`'s fixed 150ms window: either a
longer window, or (better) making `get()` itself tolerant of one stray
non-matching reply by discarding and re-reading, would remove the
possibility of this happening in any future feature that fires several
`set()` calls back-to-back (the existing KAP 140/autopilot code has
mostly avoided this so far by spacing calls out or not immediately
reading back what it just wrote).

**Update, session 13**: found (while building the property-tree browser)
that `_drain_pending()` was never actually discarding what it drained -
`_text_buffer` just kept accumulating it, silently prepended onto the
next real reply. Fixed by clearing `_text_buffer` after every drain (see
the `ls` entry below for the full writeup) - this may well have been the
actual root cause of the stray-reply symptom described above, not just a
window-length problem. Re-tested the exact "set() then immediate get()"
scenario against real FlightGear after the fix and it came back clean.
Not re-confirmed under the original heavier-load conditions (right after
launch, TerraSync/weather still initializing) that this entry was
originally found under, so the 150ms window itself is left as-is rather
than declared fully resolved - but the mechanism this entry blamed is now
understood more precisely.

**Update, session 14**: the 150ms window itself is now gone.
`_drain_pending` reads until it sees FlightGear's dangling `"/> "` prompt
(the module's own confirmed protocol notes: every reply - get/set/ls alike
- ends with one), the same definitive terminator `_read_line()`/
`_read_multiline()` already relied on, instead of guessing from a quiet
gap - so a delayed stray reply under load gets fully drained no matter how
late it arrives (bounded by the connection timeout, not a fixed 150ms),
which is exactly the class of bug this whole entry documents. Verified two
ways without real FlightGear available this session: a standalone test
with a fake server that delays the `set` reply 400ms (well past the old
window) confirmed an immediately-following `get()` still comes back
correct; `scripts/benchmark_telnet.py` against the dev simulator (updated
to actually send the `"/> "` prompt, which it hadn't been) showed `set()`
timing drop to match `get()`'s. Still wants one real-FlightGear
confirmation to fully close this out, same caveat as session 13's fix.

## SimGear property paths: index `[0]` is optional in `getPath()`

`getChild(name, 0, 1)` (the first indexed child of a repeated property
name) can be addressed as either `/parent/name` or `/parent/name[0]` -
both refer to the same node. `getPath()` on that node returns the shorter
form without the `[0]`. Found live (session 12) verifying
`flightcore_emitters.nas`: slot 0's linked `/models/model[0]/latitude-deg-prop`
read back as `/ai/models/flightcore-emitter/position/latitude-deg` (no
`[0]`), which looked like a bug in a naive string-equality check against
the literal `flightcore-emitter[0]` form - it isn't; both strings name the
identical property node. Worth remembering before assuming a property-path
comparison "not matching" means something didn't get created.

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

## The main aircraft never actually flew to a waypoint (session 16)

User's report: setting a waypoint on the map "doesn't follow through" -
the aircraft just keeps flying whatever heading it already had. Real bug,
confirmed by reading the code path start to finish: `_on_point_added`
(map right-click) and `_on_route_destination_set` (Route Manager) both
called `_set_active_target`, which only ever updated the Navigation
panel's live readout and the map's dashed target line - genuinely nothing
anywhere issued an autopilot command. `NavigationPanel`'s own class
docstring said "set via the map's 'Fly To' button", and `map_view.py` had
a comment about "the currently active navigation target (set by 'Fly To'
or a Route Manager destination)" - **no "Fly To" button exists anywhere in
the current code.** Both comments describe a feature, not the code as it
actually is.

Best guess at how this happened (not confirmed by digging through git
history, just consistent with what's here): the entry above this one
("Why didn't Heading Hold actually turn the aircraft?") describes a real,
previously-confirmed KAP140-vs-generic-lock conflict "after Fly To engaged
the generic lock" - meaning a "Fly To" button that actually engaged
something DID exist at some point. Session 9's commit history has an
entry "right-click add-waypoint/emitter with auto-activated routes" -
plausibly the point where adding a waypoint was changed to automatically
activate FlightGear's route manager (`set_route_active(True)`,
`_on_add_marker_to_route`) instead of requiring a separate manual Fly To
click, but the actual *steering* half (issuing a heading command) got
dropped in that refactor while the docstrings describing the old "Fly To
button" behavior never got updated to match. A silent regression, not
something that was ever intentionally removed.

**Fix**: `_set_active_target` (main_window.py) now engages Heading Bug
mode with the initial bearing to the target - the exact same
`set_axis_mode(HEADING_LOCK_PATH, "dg-heading-hold", HEADING_BUG_PATH,
bearing)` + `engage_kap140_heading(bearing)` call `AutopilotPanel`'s own
"Apply" button already makes (see the entry above - this reuses that same
KAP140-aware path rather than inventing a second one). `_on_sample` then
nudges `HEADING_BUG_PATH` toward the freshly computed live bearing every
~1 second (throttled via `_last_heading_bug_push_time`, not pushed on
every 10Hz telemetry sample) as the aircraft moves and gets closer - same
dead-reckoning "continuously pursue a bearing" pattern
`advance_along_route` already uses for airborne emitters chasing their own
waypoints, just applied here to the real aircraft's own autopilot instead
of a simulated one.

**Verification**: a logic test (fake autopilot object recording every
call) confirms `_on_point_added` now issues exactly one `set_axis_mode` +
one `engage_kap140_heading` call with the correct initial bearing, and
that subsequent `_on_sample` calls push a throttled, freshly-recomputed
`HEADING_BUG_PATH` update rather than spamming one every telemetry
sample. **Not yet confirmed with a real extended flight** - that would
mean watching the aircraft actually turn and hold a heading toward a
waypoint over real wall-clock time (this session's live FlightGear testing
budget went to the emitter model swap and the embedded-view resize fix
instead) - next real session with time for an extended flight should
place a waypoint and just watch it turn.

**Session 17 follow-up - did that real extended-flight test, found more.**
Launched real FlightGear, connected the actual `MainWindow` (not a mock),
placed a waypoint, and watched heading over real time via a second,
independent synchronous telnet connection polling KAP 140 diagnostics
alongside it. Two real findings, one fixed, one not, plus a third that
reframes the whole investigation:

1. **Fixed**: the KAP 140 panel was getting stuck at `panel/state == 4`
   forever. Root-caused by reading `Aircraft/c172p/Models/Interior/Panel/
   Instruments/kap140/kap140-proprules.xml` line by line (the same
   discipline this project's KAP140_* constants were originally reverse-
   engineered with): after the ~10-real-second self-test sequence (states
   0->1->2->3, timed at 4s/4s/2s via `state1-timer`/`state2-timer`/
   `state3-timer`), the `state4-5` filter decides between landing on state
   5 (standby, ready) directly, or state 4 - a "waiting for barometric
   setting confirmation" state that only applies when `/params/model == 3
   and not baro-tied`, which is true for this aircraft's KAP 140 config.
   Nothing in this project ever pressed `panel/button-baro`, so state 4
   was a dead end - `engage_kap140_heading`/`_altitude`'s existing state==5
   check never matched, silently. Confirmed live, twice: a manual
   synchronous test (no Qt, no async worker thread, just a raw telnet
   client with generous timeouts) that waits the real 14 seconds and
   presses the buttons by hand showed state going `4 -> [button-baro
   press] -> 5` exactly as the XML predicts. Fixed in
   `AutopilotController._kap140_activate` (presses baro before AP now) and
   `main_window.py`'s periodic Fly To tick (re-runs the *whole* engage
   sequence every ~1s instead of just the bare heading-bug property, so a
   too-early first attempt - fired the instant a waypoint is placed, very
   likely before self-test finishes on a freshly-launched aircraft - isn't
   the only chance it gets; cheap to repeat since `_kap140_activate` only
   sleeps on the one tick a transition actually fires).

2. **Found, not fixed**: state 5 doesn't reliably advance to 6 (active)
   either, even with the AP button pressed correctly (confirmed via the
   same manual test - state stayed at `'5'` after pressing button-ap and
   waiting past the documented 0.25s debounce). Reading the "AP on"
   filter's full enable condition (not just the button/debounce part
   quoted in `_kap140_activate`'s own comment) turned up one more
   requirement: `panel/state == panel/state-old`. Searching the whole file
   for what writes `state-old` turns up exactly two filters - a cold-reset
   (unpowered -> both state and state-old become 0) and one narrow
   disconnect-specific case (`ap-disc` handling, state==6 and
   state-old==5) - neither of which explains how `state-old` is supposed
   to catch up to 5 after a normal power-up sequence. Not root-caused
   before this session's time ran out; possibilities not yet checked: an
   alias defined in the included `kap140-config.xml` remapping some other
   property onto `state-old` (a grep for the literal property path would
   miss that), or a filter in a different file entirely (`kap140.xml`,
   `kap140-autopilot.xml`) that this session didn't read.

3. **The bigger finding, and probably the real story**: while diagnosing
   #2, the manual test also polled `/controls/flight/aileron` every
   second alongside heading/roll - it read exactly `0` for the entire
   24-second watch window, while heading did *complete, repeated
   360-degree rotations* (180 -> 152 -> ... -> 5.6 -> 344.7 -> ... wrapping
   around again and again) and roll swung between -25 and -46 degrees the
   whole time. Zero aileron input with sustained, repeated full rotation
   is not a controlled turn in any direction - it reads as an uncommanded
   spin the airframe itself is doing, independent of whether the KAP 140
   or the generic autopilot lock is active, on standby, or doing nothing
   at all. This showed up identically across every live test this session
   and the previous one (session 16's own first live test showed the same
   pattern before any KAP 140 diagnostics were added), regardless of
   which specific autopilot state the panel happened to be stuck in at
   the time - consistent with the rotation being caused by something
   entirely upstream of the autopilot. **Worth connecting to session
   15/16's own earlier note** ("Unattended flight isn't stable" - the
   c172p, launched airborne with no pilot input, drifted into an
   unrecoverable stall/spin within under a minute) - that may not have
   been "nobody was flying it" so much as "the launch sequence itself
   (`--altitude=3000 --vc=100 --heading=270` combined with c172p's own
   instant-start Nasal `state_manager()`) leaves the aircraft in a
   genuinely unstable initial state" - a hypothesis, not confirmed, but
   the aileron-stays-zero-while-it-spins observation is hard to explain
   any other way. **This is the real next investigation**, not further
   property-rules archaeology on the KAP 140 - ideally with eyes on the
   actual on-screen attitude indicator / external view (not telemetry
   numbers alone) to see directly what the airframe is doing from the
   first second after spawn, and whether it reproduces with a normal
   manual GUI launch (not just this session's scripted ones) or with
   different `--vc`/`--altitude` starting values.

**Addendum, same session - point 3 above narrowed down.** Re-ran the same
live test with the Jaguar instead (launched at 250kt instead of the
c172p's 100kt default - close to/below stall speed for a fast jet, which
would have confounded the result) - the Jaguar has no KAP140 at all (its
autopilot block is commented out in its own Systems file, so it falls
back to plain `generic-autopilot.xml`), isolating the core Fly To
mechanism from every KAP140 complication above. Result: heading climbed
smoothly and correctly toward the target the whole time watched (270 ->
283.5, roll building proportionally 0 -> 8.1 degrees like an actual
coordinated turn), nothing like the c172p's uncommanded zero-aileron
spins. Telemetry then went stale (same reading repeated for the rest of
the watch window - FlightGear itself appears to have hitched, not
crashed, no error surfaced) before the turn could be watched to
completion, but the meaningful part - correct-direction, physically
sane turn onset - is confirmed on real flight dynamics. **Read together,
this points at the c172p/KAP140 combination specifically** (most likely
the still-unsolved `state == state-old` gate from point 2) rather than
a general instability in how this app launches aircraft - point 3's
"maybe nothing is flying the plane at all" hypothesis looks less likely
now that a *different* aircraft, launched the same way, turned correctly.
Re-test the c172p once the state-old mystery is solved rather than
assuming the spin is launch-flags-related.

## Manually-set weather kept drifting back within seconds (session 18)

Building the Fuel & Weather tab's manual weather controls, the first live
test showed something odd: set `/environment/wind-speed-kt` to 22 via
telnet, read it back a moment later and got 12.3, then 15.3 a few seconds
after that - it was drifting toward some *other* target, not holding what
was just written. Same thing happened to visibility, temperature,
pressure, and cloud coverage - all set correctly, all drifted away within
5 seconds.

Root cause: `set_manual_weather` had only disabled
`/environment/realwx/enabled` (the real/live internet weather fetch).
That looked like the right property from reading FlightGear's own
`Nasal/weather_scenario.nas` - its "Manual input" scenario name looked
like the obvious match - but reading that scenario's actual body shows it
deliberately leaves `metar-updates-environment` **on**:

```
} else if( scenarioName == "Manual input" ) {
    setprop( "/environment/params/metar-updates-environment", 1 );
    setprop( "/environment/realwx/enabled", 0 );
    setprop( "/environment/config/enabled", 1 );
```

With `metar-updates-environment` on, FlightGear keeps continuously
interpolating `environment/*` from whatever METAR data is currently
loaded (fetched once before `realwx` was turned off, in this case) -
`realwx/enabled` only controls *fetching a new one*, not whether the
already-loaded one keeps driving the sim. The scenario that actually
matches "nothing should auto-adjust the weather, only what I explicitly
set" is the *"Disabled"* scenario a few lines up, which turns off all
three: `metar-updates-environment`, `realwx/enabled`, and
`environment/config/enabled` together.

Fixed and **verified twice, live**: the first run reproduced the drift
exactly as described above; the second run, with all three off, showed
wind/visibility/temperature/pressure/turbulence/cloud-coverage all
holding exactly the set value, confirmed stable after a 5-second wait.
Worth remembering for any future weather-related work: FlightGear's own
scenario *names* don't map onto what they sound like they do - read the
actual property writes in the scenario body, not just the label, before
trusting a match.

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

## Why the map switched from plate-carrée to Web Mercator (session 13)

The map's original projection (`_to_pixel`/`_to_latlon` in `map_view.py`,
sessions 1-12) was plain equirectangular/plate-carrée with a cosine-
latitude correction - simple, and fine for a single manually-bounded
custom image (India, in this app's case). It breaks down for real map
imagery: every standard tile provider (Esri, Google, Bing, OSM) publishes
imagery in Web Mercator, because that's the projection the imagery is
actually captured/tiled in at the source. Drawing those tiles under a
different projection would visibly warp them - increasingly so away from
the equator. Asked for "highest precision" world imagery that stays
accurate everywhere, the only real answer was switching the projection to
match, not fetching more single images.

The good news, confirmed by reading the whole file before touching
anything: everything downstream of the projection (markers, aircraft
icon, trail, target line, graticule, hit-testing) was already isolated
behind exactly two methods, `_to_pixel`/`_to_latlon` - keeping their
signatures identical meant the swap didn't touch any of that code. Only
the projection math itself, `reset_view`/`zoom_by` (reworked from "pixels
per degree" to a continuous zoom level, since Mercator's scale isn't
constant), and the scale bar needed real changes. See
`fgcore/mapping/web_mercator.py` for the actual formulas.

**Real thing worth remembering**: this sandbox turned out to have
internet access this session (checked directly, not assumed) - so the
new tile-fetch script and the tile-rendering code were both actually
live-verified with real downloaded imagery (58 real tiles fetched,
loaded, and confirmed rendering correctly via an offscreen screenshot),
not left as "untestable here" the way earlier sessions' network-dependent
features (`fetch_india_map.py`, `flightcore_emitters.nas`) sometimes had
to be until a later session confirmed connectivity. Worth checking for
real internet access before assuming a network-dependent feature can't be
verified this session.

## FlightGear won't instantiate a dynamically-added `/models/model[n]` model just because its properties are set (session 13)

Found live-testing whether the airborne emitter model actually renders:
it didn't, despite the property tree being completely correct (`active`,
lat/lon/altitude all wrote and read back exactly as written, confirmed
repeatedly). Root cause: setting `path`, `latitude-deg-prop`, etc. on a
`/models/model[n]` node is not, by itself, enough to make FlightGear's
model manager notice the new entry and actually load/instantiate it into
the 3D scene - those are just plain property writes, and the model
manager doesn't poll the whole `/models` subtree looking for changes.

The actual trigger, confirmed by reading FlightGear's own
`Nasal/tanker.nas` (which `flightcore_emitters.nas` was already modeled
on, but had missed this one line): create a `load` child node on the
model entry, then immediately remove it -
`model_node.getNode("load", 1).remove();`. That specific create-then-
remove cycle is what the model manager's listener actually watches for.
Nothing about this is discoverable from the property schema alone (there's
no documentation node explaining `load`'s purpose) - only from reading a
real working reference implementation line by line, which is exactly why
this project's own convention has been to ground new Nasal work in
FlightGear's actual shipped scripts rather than guessing at the API from
first principles.

**Verification status, session 13**: the fix (adding this line to
`flightcore_emitters.nas`) is installed and was relaunched against real
FlightGear, but a clean screenshot proving the model now actually renders
wasn't obtained before this session's testing time ran out - camera-aiming
via remote telnet control (no local screen access) made getting a
model into frame genuinely difficult, independent of whether the fix
itself works. Next real session: place an emitter close to the aircraft
and just look.

**Closed for real, session 15**: this "load" fix was correct all along -
confirmed by `ls`-ing `/ai/models` and `/models` over telnet and seeing all
8 `flightcore-emitter[N]` slots and all 8 linked `/models/model[N]` entries
present with the right `*-deg-prop` links, meaning the script really did
run. What was still wrong was the *model itself* -
`Models/Maritime/Misc/MarkerBuoy.xml` is a small maritime marker buoy, not
an aircraft; swapped to `Models/Aircraft/F-15-lowpoly.xml` (also stock
FlightGear data, so equally portable). Camera-aiming turned out to be the
real remaining obstacle exactly as session 13 suspected - see the new
"Property-tree round-trips aren't proof of visual rendering" entry below
for the full story of what it actually took to get a clean shot.

## Property-tree round-trips aren't proof of visual rendering (session 15)

Every session through 14 treated "the property tree reads back what we
wrote" as strong evidence the emitter was working, with visual confirmation
as just the one remaining formality. Session 15 tried to actually get that
screenshot and found the property-tree check proves less than it seems:
`set()`/`get()` on `/ai/models/flightcore-emitter[N]/...` succeeds and
round-trips correctly *even if nothing is listening to that property at
all* - FlightGear's telnet server creates arbitrary property nodes on
demand. It took directly `ls`-ing `/ai/models` and `/models` and confirming
the *link* (a `/models/model[N]` entry with `latitude-deg-prop` actually
pointing at our node, not just our node existing) to know the Nasal script
had really run and wired things up - see the entry above.

Getting the actual screenshot took three real problems, each independent
of the others, solved in order:
1. **Unattended flight isn't stable.** The c172p, launched airborne with no
   pilot input at all (this app's own launch flags start it in the air,
   trimmed, but with nobody at the controls), drifted into an
   unrecoverable stall/spin within under a minute - confirmed live
   (`/orientation/heading-deg` reading 997, i.e. two full unclamped
   rotations past a real heading of 277, `pitch-deg` reading 152, both
   consistent with an actual tumble, not a telnet read bug). First test
   attempt was lost to this and had to be killed and relaunched.
2. **`/sim/freeze/master` + `/sim/freeze/position` don't stop an
   already-tumbling aircraft.** Applied late (after the spin had already
   built up angular momentum), heading kept changing ~13deg/sec even with
   both freeze properties set `true` - freeze stops further force
   integration but doesn't zero out existing angular rates. Fix: apply
   freeze *and* directly force a known-level attitude
   (`/orientation/heading-deg`, `pitch-deg`, `roll-deg` set explicitly,
   plus the `*-rate-degps` properties and body velocities zeroed)
   immediately on connect, before any instability has a chance to build -
   confirmed stable (`pitch`/`roll` ~1e-14, i.e. exactly level) on retry.
3. **Distance/contrast, not a rendering bug.** With the aircraft finally
   stable and the emitter's property-tree link independently confirmed
   correct, a first screenshot at 300m still showed nothing distinguishable
   against a hazy dusk sky - not because it wasn't there (the exact lat/lon
   math checked out afterward: 0.00285deg longitude separation at this
   latitude is 300.5m, matching the intended offset) but because a
   13m-wingspan model at 300m against low-contrast haze is genuinely hard
   to make out in a compressed screenshot. Moving it to 50m made it
   unmistakable - and a subsequent reposition (new lat/lon, +100ft
   altitude, new heading) visibly moved and re-oriented the model on a
   follow-up screenshot, confirming live control end-to-end.

Worth remembering: "the property tree round-trips" and "the model
manager's link actually exists" are two different claims, and neither one
implies "it's visually distinguishable at the distance/lighting you
happened to test at." All three needed checking separately this time.

## Modal QMessageBox/QDialog calls hang forever under offscreen/non-interactive testing (session 13)

Found writing the airborne-route verification script: calling a code path
that pops a real `QMessageBox.warning()` (or any `.exec()`-based modal)
from a non-interactive test - no real user, `QT_QPA_PLATFORM=offscreen` or
not - blocks the process indefinitely, since nothing will ever click it
closed. Not a bug in the app (the modal is the correct real behavior for
an actual user) - a test-writing gotcha: when a function under test can
show a modal dialog, either avoid the specific input that triggers it, or
mock the dialog class before calling. Cost one hung background process
this session (killed manually); worth remembering before writing the next
test that exercises a guard clause backed by a modal.

## Why FlightGear embedding was wrongly "ruled out," and why it isn't (session 13)

Session 12's research pass concluded real window embedding "was ruled out
(no supporting evidence it's even possible)" - written into planning docs
as settled fact and repeated as such until this session, when the user
asked directly again and it got a real, focused re-investigation instead
of a repeated answer. **The old conclusion was wrong**: `QWindow.fromWinId()`
+ `QWidget.createWindowContainer()` is Qt's own documented mechanism for
wrapping "windows created outside of Qt, either manually using native code
or via some other framework" - not a hack, and there's real working prior
art (a foreign GPU-rendering desktop app, DaVinci Resolve, embedded into
PyQt5 the same way). See `fgcore/launcher/window_embed.py` and
`fgcore/gui/widgets/flightgear_view_container.py` for what got built.

**Why session 12 likely missed this**: that research was scoped around
whether FlightGear *itself* had an embedding-friendly API (it doesn't -
it's an unrelated OpenSceneGraph-rendered native window), not whether
Qt's own foreign-window-embedding mechanism could be pointed at
*any* native HWND regardless of what created it. The right question
wasn't "does FlightGear support embedding" but "does Qt support embedding
an arbitrary foreign window" - a generic capability, not something
FlightGear needs to cooperate with. Worth remembering next time a "ruled
out" conclusion is about to be repeated rather than re-checked: check
whether the original research asked the right question, not just whether
it found an answer.

**Real constraint that came out of this, confirmed from Qt's own docs**:
nothing in the host app can be drawn on top of an embedded foreign window
once it's created. This is why the FlightGear view and the 2D map are a
toggle (only one full-size view at a time), not a side-by-side split -
the user's own choice once this tradeoff was explained.

## The embedded FlightGear view looked "squeezed" - Qt's automatic container resize isn't reliable for a fromWinId()-wrapped foreign window (session 16)

`QWidget.createWindowContainer` is documented to keep the wrapped
`QWindow`'s geometry in sync with the container widget's own size
automatically as the container resizes. That's true for a `QWindow` Qt
itself created - it wasn't reliably reaching this project's embedded
window, which is a raw foreign HWND (FlightGear's own OpenSceneGraph
render window, an entirely separate native app window) wrapped via
`QWindow.fromWinId()`. The practical symptom: the embedded render area
would end up smaller than the actual space available to it, "squeezed"
rather than filling the container.

Not root-caused down to a specific Qt internal (nothing in Qt's own docs
states this case is *un*supported, so this is an empirical finding, not a
documented limitation) - fixed pragmatically instead by not relying on the
automatic path at all: `fgcore/launcher/window_embed.py`'s new
`resize_window()` calls `SetWindowPos` directly on the foreign HWND,
called from `FlightGearViewContainer.set_render_window()` (right after
embedding) and `resizeEvent()` (on every subsequent resize - window
maximized, the Map/FlightGear toggle swapping which stack page is sized,
the user resizing FlightCore itself). Makes the sync explicit rather than
assumed.

**Live-verified**: launched real FlightGear, embedded its render window
into a test container at 700x500, then resized the host to 1300x850 - a
screenshot taken after the resize shows the FlightGear render filling the
entire window edge-to-edge, matching the new size exactly, no gaps or
stale small area left behind.

## Background test scripts have exited with code 127 after fully succeeding, repeatedly (session 13)

Multiple one-off verification scripts this session (`gui_review.py`, the
offscreen `verify_phase1.py`/`verify_embed.py` runs, and the live embed
test) printed every expected success line - including a final "ALL CHECKS
PASSED" / "READY_FOR_SCREENSHOT" marker - and then the process reported
exit code 127 anyway, sometimes with the actual window/process gone
afterward (the live embed test's window disappeared this way, though the
`fgfs.exe` child it had spawned survived independently). Not narrowed down
to a root cause this session - plausibly something in how this sandbox's
system Python 3.14 (not the project's intended 3.13, see the `.venv` entry
below) tears down a `QApplication`/`PySide6` process combined with how the
Bash tool's background-process wrapper reports exit codes, but that's a
guess, not confirmed. Practical impact so far: harmless for scripts whose
useful output prints before exit (the offscreen test suites), but cost one
screenshot-based visual confirmation this session (the live embed test)
since the window was already gone by the time a screenshot could be taken
afterward. Worth root-causing properly if it keeps costing verification
attempts, but not urgent enough to block on this session.

## The bundled `.venv` points at a different user account/path (session 13)

`.venv\pyvenv.cfg` records `home = C:\Users\Dananjaya S 777\AppData\Local\...
\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0` and `command = ... -m
venv F:\Python files saves\FlightGear Saves\V1\.venv` - neither that user
folder nor that drive/path exist on this machine (current user is `drrad`,
project lives under `d:\Project jaitra\...\Flight Core V2`). The project was
evidently copied from another machine/account without recreating the venv,
so `.venv\Scripts\python.exe`'s embedded shim can't resolve its base
interpreter and fails immediately (`did not find executable at ...`) - not a
FlightCore bug, a stale/orphaned venv. `pip`/other Scripts/*.exe shims are
almost certainly equally broken.

**Workaround used for one-off verification this session** (not a fix, and
not something to rely on long-term): the system had Python 3.14 available
via the `py` launcher but no 3.13; pointed `PYTHONPATH` at
`.venv\Lib\site-packages` directly (bypassing the venv's own broken
python.exe) and ran the system Python against those packages -
PySide6 6.11 imported and ran fine despite the 3.13-vs-3.14 mismatch in
this case, though that's not guaranteed for every package/version
combination. **Real fix, not done this session** (would need explicit
sign-off before deleting/rebuilding anything): recreate `.venv` from
`requirements.txt` with whatever Python is actually installed on this
machine (`python -m venv .venv`, matching `INSTALL.md`'s setup steps).

## `ls`'s real reply format, and two real telnet client bugs found live-testing it (session 13)

Written up as "not yet confirmed" earlier this session, then actually
tested against real FlightGear 2024.1.3 the same session once the user
supplied this machine's real install paths. **Real format, confirmed**:
leaf lines are `name[idx] =\t'value'\t(type)` (tabs around the value, not
spaces - `\s` in the existing regexes already matches tabs, so no regex
change was needed); container lines are just `name[idx]/`, no `{N}`
child-count suffix ever observed (the regex still accepts one
defensively). **New finding, not previously documented anywhere**: every
single reply - `get`, `set`, and `ls` alike - is followed by a `/> `
prompt with **no trailing newline**, which `_read_line()`/`_read_multiline()`
never consumed (they stop at the last `\n`), so it was always left
dangling in `_text_buffer` to glue onto the front of whatever the *next*
command read as its own reply.

Live-testing surfaced two real bugs in `telnet_client.py`, both now fixed:

1. **`_read_multiline()`'s first-byte wait was wrong.** It set the socket
   timeout to `quiet_for` (0.2s) for every `recv()` call, including the
   very first one - if FlightGear's reply hadn't started arriving within
   that 0.2s window (which happened on every single `list_children()`
   call in this session's first real test - `ls` returned 0 nodes for
   every path, even though a raw socket probe proved FlightGear was
   replying correctly, just not within 0.2s of the local `send()` call
   returning), the method gave up and returned nothing - and the *actual*
   reply, still in flight, then sat unread in the OS socket buffer to
   corrupt the next command's read. Fixed: now waits up to the full
   connection timeout for the first byte (same budget `_read_line()`
   gets), and only treats a `quiet_for` gap as "reply's done" once data
   has actually started arriving.
2. **`_drain_pending()` never actually discarded anything.** Despite the
   name (and the docstring's stated intent - "drain the banner so it
   doesn't corrupt the next read"), it called `_feed()`, which appends
   decoded text straight into `_text_buffer` - so a real banner, or a
   stray `set()` reply, would have stayed there indefinitely, silently
   prepended onto the next real `get`/`set`/`ls` call's reply. This was
   invisible in practice mostly because `get()`'s `_VALUE_RE.search()`
   tolerates leading garbage (searches anywhere in the line rather than
   anchoring at the start) - but `list_children()`'s leaf/container
   regexes anchor with `.match()`, so this would have broken the *first*
   node of nearly every `ls` reply. Fixed: `_text_buffer` is now
   explicitly cleared after every drain. This may also be the real root
   cause (or at least a contributor to) the "`set()`'s 150ms drain can
   still be too short" entry above - re-tested that exact scenario (`set`
   immediately followed by `get` on the same path) against real
   FlightGear after this fix and got a clean, correct value back.

**Verification method**: launched real FlightGear directly via
`build_launch_args()` (the same function `FlightGearLauncher` uses) against
this machine's real install, connected over telnet with a plain script
(bypassing the GUI), and round-tripped `ls`/`get`/`set` calls directly -
same "connect for real, not just review" discipline as session 12
increment 5's emitter verification.

## FlightGear paths on this machine (for reference)

**Updated session 13**: the install moved from `G:\Flight gear\...` (all
prior sessions) to `D:\Project jaitra\Flight gear\...` - the `G:` drive no
longer exists on this machine at all (confirmed, not assumed). User
supplied the new paths directly. Every hardcoded reference to the old
`G:\Flight gear\...` paths (`scripts\Launch-FlightGear-India.ps1`,
`README.md`, `INSTALL.md`) was updated to match this session; `PROGRESS_LOG.md`'s
older dated entries were deliberately left saying `G:\...` since those are
a historical record of what was true *then*, not a living reference (this
section is the living one).

- **Program:** `D:\Project jaitra\Flight gear\folder 1\FlightGear 2024.1\bin`
  (confirmed `fgfs.exe` present; this install has no bundled data folder -
  it only works pointed at the separate data folder below via `--fg-root`
  / the launcher's root field)
- **Data (FG_ROOT):** `D:\Project jaitra\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1`
  (confirmed populated - `Aircraft/`, `Airports/`, etc. all present)
- **TerraSync cache:** `D:\Project jaitra\Flight gear\TerraSync` (session 13's
  new default, matching the old `G:\...\TerraSync` convention - created
  automatically on first launch if missing)
- **FlightGear's own logs:** `%APPDATA%\flightgear.org\fgfs.log` (current)
  and `fgfs_0.log` through `fgfs_10.log` (rotated older sessions) -
  unaffected by the install moving, since $FG_HOME is a separate,
  per-user-profile location from the program/data folders above.
- **Launcher settings:** `%APPDATA%\flightgear.org\FlightGear\FlightGear_2024.1.ini`
  (this is where the configured `--fg-root` and extra launch flags actually
  live - useful to check directly if something launched isn't behaving as
  the visible launcher UI suggests)
