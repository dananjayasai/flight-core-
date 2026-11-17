# FlightCore - How to Use

Everything the app actually does, screen by screen. For getting it
installed in the first place, see `INSTALL.md`.

---

## Connecting

1. Launch FlightCore (`python main.py`). It opens the **Scenario Setup**
   window first (see "Startup: the Scenario Setup window" below), which
   launches FlightGear for you automatically if fgfs.exe/FG_ROOT are
   already set (Flight tab's FlightGear launch section - set them there
   once; they're remembered). If they aren't set yet, or you'd rather
   start FlightGear yourself, use `.\scripts\Launch-FlightGear-India.ps1`
   (starts you over India with real scenery downloading and every flag
   FlightCore needs already set) or your own setup with the flags from
   `README.md`'s "Launching FlightGear" section.
2. Pick **Live Mode** or **Simulation Mode** (then **Start Scenario**) in
   the setup window. The main window opens and **connects automatically**
   using the top bar's Host/Telemetry UDP port/Telnet port (defaults -
   `127.0.0.1`, `5500`, `5501` - match the auto-launch,
   `Launch-FlightGear-India.ps1` and the README flags out of the box), no
   Connect click needed. If you change those fields, use
   **Disconnect**/**Connect** in the top bar to reconnect with the new
   values.
3. Live Telemetry should start updating within a second or two. If
   nothing happens: check the **Console** section (System tab) for the
   actual error, and confirm the sim isn't paused.

Click **Disconnect** to cleanly close both the telemetry and telnet
connections (also clears the map's flight trail, so reconnecting doesn't
draw a line jumping between the old and new session's positions).

**Every map point you've placed (waypoints, emitters of any kind) is
cleared automatically each time FlightCore starts up** - "a neat new
session" every launch, rather than carrying over whatever was on the map
last time. This does *not* touch your logged flight sessions - Data
Logging/Replay history is untouched, only the map's own markers reset. If
you want a map layout to persist across restarts, there isn't a way to do
that right now - it's an intentional trade for always starting clean.

## Startup: the Scenario Setup window

FlightCore opens on a separate **FlightCore - Scenario Setup** window
instead of going straight to the main window. It starts on two big **Live
Mode**/**Simulation Mode** tile buttons (session 105 - each with a short
description of what it does, like a login screen's "pick one" choice), an
**Aircraft** picker and **Show FlightGear** button right below them, a
status line, and a **Start Scenario** button at the bottom. The map (with
the scenario options tree above it - see below) only appears in the
middle once Simulation Mode's **Scenario Plan** has been confirmed - see
below.

- **Aircraft** (session 105): picks the aircraft FlightGear launches as,
  right here during setup - the same selection the Flight tab's own
  combo makes, mirrored into this window so you don't need to show the
  Flight tab first. Changing it here changes the real, persisted setting
  immediately, same as changing it on the Flight tab would.
- Picking **Simulation Mode** and confirming the Scenario Plan hides the
  two big tile buttons (session 105 - they'd otherwise just sit above the
  builder, already decided) and shows a small **⌂ Home** button next to
  Aircraft/Show FlightGear instead. **Home** goes back to the tile
  choice without leaving this window or losing anything already built -
  the same "go back to selection" show_mode_selection also behind
  **Scenario > Setup Window...** in the main window (see below), just
  reachable without hand-off.
- The main window's own connection bar (top of every tab, either mode)
  has the same **⌂ Home** button too (session 107 - the setup window's
  own Home button above only exists on its Simulation Mode builder
  screen, which Live Mode never shows at all). Click it from **either**
  Live or Simulation Mode to go straight back to the mode-selection
  screen - the same action **Scenario > Setup Window...** already
  triggers, just one click instead of a menu.

- **FlightGear starts on its own.** As soon as the window opens it
  checks whether FlightGear is **already running** (something answering
  on the telnet port, e.g. one you started with
  `Launch-FlightGear-India.ps1`). If so, it connects to that one instead
  of starting a second copy. Otherwise it presses the Flight tab's own
  **Launch** for you. It is the very same launch, so you get exactly the
  Flight tab's settings: fgfs.exe, FG_ROOT, TerraSync folder, airport,
  aircraft, custom aircraft folder, chase view, Auto Start Engine(s),
  emitter feed. FlightGear starts airborne at the usual default
  altitude/heading/speed.
- **Waiting for FlightGear to finish loading.** "FlightGear: Running"
  only means the program has started. FlightGear can take a minute or
  more to load before it can be controlled, so the status line says
  "waiting for it to finish loading..." until FlightGear actually
  answers on its telnet port. Then FlightCore connects in the background
  (the same connection the main window uses later, so there's no second
  connect step) and **pauses the whole simulation**
  (`/sim/freeze/master`), so the aircraft sits still in the air while you
  set things up. The status line then reads "FlightGear is ready and
  paused - pick a mode to continue." Once Simulation Mode's Scenario Plan
  is confirmed, you can place things on the map for as long as this
  window stays open.
  - If fgfs.exe/FG_ROOT aren't set yet, FlightGear doesn't start, or it
    stops while loading, the status line says so. The window stays fully
    usable: you can still build a scenario and launch FlightGear later
    from the Flight tab.
  - If FlightGear hasn't answered after 2 minutes, FlightCore stops
    waiting and says so. Start Scenario (or Live Mode) still tries to
    connect once more when you click it. (Session 105: that connect now
    retries a few times a half-second apart before giving up for real -
    FlightGear's telnet server only accepts one client at a time, and the
    very first attempt right after the readiness check above can lose a
    short race for that slot even though FlightGear is fully healthy.
    Before this fix, losing that race broke the connection for the rest
    of the session with no recovery short of a manual Disconnect/Connect
    once the main window was open.)
  - FlightGear's render window is searched for up to 2 minutes after it
    starts (session 105 - was 90s, too short for the same slow first-load
    case the 2-minute telnet wait above already allows for) before
    embedding gives up. Until it's found (or the search gives up),
    FlightGear's own window stays a separate window during setup. It
    moves into the main window's Flight tab when the main window opens.
    **Show FlightGear** (session 103) brings that separate window to the
    front on demand, so you can glance at the paused aircraft without
    alt-tabbing. It's a no-op once FlightGear is already embedded in the
    main window (nothing left to bring forward) or before FlightGear is
    ready yet - the status line explains which.
- **Live Mode**: un-pauses FlightGear and goes straight to the main
  window, connected. Nothing to set up - fly manually or via the
  autopilot and add emitters as you go. If FlightGear is still loading
  when you pick Live Mode, the main window connects by itself as soon as
  FlightGear answers (and doesn't pause it).
- **Simulation Mode**: first asks a quick **Scenario Plan** (session
  103) - how many of each emitter type (Static, Airborne, Marine, Ship)
  this scenario will use. **Add Row**/**Remove Row**, then **OK** to
  continue, or **Cancel** to re-select Live Mode without leaving this
  window (the map never appears). This is a planning aid only - it's never enforced. Placing
  more, fewer, or a type that was never planned always works fine; a
  small **Scenario Plan** line above the map counts *up* toward each
  planned total as you place one (e.g. "Static Emitter 1/2 placed"),
  purely for reference. An **Edit Plan** button next to that line
  (session 105) reopens the same dialog, pre-filled with the current
  numbers, so you can raise or lower the plan any time afterward - it's
  no longer locked in once confirmed. Already-placed counts are kept
  either way; only the target numbers change.
- Once the plan is confirmed, the map and scenario options tree appear
  and the setup window stays open so you can build the scenario - place
  emitters, waypoints and patterns with the scenario options tree
  (below), the right-click menu, or **Load Scenario...**. This is the
  main window's own map, borrowed into the setup window, so everything
  you place here is already live on the main window's map afterward -
  nothing gets copied or lost. Any airborne emitters placed here are
  pushed to FlightGear as soon as the connection comes up. The **(Fly
  SUT)** pattern entries need that connection (they fly your own
  aircraft), so they only work once the status line says FlightGear is
  ready. Before that they're refused, and the "Connect to FlightGear
  first" message goes to the still-hidden main window, so nothing on
  screen tells you. Note that **Start Scenario** still moves your
  aircraft to the map's center afterwards, so a (Fly SUT) pattern
  started during setup gets interrupted by that move. It's usually
  simpler to start (Fly SUT) patterns from the main window after Start
  Scenario.
- **Start Scenario** (Simulation Mode only - greyed out while **Live
  Mode** is selected, while the Scenario Plan hasn't been confirmed yet,
  and while FlightGear is still loading): moves the aircraft to wherever
  the map is currently **centered** (pan the map there first), at the
  default start altitude/heading/speed, un-pauses FlightGear, and opens
  the main window - connected, with everything you placed already on its
  map. If FlightGear isn't available (not set up, didn't start, or gave
  up waiting), it's enabled as soon as the Scenario Plan is confirmed, so
  you can still build and start a scenario without it.
- **Scenario > Setup Window...** (main window menu bar, available in
  **either** mode as of session 103): "go back to selection" - reopens
  the setup window showing the Live/Simulation choice again (not
  whatever builder stage was last visible), and pauses FlightGear again
  while it's open. Anything already built in Simulation Mode is kept -
  picking Simulation Mode again immediately shows the same map/items,
  nothing is lost. Clicking **Start Scenario** again repositions the
  aircraft to the map's center again and un-pauses; closing the setup
  window with its title-bar X instead just un-pauses and returns you to
  the main window without moving the aircraft.
- Closing the setup window with its title-bar X **before** picking a
  mode quits FlightCore and stops the FlightGear it launched (a
  FlightGear you started yourself is left running).

After either mode, the main map is docked in the main window's Flight
tab by default (its **Pop Out** button sends it to its own window, and
the Flight tab's **Map** button brings the map view back if another
view is showing).

### The scenario options tree

Sits directly above the map (in the setup window and on the main
window's map alike). Three collapsible groups, each leaf showing the
same glyph/color (session 105) that kind draws as on the map itself, so
the tree and the map agree visually, not just by name:

- **Emitters** - Static Emitter, Airborne Emitter, Marine Emitter, Ship
  Emitter.
- **Waypoints** - Waypoint. (There's no Destination entry - a route's
  destination is an airport, set in the Route Manager's **Destination**
  field.)
- **Patterns** - two entries per pattern, **(New Emitter)** (a brand-new
  airborne emitter flies it) and **(Fly SUT)** (your own aircraft flies
  it): Circle, Racetrack, Figure-8, Straight-Line Run, Standoff Orbit,
  S-Turn.

Two ways to use an Emitter or Waypoint entry: **drag** it onto the map
and drop it where you want it, or **click** it (it stays highlighted
while armed) and then click the map. Pattern entries are click-only
(they need a settings dialog, not a drop). Either way, one placement per
arm - it disarms itself afterward. Clicking a highlighted entry again
disarms it; **Escape** (with the map focused) cancels an armed entry
without placing anything.

What each entry does once armed and the map is clicked:
- **Emitters**: the same name/range/mast-height/preset dialog the
  right-click **Add Emitter** submenu uses.
- **Waypoint**: exactly the same as right-click **Add Waypoint Here** -
  you name it, set the altitude/speed to fly to it, and it's added to
  the Route Manager's route (activated automatically) and becomes the
  Navigation target, or queues behind the current one.
- **Circle / Racetrack / Figure-8 / S-Turn**: the same small
  dimensions/altitude/speed/repeat dialog as right-click **Fly Pattern
  Here**. The pattern's own real flight **start point** lands exactly
  on where you clicked - previously the click was used directly as the
  pattern's *center*, so the actual start could end up offset by the
  pattern's own radius/half-length, far from the click for a large
  Circle or Racetrack (Figure-8 and S-Turn already started exactly at
  their center, so the fix is a no-op for those two). Cancel starts
  nothing. S-Turn's dialog has no Repeat box -
  see S-Turn under the Patterns tab below. The dialog also has a
  **Direction: Clockwise** checkbox for Circle/Racetrack/Figure-8
  (checked by default, matching every pattern's existing behavior if
  left alone) or, for S-Turn, a **Sweep left first** checkbox instead
  (flips which side its weave starts on).
- **Standoff Orbit**: click directly **on an existing emitter's marker**
  (clicking empty map does nothing and keeps it armed, so you can try
  again) - the dialog asks for the standoff radius/altitude/speed, has
  its own **Direction: Clockwise** checkbox too, and the orbit is
  centered on that emitter's position at that moment (it doesn't follow
  the emitter if it moves afterward). Standoff Orbit was never affected
  by the start-point bug above - its center was always the real clicked
  emitter's position, not a raw click point.
- **Straight-Line Run**: click point **A**, then point **B** - no
  dialog. The run starts immediately from A to B at the default pattern
  altitude/speed (3000 ft, 80 kt) and is flown once, not repeated.

### Simulation Mode's "Start Scenario Here" right-click

In Simulation Mode the main window's map also offers right-click
**Start Scenario Here** (not offered in Live Mode) to set the
SUT's starting altitude/heading/speed and teleport it there instantly -
no takeoff, no taxiing, no manual positioning first. This is the exact
same teleport mechanism the existing "Fly Pattern Here > Main Aircraft
(SUT)" submenu's own "Teleport aircraft to start" checkbox already
uses - it still needs FlightGear connected (this app has no flight
physics of its own), it just skips the manual takeoff/positioning step
before a scenario begins. Works for any kind of scenario afterward -
add emitters, start a pattern, or just fly manually from that point.

**Object Browser window** (session 98): opens alongside Map and RWR
Scope (same dock/float mechanism - "Dock to Main Window"/"Pop Out", a
"Reopen Object Browser Window" button if you lose track of it) - a live
tree of everything currently placed: the SUT's own live position first,
then one group per kind actually present (Airborne/Static/Marine/Ship
Emitters, Waypoints, Destinations, Airports), each labeled with how many
there are. Unlike "Start Scenario Here" above, this is available in
**both** Live Mode and Simulation Mode - it's just "what's out there
right now," useful regardless of mode. Double-click an airborne emitter
to open its control dialog, same as double-clicking its row in the
Emitters/Patterns tabs. Still read-only itself - dragging a marker
within the tree to move it isn't built.

Still to come in later sessions (not built yet): a visual/color redesign
for a more professional look.

## Five tabs, not one long screen

- **Flight** - FlightGear status plus the full 2D map (or FlightGear's own
  embedded 3D view, toggled). This is where you fly, and where you'd watch
  a session replay play out.
- **Aircraft (SUT)** - everything about the main aircraft: FlightGear
  launch controls, Telemetry, Autopilot, Navigation, Route Manager - each
  its own collapsible section (Telemetry/Autopilot/Navigation start
  expanded, Route Manager starts collapsed).
- **Emitters** - Emitters and Patterns sections (see below).
- **Fuel & Weather** - unlimited fuel + one-click refuel, and manual
  weather controls (wind/visibility/temperature/pressure/turbulence/cloud
  layers) plus two one-click presets.
- **System** - Property Tree, Data Logging, Console - lower-level/
  diagnostic tools, reached for occasionally rather than while actively
  flying (all start collapsed). (Replay moved to the Flight tab in session
  28 - see below - it's no longer here.)

## Look & feel (session 53)

The whole app runs on a single "Night Glass Cockpit" theme now: a deep
navy background, a cyan accent for the active tab/primary actions/focus
states, and teal for section titles and secondary readouts. Every numeric
telemetry/autopilot readout is set in a monospace font so digits don't
jitter or shift width as values change. Clicking a collapsible section
header (Route Manager, Patterns, System's tools, etc.) now animates
open/closed instead of snapping instantly - purely cosmetic, doesn't
change what any section does.

## The Flight tab

### FlightGear launch/stop

Launches `fgfs.exe` directly as its own subprocess/window (not embedded -
same as running it by hand, just one click instead of typing flags) with
the same telemetry/telnet/TerraSync/airborne-start flags
`Launch-FlightGear-India.ps1` uses.

1. Set **fgfs.exe** and **FG_ROOT** (the data folder) via Browse - these
   persist across restarts, same as the Emitters section's FG_HOME field.
   **TerraSync scenery cache** is optional (created automatically if set).
2. Set the **Airport** (ICAO, defaults to `VABB`).
3. **Auto Start Engine(s)** (off by default): check this to launch with
   engine(s) already running instead of cold-and-dark
   (`--prop:/sim/presets/running=true`). Launch-time only - there's no
   live equivalent, so toggling it after FlightGear is already running
   only takes effect on the next launch. Best-effort - depends on the
   selected aircraft's own startup logic honoring the preset. **Session
   70**: if it doesn't take (common for aircraft with a checklist-gated
   startup), you now get a status bar message a few seconds after
   connecting ("Engine did not auto-start...") instead of it silently
   doing nothing - still can't force a start on every aircraft, just
   tells you honestly when it didn't happen.
4. **Launch FlightGear** - Status shows Starting -> Running. **Stop** asks
   it to close (falls back to a forced kill after 5 seconds if it doesn't).
5. Once FlightGear finishes loading, use the connection bar above as
   usual - launching doesn't auto-connect FlightCore's own telemetry/telnet
   link.

**Session 45 fix ("doesnt exit correctly")**: closing FlightCore's own
window used to leave FlightGear running in the background regardless -
only the dedicated **Stop** button actually stopped it. Closing FlightCore
now always stops FlightGear too (an immediate stop, not the 5-second
grace period above - appropriate for "the whole app is closing right
now").

The old `scripts\Launch-FlightGear-India.ps1` still works too, if you'd
rather launch from a terminal.

A second, compact **Launch FlightGear** / **Stop** bar sits right under
the Flight tab's Map/FlightGear View/Replay area too, driving the exact
same launcher - so starting FlightGear never requires a trip to the
Aircraft (SUT) tab. Just above that bar is session Replay's own transport
bar (see "Replay" below) - load a session via the **Replay** toggle button,
then play/pause/scrub/step it right here without leaving the Flight tab.
The transport bar stays visible and stays in control of playback no matter
which of the three toggle buttons is currently selected - you can switch
back to **Map** or **FlightGear View** while a replay is loaded or playing
and it keeps running underneath.

### Map / FlightGear View / Replay toggle

Below the FlightGear launch controls, three buttons - **Map**,
**FlightGear View**, and **Replay** (moved here from the System tab in
session 28) - control the same screen area's FlightGear-view/Replay
pane, plus (for **Map**) a standalone window for the 2D map (see "The
map" below). **Map** switches to a placeholder page in the main window
explaining this, and opens/raises that window if it was closed.
**FlightGear View** is FlightGear's own live 3D view, embedded directly
inside FlightCore's window (not a separate window) - it still can't be
shown alongside anything else in that same pane, since Qt itself doesn't
allow drawing anything on top of an embedded foreign window. **Replay**
is the Replay setup panel (session picker, Load, Drive-FlightGear
toggle, readout - see "Replay" below). Once FlightGear finishes loading
after **Launch FlightGear**, the toggle switches to **FlightGear View**
automatically. If FlightGear stops or crashes, that pane shows a
placeholder ("FlightGear is not running...") instead of a dead/black
area - switch back to **Map** any time, launching/stopping doesn't
affect it.

**Session 77: Map moved into its own standalone, top-level window**
instead of sharing a fixed split with the (since-removed) 3D battlespace
view - so it can be dragged to a second monitor, resized, or maximized
on its own without affecting the main FlightCore window. It opens
automatically when FlightCore launches and reopens automatically the
moment you click **Map** if you closed it by hand - closing the Map
window just hides it, it doesn't destroy the map state underneath, so
nothing is lost by closing and reopening. If you close FlightCore's main
window, the Map window closes with it.

**Session 78 (first attempt, reverted): `QDockWidget`-based docking.**
Tried making the floating windows `QDockWidget`s so dragging would dock
them, forcing full window-frame flags the moment one floats. Confirmed
broken the moment it was actually launched: the floating window filled
the whole screen with no minimize, maximize, restore, or close controls
at all - a `QDockWidget`'s floating state manages its own window flags
internally and was overriding the forced ones. Reverted.

**Session 78 (shipped): plain floating windows + a manual Dock/Pop Out
button.** Each of the **Map** and **RWR Scope** windows is an ordinary
top-level window again (like session 77, so minimize/maximize/
restore/close all just work - nothing is fighting them this time), with
a small header bar above the panel's own content holding one button:
**"Dock to Main Window"**. Click it and that panel moves into a
side-by-side area inside FlightCore's own window (switching to **Map**
if you weren't already there) and its floating window closes; the
button now reads **"Pop Out"** - click it again to send the panel back
to its own independent, maximizable window. The panels dock/pop out
completely independently - either combination is fine. This trades away
drag-and-drop docking (which a real `QDockWidget` would give for free,
but which is exactly what broke the window chrome above) for a single
reliable button.

**2026-10-01: both Map and RWR Scope now start DOCKED into the main
FlightCore window by default**, not as separate floating windows - one
single window on launch instead of several, with each panel's own
**"Pop Out"** button still available any time you want to drag one to
its own window/second monitor (click it again to bring it back).

**2026-10-21: the popped-out windows now draw their own title bar**
instead of relying on the OS's native one - a real, Qt-acknowledged
limitation in how a Chromium-embedding top-level window handled its own
window chrome on Windows turned out to affect the dock/pop-out mechanism
more broadly, not something fixable by asking for different flags. Each
pop-out window now has its own dark header bar with **–** (minimize) /
**□** (maximize/restore) / **✕** (close) buttons - drag that bar to move
the window, double-click it to maximize/restore, same as before. One
difference from a native window: no drag-to-resize from the window's
edges (maximize/restore still works) - not otherwise needed, so not
added.

**Session 43 fixes for two embedding glitches** (both Windows-only Win32
interop issues in how FlightGear's foreign window is embedded, not
FlightCore's own Qt UI):
- **"Won't respond to keyboard/flight controls right after launch"** -
  clicking into the embedded 3D view right when FlightGear first finishes
  loading could fail to actually hand it the keyboard, needing a trip to
  **Map** and back before it worked. Root Windows API restriction, not a
  timing issue - fixed properly (`AttachThreadInput`) rather than papered
  over; **please confirm this is actually gone the next time you launch**,
  since it couldn't be verified pixel-for-pixel outside a live session.
- **"Cursor vanishes and I have to wiggle it out"** - FlightGear's own
  click-drag "look around" feature inside its 3D view hides the mouse
  cursor and could leave it stuck invisible even after moving back out
  into the rest of FlightCore's UI, until enough mouse movement
  eventually broke it loose on its own. Switching away from **FlightGear
  View** to either **Map** or **Replay** (or FlightGear stopping/
  crashing) now force-restores the cursor and drops any stray mouse
  capture automatically - **also worth confirming live**.

### Replay

Plays back a previously logged session's recorded flight - on the map, and
optionally inside FlightGear's own 3D view too. Read-only against the log
database - loading or playing a replay never writes a telemetry row, so it
can't corrupt or extend a real session's log. Moved fully onto this tab in
session 28 (previously the setup half lived in the System tab); select the
**Replay** toggle button above to reach it:

- **Refresh** to list logged sessions (same list Data Logging uses), pick
  one, **Load** - draws its full recorded path on the map as a dashed
  purple line, arms the transport bar under the map, and (session 28) also
  loads every emitter (static/airborne/marine/ship) that was present on the
  map during that session, not just the aircraft's own path.
- **Drive FlightGear (ghost)**, checked by default: while connected, the
  replayed flight also appears as a moving aircraft model inside
  FlightGear's own 3D view - the same airborne-emitter machinery real
  emitters use (including the per-frame motion smoothing), on slots
  reserved just for replay so it can never collide with a real emitter's
  slot. Since FlightGear only has 32 airborne-emitter slots total and one
  is reserved for the aircraft itself, up to **7 emitters** from the
  session additionally get a live FlightGear ghost - if a session had more
  than 7 distinct emitters, all of them still show correctly on the 2D map,
  but only the first 7 (a fixed, deterministic order) get a moving model
  inside FlightGear's 3D view. Uncheck this checkbox to keep replay on the
  map only.
- The readout here shows the interpolated lat/lon/altitude/heading/speed
  at the current scrub position - recorded samples are linearly
  interpolated between, so scrubbing or playing at any speed always shows
  a smooth position, not just whatever was actually logged that second.
- A session logged before this feature existed simply has no recorded
  emitters - it replays exactly as it always did, just the aircraft.

**Under the map, regardless of which of the three toggle buttons is
selected** - a compact transport bar (only live once a session is loaded):

- A **scrub bar** at the top with the current/total time next to it - drag
  it to jump to any point instantly, whether playing or paused.
- Below that, the transport buttons: **⏮ restart**, **⏪ 10s** (step back),
  **▶ Play / ⏸ Pause** (one button, swaps itself), **10s ⏩** (step
  forward), **⏭** (jump to the end), **⏹ Stop** (removes the FlightGear
  ghost(s) if it was showing any, and - session 70 - actually clears the
  replayed route/SUT/emitters off the 2D map too, instead of just resetting
  them to the start position and leaving them drawn there; previously they
  stayed on the map indefinitely after Stop, which could get confused with
  a live session's own markers), and a **Speed**
  dropdown (0.5x-20x, changes how fast recorded time passes during Play -
  a scrub or step always jumps immediately regardless of this setting).
  Also shows which session is currently loaded.

### The map

- **Scenario options tree** (directly above the map, in both modes):
  drag or click-to-arm Emitters, Waypoints and Patterns
  onto the map - see "The scenario options tree" under "Startup: the
  Scenario Setup window" near the top of this file.
- **Compass** (session 89): a small "N"/"E" indicator in the map's
  top-left corner, always on - the map never rotates (only aircraft/
  emitter icons spin to show heading), so this is a fixed reference, not
  something that updates live.
- **Satellite / Standard / Terrain basemap layers** (session 89): three
  toggle buttons in the map toolbar switch which pre-fetched tile set the
  map renders - Satellite is the same real-world imagery described below;
  Standard is Esri's road map (place names/roads baked in); Terrain is
  Esri's shaded-relief base. Each is fetched independently with
  `scripts\fetch_map_tiles.py --layer standard` /
  `--layer terrain` (same `--region`/zoom flags as imagery below, into
  their own `tile_cache_standard/`/`tile_cache_terrain/` folders) - picking
  a layer that hasn't been fetched yet just shows that layer's own "no
  cached tiles" hint, not an error, and doesn't affect the other two.
- **Save Scenario... / Load Scenario...** (session 88): saves every
  emitter (position, presets, and - for an airborne emitter - its current
  pattern or waypoint route) plus the SUT's position and the loaded
  background image to a `.json` file under `scenarios/` (gitignored, same
  treatment as other user-local data). Loading replays it through the
  exact same live placement/routing code a manual click would use, so a
  loaded emitter gets the same real LOS/detection math as one you placed
  by hand. A bad or hand-edited file is validated in full before anything
  on the map changes - it's rejected with an error dialog and the current
  map is left untouched, never half-replaced.
- **Show: toggles** (top of the map, session 19; two more added session
  54) - independently show/hide **Aircraft & Trail**, **Emitter Trails**,
  **Points on Map** (session 103 fix: this only ever hides
  Waypoint/Destination/Airport markers now - an emitter you've placed
  always stays visible here, since it's never removed, just previously
  looked that way with this unchecked), **Planned Patterns** (the dashed
  outlines showing each pattern's true shape), and **Replay** (hides the
  loaded session's
  route/position/replayed-emitters as one group - unchecking it does NOT
  pause or stop playback, only what's drawn on the map, so you can keep a
  replay running in the background while looking at something else, or
  compare a live flight against the map without the recorded one
  cluttering it).
- **Real high-resolution imagery, India only** (session 13; narrowed to
  India-only in session 97): run
  `python scripts\fetch_map_tiles.py --region india --min-zoom 4 --max-zoom 11`
  (or `--region karnataka` for sharper detail over just that state, or
  your own `--min-lat`/`--max-lat`/`--min-lon`/`--max-lon` + zoom range)
  once, with internet - it prints an estimate and asks for confirmation
  before downloading anything. There's no `--region world` any more -
  this app only supports India, and a stray whole-world leftover in the
  satellite cache (zoom 0-7, from before the India-only fetch was the
  norm) was found and deleted in session 97, which is also what was
  causing the map to zoom all the way out to the whole planet instead of
  stopping at India's own edge. FlightCore auto-uses the cache
  (`fgcore/data/tile_cache/`) on startup if present, same
  zero-configuration pattern as the old India-only image. Missing tiles
  for an area just show blank with a hint to run the script for that
  region - not an error. **Load Map...**/**Clear Map** still let you load
  a single custom image instead (takes priority over the tile cache while
  loaded) - **Clear Map** puts the map back in its natural default state
  (tile cache + label overlay if fetched, else the bundled India image,
  else blank) rather than just clearing the custom image and leaving the
  map blank (a real bug, fixed session 33). **Session 85**: **Load
  Map...** now also accepts `.tif`/`.tiff`, not just PNG/JPG/BMP. If the
  file carries its own real-world georeferencing (common for a map
  cropped/exported from GIS software to cover a specific region) the
  top/bottom/left/right bounds are detected automatically and applied -
  no typing lat/lon by hand, and a dialog shows the detected values
  before the map loads. A plain (non-georeferenced) TIFF, or one in a
  projected coordinate system this doesn't attempt to reproject, falls
  back to the same manual bounds-entry dialog BMP/PNG/JPG already use.
- **Place names and borders overlay** (session 31): the same script with
  `--layer labels` added (e.g. `python scripts\fetch_map_tiles.py --region
  india --min-zoom 4 --max-zoom 11 --layer labels`) downloads a second,
  much lighter tile set (city/town names, political borders) into
  `fgcore/data/label_tile_cache/`, drawn directly on top of the satellite
  imagery wherever both are cached - the "satellite with labels" look. Purely
  additive: skip it and the map looks exactly as before, just unlabeled.
  **Fetch it for the same region/zoom range you fetched imagery for** - a
  label tile only ever draws on top of an imagery tile that's also cached
  at that exact zoom, so labels fetched for a zoom level with no matching
  imagery will silently never show up.
- **Airport names** (session 31): major airports (`fgcore/data/major_
  airports.csv`) now show up on the map automatically, with their name
  labeled once you're zoomed in close enough (same "not on top of each
  other at low zoom" behavior other markers already had) - no setup needed,
  and they can't be accidentally deleted via the map's right-click "Remove"
  (that's reserved for markers you've actually placed).
- **Session 94**: a persistent hint line now sits right above the map
  itself ("Right-click anywhere on the map to add a waypoint, emitter,
  or fly a pattern here...") - every placement action below lived only
  behind this right-click menu with nothing on screen saying so before
  this, the single easiest thing to miss in the whole app on a first
  look. Also, **Load Map...**/**Load Scenario...**/**Clear Map**/**Save
  Scenario...** now each have a tooltip spelling out the difference
  between "background image only" (Load/Clear Map) and "the full saved
  state - every emitter, SUT, routes" (Save/Load Scenario) - their
  similar names made it easy to click the wrong one expecting the
  other's behavior.
- **Right-click anywhere on the map** for:
  - **Add Waypoint Here** - names the point, then (session 70) asks the
    altitude/speed you want the aircraft to fly to reach it - pre-filled
    with its current altitude/speed, so clicking OK unchanged keeps the
    old heading-only behavior; changing either field actually commands a
    real climb/descent/speed change via Altitude Hold/Speed Hold, even if
    the aircraft is already airborne and moving (previously Speed/
    Altitude Hold only ever engaged automatically if the aircraft was
    still stationary on the ground). Clicking Cancel adds no waypoint at
    all. Once confirmed, it's added as a marker, appended to the Route
    Manager's route, and the route activates automatically - the aircraft
    heads there on its own, no separate "Activate Route" click needed.
    Adding a second (or third, ...) waypoint while the aircraft is still
    flying toward an earlier one doesn't jump the Navigation panel to the
    new one - it queues (each with its own altitude/speed remembered),
    and the panel automatically advances to each one in the order you
    added them, as each is actually reached.
  - **Add Emitter** submenu - **Static**, **Airborne**, **Marine**, or
    **Ship**. All four show up as map markers and in the Emitters tab with
    live range/Angle of Arrival relative to your aircraft. **Airborne**
    additionally supports live position control - see "Emitters" below
    and `INSTALL.md` Step 7 for the one-time setup. A plain Add Emitter
    always starts stationary - see the Emitters/Patterns tab for moving
    ones. **Session 71**: now asks for a **Name**, **Detection range
    (km)**, and **Mast/antenna height (m AGL)** in one dialog when you add
    it - previously it only ever asked for a name, so the detection-range
    ring on the 2D map could never actually be turned on for any
    emitter, and nothing had a real height for
    line-of-sight calculations to use. Set range to 0 for no ring.
  - **Fly Pattern Here** submenu (New Airborne Emitter / Main Aircraft
    (SUT)) - Circle/Racetrack/Figure-8/S-Turn, right here, no trip to
    the Patterns tab needed. Picking one pops a small dialog (session 36,
    user ask: "make an option where can set how big the pattern should
    be") to set dimensions/altitude/speed/repeat before it starts,
    pre-filled with sensible defaults - Cancel starts nothing. The
    pattern's own real flight **start point** lands exactly on where
    you right-clicked - previously the click was used directly as the
    pattern's *center*, offsetting the real start by the pattern's own
    radius/half-length for a large Circle or Racetrack (Figure-8 and
    S-Turn already started exactly at their center, so the fix is a
    no-op for those two - same as it is for the tree's own
    click-to-place above). The dialog also has a **Direction: Clockwise**
    checkbox (Circle/Racetrack/Figure-8 - checked by default) or, for S-Turn, a
    **Sweep left first** checkbox instead - see the scenario options
    tree section above for the full description of both. For the
    Main Aircraft (SUT) branch only (session 83), this dialog also
    offers a **Teleport aircraft to start** checkbox - instead of
    flying/taxiing over to the pattern's own start point and letting
    pursuit guidance capture it, the real aircraft's position,
    altitude, heading, and speed are all set directly the moment the
    pattern starts. The status bar briefly reads "Teleporting to
    *pattern* pattern start..." for up to a few seconds right
    afterward (session 83's own final review found and fixed a real
    bug here: telemetry keeps arriving faster than the teleport
    reaches FlightGear, so pattern tracking deliberately ignores every
    sample until the aircraft is actually confirmed at the start point
    - or falls back to normal tracking from wherever it really is if
    that confirmation never arrives within a few seconds). Unchecked
    by default; a brand-new airborne emitter has no real flight
    dynamics to teleport, so it never offers this option. Every SUT
    pattern, teleported or not, also drops a small distinctive flag
    marker on the map at the pattern's own start point - a fixed
    reference point, separate from the aircraft's own live position
    marker. It's cleared whenever the SUT pattern ends, by any path
    (the explicit **Stop SUT Pattern** button, a non-repeating pattern
    finishing its one pass naturally, or starting a plain Fly-To
    waypoint target instead) - not only the explicit Stop button.
  - **Straight-Line Run From Here** submenu (New Airborne Emitter /
    Main Aircraft (SUT)) - arms the same two-click mechanism the
    scenario options tree's own **Straight-Line Run** entry already
    uses (see above), just started from the right-click menu instead:
    this click is point **A**, the next left-click on the map is point
    **B**, no dialog.
  - **Start Multi-Point Route Here** submenu (New Airborne Emitter /
    Main Aircraft (SUT)) - a new multi-point version of Straight-Line
    Run. This click is point **1**; left-click anywhere else on the map
    to add more points, with a live dashed yellow line and numbered
    dots previewing the route as you build it. Right-click again for
    **Finish Route (*N* points)** (offered once you have 2 or more
    points) or **Cancel Route**; **Escape** also cancels at any time.
    No dialog step - like Straight-Line Run, it flies the route once
    (not repeated) at the same default pattern altitude/speed. Works
    the same way in both Live Mode and Simulation Mode. Panning while
    building a route only works via the scroll wheel (zoom) - a
    click-drag adds a point instead of panning the view, so reposition
    the map by zooming or finish/cancel first if you need to pan.
  - **Add Route Waypoint To** -> *[emitter name]* - listed for every
    currently-placed airborne emitter, whether or not its control dialog
    happens to be open (a real gap fixed after user report - it used to
    only offer emitters with an already-open dialog) - pops a small
    **Altitude for this waypoint / Speed for the whole route** prompt
    (session 37, pre-filled from whatever's already in the control
    dialog's own fields) before appending the clicked point to that
    emitter's route table; opens its control dialog automatically if it
    wasn't already (see "Emitters" below). Cancel adds nothing. Requires
    at least one live telemetry sample to have arrived since launch, same
    as the Emitters tab's own table below.
- **Right-click directly on an existing marker** to **Remove** it - deletes
  it from the map immediately (no confirmation prompt). For an airborne
  emitter, this also frees its FlightGear slot and closes its control
  dialog if one's open, so nothing keeps controlling a marker that's gone.
- **Right-click directly on an existing emitter's marker** also offers a
  **Standoff Orbit Around This** submenu (New Airborne Emitter / Main
  Aircraft (SUT)) - the same Standoff Orbit dialog the scenario options
  tree's own **Standoff Orbit** entry already uses (see above), without
  a trip to the tree.
- **Stop a pattern from the map** (session 35) - right-clicking anywhere
  offers **Stop SUT Pattern** whenever the main aircraft is flying one;
  right-clicking directly on an airborne emitter that's flying one offers
  **Stop "[name]"'s Pattern** next to Remove. Same actions as the Patterns
  tab's own Stop SUT Pattern/Clear All Emitter Patterns buttons, just
  reachable without leaving the map.
- **+ / -** buttons zoom (same as mouse wheel, which still works too,
  anchored at the cursor either way). Session 60 fix: these were
  genuinely invisible before (a real bug, not a style choice) - the
  app-wide button padding left zero room for a single-character label to
  render in. Now visible as a small square button. Session 61: zoom-out
  no longer stops at a whole-continent view - it now goes all the way
  out to the whole planet (user ask: "let's have it upto how much ever
  we have off the map"). Zooming back in works normally from any point.
  **Session 85**: that whole-planet floor is still exactly how it
  behaves with no custom background loaded - but with one loaded (Load
  Map... above), zoom-out now stops once that image already fills the
  view, instead of being able to zoom out indefinitely into a shrinking
  island of actual map surrounded by blank space. **Session 92**: the
  same "stop once real content fills the view" treatment now also
  applies per basemap layer (Satellite/Standard/Terrain, below).
  **Session 97**: Satellite no longer reaches the whole planet either -
  it was a real bug (a stray whole-world leftover in its tile cache from
  before the India-only fetch was the norm, not an intentional "world
  scope" fetch), now deleted, so all three basemap layers consistently
  floor out at India's own edge. Zoom-IN is now bounded the same way:
  each layer stops at its own deepest actually-fetched zoom level
  (Satellite 12, Standard/Terrain 10 as of this session) instead of
  letting you zoom in 7+ levels past any real tile into a blank "No
  cached tiles" area. **Session 98**: Standard/Terrain were fetched
  deeper (zoom 12) for Karnataka specifically, so their zoom-in ceiling
  is now 12 everywhere - which on its own would have made the rest of
  India (zoom 11-12 only exists for Karnataka on those two layers) go
  blank once zoomed in past 10. Fixed by having the map fall back to the
  nearest coarser zoom level's tile (cropped and scaled up to fill the
  gap) wherever the exact zoom wasn't fetched - the same thing every
  tiled-map viewer does while a sharper tile is still loading, except
  here it's permanent for areas that were never fetched that deep. Only
  genuinely unfetched areas (no tile at any zoom level) still show the
  "No cached tiles" message. **Session 100**: tiles on all three layers
  looked blocky/pixelated when zoomed in - not a data-depth problem (the
  zoom-in ceiling above was already working correctly), but a missing
  render hint: every tile gets scaled when drawn (fractional zoom levels,
  the coarser-tile fallback above), and without `SmoothPixmapTransform`
  set on the painter, Qt scaled it with nearest-neighbor instead of smooth
  interpolation. Fixed by enabling that hint; no tile data changed.
  **Session 101**: Satellite specifically was missing most of its zoom
  4-7 tiles across India (only a thin central strip was cached) - a real
  gap in `fgcore/data/tile_cache` left over from session 97's cleanup,
  not a code bug. Since the default/reset view sits in that zoom range to
  fit all of India on screen, this looked like "half the map not
  rendering" in satellite view specifically (Standard/Terrain already had
  full zoom 4-7 coverage). Fixed by backfilling the missing tiles.
  **Session 105**: the zoom-out floor depends on this widget's own
  current size (a bigger window needs less zoom-out room to fill with
  the same bounds) and was only re-checked when you actually touched
  zoom - so maximizing the window right after opening FlightCore (common
  workflow) could leave the view sitting at the smaller, pre-maximize
  size's more permissive floor, showing more blank margin than the cap
  was meant to allow, until the next zoom action quietly fixed it.
  Resizing the window now re-applies the floor/ceiling immediately
  (zoom only - it never moves what's already centered on screen).
- **Lock Map** disables wheel-zoom and drag-pan, so the view can't be
  nudged by accident - the +/- buttons and Reset View/Center on Aircraft
  still work, since those are deliberate.
- **Fullscreen** expands just the map to fill the screen (Esc or the
  button again to exit) - the rest of the window doesn't move around
  while it's up.
- **Reset View** reframes India (or your loaded map's bounds);
  **Center on Aircraft** recenters on the current position.
- **Show:** toggle the aircraft trail, per-emitter trails, and the markers
  layer independently. Each airborne emitter gets its own trail; a
  loaded session Replay's route/position/emitters aren't affected by these
  toggles (there's no separate show/hide for replay yet - it's always drawn
  while a session is loaded, including every emitter that was present
  during that session - see "Replay" below).

(Stale note removed session 33: this used to say airports were no longer
shown on the map at all - true from session 12 through session 30, but
session 31 put major airports back as an always-on, zoom-gated reference
layer per explicit user request - see "Airport names" above. Route
Manager's airport search/add is still the only way to add one to a
route, though - the map's own airport labels are read-only reference
data, not something you place or remove.)

## Aircraft (SUT) tab

### Telemetry

Read-only, updates in real time: position, altitude (MSL and AGL),
airspeed/groundspeed, vertical speed, heading, pitch/roll, turn radius,
throttle, RPM, fuel, on-ground state.

**Session 55 - live latency readout** (user ask: "i want to know the
delay in ms of data shown live... how long it takes to send and receive
packet and elapsed final"), at the bottom of this panel:
- **Packet Interval** - real time between consecutive UDP telemetry
  packets actually arriving from FlightGear (not an assumed rate).
- **Data Age** - how long ago the last packet arrived, ticking up
  continuously (refreshed once a second independently of new packets) so
  it visibly climbs if the feed stalls instead of always reading ~0.
- **Last AP Command** - the real telnet round-trip time of the most
  recent autopilot command sent for the main aircraft (heading bug,
  speed/altitude hold, the periodic state poll, etc.).

The same kind of number for each **airborne emitter** (its last position
push's round-trip time and how long ago that was) shows separately as
"Update RTT (ms)"/"Data Age (ms)" columns in the Emitters tab's table,
and in that emitter's own control dialog - not mixed in with the SUT's
own numbers here, since they go over the same telnet connection but are
otherwise unrelated to each other.

### Autopilot

One row per axis - **Heading**, **Altitude**, **Speed** - each a dropdown
of every mode FlightGear's own default autopilot actually supports for
that axis (this matches the real Autopilot Settings dialog, not a made-up
subset):

- **Heading:** Off, Wings Level, Heading Bug, True Heading, NAV1 CDI
  Course
- **Altitude:** Off, Vertical Speed, Pitch Hold, FPA Hold, Altitude Hold,
  AGL Hold, NAV1 Glideslope
- **Speed:** Off, Speed (Throttle), Speed (Pitch), Mach (Throttle), Mach
  (Pitch)

Pick a mode, set the target value in the spinbox next to it (where the
mode needs one - e.g. Altitude Hold needs a target altitude, Wings Level
doesn't need anything), click **Apply**. The small "FG: ..." text on the
right of each row shows what FlightGear's autopilot is *actually* doing
right now (polled every second), not just the last command sent - if it
says something different from what you applied, the aircraft's autopilot
either doesn't use these properties or something else changed it.

**Custom Property** underneath: raw get/set against any FlightGear
property path, for anything without a dedicated control above - useful
for aircraft with their own non-default autopilot, or just to sanity-check
the telnet connection is alive.

**Note on non-default aircraft:** this all writes to FlightGear's generic
autopilot properties (`/autopilot/locks/...`), which is what any aircraft
without its own custom autopilot XML uses (confirmed this covers the
Jaguar and most default/fighter aircraft) - but an aircraft that ships its
own custom autopilot logic may use different property paths entirely, in
which case use Custom Property against that aircraft's real paths
instead.

### Navigation

Shows live progress toward wherever you last told the aircraft to go (via
the map's "Add Waypoint Here", or a Route Manager destination): **Target**
name, **Bearing to Target**, **Distance Remaining** (nm and km), **ETA**,
and **Heading Error** (how far your current heading is off from the
bearing you'd need). All computed live from the aircraft's real position,
every telemetry sample. **Clear Target** stops tracking. Reaching a target
(within ~1.5 km) with nothing else queued behind it now automatically
stops tracking it too, the same as clicking Clear Target yourself - real
bug fixed after a live report: the autopilot used to keep recalculating
and re-commanding a heading toward that same fixed point forever, and once
a fast aircraft had flown past it, the bearing swung toward "behind you",
so it kept commanding a turn back around instead of ever leveling out -
visible as a sustained, never-resolving bank angle well after "arriving".
Reaching one queued waypoint still correctly advances to the next one, as
before - only the last/only target in the queue now auto-clears.

**Session 50, real live bug fixed**: "even adding waypoint doesnt work
its doesnt go to waypoint or do anything" - setting a waypoint only ever
engaged Heading Bug, the same gap sessions 39/40/42 had already fixed for
patterns specifically but never ported here. A stationary aircraft given
a waypoint now also gets Speed Hold and Altitude Hold engaged (at the
same generic defaults the Patterns tab itself defaults to) to actually
get it moving and climbing - an aircraft already flying keeps its own
real speed/altitude untouched, only its heading changes, same as before.
Also picked up the same "don't bank a grounded or too-low aircraft"
protection sessions 43/44/48 already gave the SUT pattern feature.

### Route Manager

Drives FlightGear's own built-in Route Manager (not a custom flight-plan
engine) - so anything you set here is exactly what FlightGear itself sees
under `/autopilot/route-manager/...`.

- **Airports**: search by name or ICAO (type-ahead), then **Add to
  Route** or **Set as Destination**. This is now the way to find and use
  airports - there's no bulk "load all airports onto the map" anymore.
- **Departure**/**Destination**: enter an ICAO (e.g. `VABB`) and
  optionally a runway, click **Set**.
- **Cruise**: target speed (kt) and altitude (ft), click **Set**.
- **Route Status**: **Refresh Status** pulls the current total
  distance/distance remaining/ETE/flight time/next waypoint from
  FlightGear. **Activate Route** engages the route manager's own
  navigation (this also happens automatically when you add a waypoint via
  the map's right-click menu). **Fly ILS Approach** couples the autopilot
  to the tuned ILS (NAV1 course + glideslope) toward the destination -
  **read the tooltip on that button**: it does not flare or land, and
  automatically hands control back once altitude drops below the decision
  height (you'll see a status-bar message when that happens). NAV1 must
  already be tuned to the destination's ILS frequency/course yourself
  first.
- **Waypoints**: type a waypoint in FlightGear's own route-manager syntax
  (see the field's tooltip for the exact format, e.g. `VABB@900` for an
  airport with an altitude) and **Add**, or **Remove First** / **Clear
  All**. The table below is best-effort (only the next waypoint is
  confirmed reliable - the full multi-waypoint table needs re-verifying
  against a live FlightGear session).

## Emitters tab

### Emitters

Add emitters via the **map's right-click menu** (see above), not here -
this section is the live readout plus (for Airborne) the control point.
A plain **Add Emitter** always starts stationary (0 kt) - for a moving
one, use the Patterns section below or the map's **Fly Pattern Here**
submenu instead.

**Every emitter now gets a permanent per-kind label and its own distinct
color the instant it's added (session 54, generalized to every kind in
session 97)** - airborne is "A1"/"A2"/..., static is "S1"/"S2"/...,
marine is "M1"/"M2"/..., ship is "SH1"/"SH2"/..., each kind numbering
independently. The label/color stay fixed for as long as that emitter
exists, even as others of the same kind are added/removed around it, and
are used consistently everywhere the emitter appears: the map (marker,
and for airborne also its trail/planned-pattern preview), the table's
own "#" column below (colored badge), and the Active Routes/Cross-
Reference/Chain Log tables' name columns. Before session 54, every
airborne emitter shared one color and could be genuinely hard to tell
apart on the map with several running at once; before session 97, only
airborne had this at all - static/marine/ship each just shared one color
for the whole kind with no individual numbering.

**Session 97**: removing an emitter and adding a new one of the same
kind now reuses the lowest free number instead of climbing forever (e.g.
remove A1, add a new airborne emitter, it becomes A1 again, not A3) -
safe because every place that logs a label (pattern events, Chain Log
export) snapshots the string at the time, keyed alongside the emitter's
own permanent marker id, so a reused label never corrupts an
already-written historical row.

The map also now shows a small legend (top-right, appears once there's
something to show) with one section per emitter kind present, listing
each emitter's label/name/color, the SUT, and the planned-pattern-vs-
actual-trail line styles.

- **Session 94**: this whole group is now collapsible (click its header
  to expand/collapse, same as the Aircraft tab's own Flight/Route
  Manager/Data Logging/Console sections) - starts expanded, so collapse
  it once you've set it up and it stays out of the way for the rest of
  the session instead of always taking up the same space as the live
  tables below it. The two experimental checkboxes just below the
  Install button also now have a visual separator and italic styling,
  so they read as clearly optional/separate from the actual required
  setup step.
- **Airborne Emitter Setup**: one-time setup for live-controlled airborne
  emitters - see `INSTALL.md` Step 7. Set the **FlightGear home
  ($FG_HOME)** path (Browse if the default doesn't look right for this
  machine) and, optionally, an **Emitter model** path (session 33 -
  defaults to the stock `Models/Aircraft/F-15-lowpoly.xml`; enter any
  other model path relative to FG_ROOT, e.g. an installed Jaguar's own
  `Aircraft/jaguar/Models/jaguar.xml`, to make every airborne emitter
  look like that instead - applies to all of them at once, not a
  per-emitter choice). Click **Install Emitter Control Script**.
  Reinstall (same button) any time either field changes - it needs a
  FlightGear restart to take effect, since Nasal only loads it on
  startup. **If an emitter shows on the map but never appears in
  FlightGear itself**, this step either wasn't done on this machine, was
  done but FlightGear wasn't restarted after, or $FG_HOME is wrong for
  this specific install - FlightCore checks for this automatically after
  Connect now and shows "Airborne emitter script not detected..." in the
  status bar if so, instead of the emitter just silently never showing up.
  **If only SOME emitters (e.g. beyond the 8th) never appear** while
  others work fine, a different message ("Installed emitter script is
  out of date...") means the *installed copy* predates a slot-count
  increase (session 35) - click **Install Emitter Control Script** again
  and restart FlightGear to pick up the current version.
- **Platform Library...** (session 108, button right under **Install
  Emitter Control Script**): one row per emitter kind, each a small
  "platform" bundle in the spirit of STK's platform-carries-its-own-
  sensors model, built entirely in FlightCore (offline, no outside
  assets):
  - **3D model in FlightGear** (Static, Marine, Ship): what that kind
    looks like inside FlightGear itself. **Static** ships with
    FlightCore's own procedurally-built ground radar (an olive trailer,
    equipment shelter, mast and grey parabolic dish, ~10 m tall, dish
    pointing along the emitter's **Facing**). **Marine** and **Ship**
    default to none, i.e. map-only exactly as before - Browse to an `.ac`
    file or type a FlightGear-relative model path (e.g. `Models/...xml`)
    to give them one. **Reset** goes back to the default. Airborne's
    model is still the **Emitter model** field above, not here.
  - **Default radar / Default EOIR sensor** (all four kinds): what
    **Add Emitter** pre-selects for a newly placed emitter of that kind.
    You can still change both in the Add Emitter dialog; existing
    emitters are never changed.
  - Model changes only reach FlightGear after **Install Emitter Control
    Script** + a FlightGear restart (FlightGear can't swap a loaded
    model). After Connect, FlightCore checks the installed script: "...
    predates placed objects" or "...model changed" in the status bar
    means click Install again and restart FlightGear.
  - Placed models sit on FlightGear's own terrain - FlightGear works out
    the ground height itself, so a model appears on the ground once that
    area's scenery has loaded (it may sit at the wrong height for about a
    second right after being placed). Up to **8 per kind** show in
    FlightGear at once; a 9th still works on the map and in every
    detection calculation, it just has no 3D model (the status bar says
    so).
- **Enable emitter chase view** (session 35, experimental, off by
  default): lets you view an airborne emitter in 3rd person from
  FlightGear's own 3D view (see the control dialog's **View This Emitter
  (3rd Person)** button below) - only takes effect when FlightGear is
  launched via FlightCore's own **Flight tab** launcher (adds a
  `--config=` flag there), and unlike everything else on this page, this
  specific mechanism hasn't been confirmed against a real FlightGear
  session yet - please try it and report back what happens.
  **Session 58 fix**: this used to fail immediately with FlightGear's own
  "Fatal exception - not well-formed" dialog the moment it was enabled -
  a malformed XML comment in `flightcore_emitter_view.xml` (a literal
  double-hyphen, which the XML spec forbids inside a comment) meant the
  file could never even be loaded at all, regardless of anything else.
  Fixed - please try enabling it again; the view's actual behavior (does
  the camera correctly follow the selected emitter) still hasn't been
  confirmed live, so let me know what you see now that it can load.
- **Enable fast emitter position feed** (session 57, experimental, off by
  default, user ask: "we need 15 ms or even less per emitter"): switches
  emitter position updates from telnet to a fire-and-forget UDP channel
  (FlightGear's own generic-protocol INPUT mechanism - the same feature
  this app's own telemetry stream already uses in the OUTPUT direction).
  Even a perfectly efficient telnet round trip still costs FlightGear's
  own real per-command service delay (~0.3-0.4s) - this is the only way
  to get meaningfully below that, since it never waits for a reply at
  all. **Two things need to happen for this to actually work**: (1) click
  **Install Emitter Control Script** again after checking this box (it
  also installs `flightcore_emitter_feed.xml` into `<FG_ROOT>/Protocol/`
  - needs FG_ROOT set on the Flight tab first), and (2) restart FlightGear
  so the new `--generic=socket,in,...` launch flag takes effect. Covers
  the 24 "live emitter" slots only - session Replay's own 8 reserved
  ghost slots always stay on telnet, so the two mechanisms never fight
  over the same property. Like chase view above, this hasn't been
  confirmed against a real FlightGear session yet - please try it and
  report back what the Emitters tab's own **Update RTT (ms)** column
  reads once it's on (should be dramatically lower, ideally single-digit
  milliseconds, not the ~300-400ms+ telnet's own round trip costs).
  **Session 59 fix**: that column used to go stale (frozen, or Data Age
  climbing forever) the moment this feed took over from telnet, since
  only telnet updates were ever timed - it now times the fast feed's own
  send too, so the numbers actually reflect whichever channel is live.
  **Session 66**: found (via profiling, not a guess) that FlightGear was
  actually polling for fresh positions 5x more often than FlightCore
  bothered to generate any - raised FlightCore's own update rate from 4Hz
  to 20Hz to match, after first fixing an unrelated O(N^2) table that was
  eating most of the old tick's own budget. Also shortened the Nasal
  script's cosmetic easing window to match the faster rate - **click
  Install Emitter Control Script again and restart FlightGear** to pick
  up both.
- **Session 94**: every acronym/easily-confused column header below
  (AOA, Update RTT, Data Age, SUT RWR, Emitter RWR, EOIR %, Detection %)
  now has a real tooltip - hover the header itself for a plain-English
  explanation instead of needing to come back to this page.
- **Table**: every emitter you've added, with live **Lat/Lon/Altitude/
  Heading/Speed**, **Range** and **AOA** (Angle of Arrival, degrees
  relative to your aircraft's nose - 0 = dead ahead, positive = right,
  negative = left - works for every kind, static/marine/ship included,
  since it's always measured from your own nose out to the emitter) -
  updates every telemetry sample. **Roll / Pitch / Turn Radius** (session
  37) round this out for actually-turning airborne emitters: Roll is the
  same coordinated-turn bank the control dialog's Live tab already
  showed, Turn Radius its derived radius in km. **Session 62 update**:
  Roll no longer snaps instantly to its exact target value the moment a
  turn starts/ends - it now rolls in/out at a realistic rate (like a real
  aircraft's control authority, not an instant jump), and Pitch is a
  genuinely derived value from a real climb/descend capability (see
  "Manual" control below) instead of the old hardcoded 0.0 - still 0.0
  for level flight, but a real number while climbing/descending toward a
  newly-edited altitude. All three show "--" for a static/marine/ship
  emitter, or an airborne one that isn't currently turning/climbing.
  **Session 59 fix**: the live Turn Radius number was always exact
  (re-verified with a closed-loop simulation - zero drift across a full
  lap) - what could
  actually look wrong flying a tight/fast turn was FlightGear's own
  cosmetic smoothing window in `flightcore_emitters.nas` being longer
  (0.4s) than how often a fresh position now actually arrives (~250ms),
  which meant the displayed model perpetually trailed behind the true
  position/bank instead of ever catching up - visibly cutting inside the
  configured radius. Shortened to 0.15s - **click Install Emitter Control
  Script again and restart FlightGear** to pick it up.
  **Update RTT (ms) / Data Age (ms)** (session 55): the real telnet
  round-trip time this emitter's last position push actually took, and
  how long ago that was - "--" for a static/marine/ship row (never goes
  over telnet at all) or an airborne one that hasn't had its first
  position push answered yet. **Session 56**: these numbers should now
  read far lower with several emitters active - a real queueing bug used
  to make each additional simultaneously-moving emitter wait in line
  behind every other one's own telnet round trip (measured live: up to
  3000-4000ms for whichever emitter was last in line); several emitters'
  updates now travel together in one shared round trip instead.
  **Session 66**: a separate, real cause of occasional Data Age
  spikes (a brief jump across several emitters at once, then back to
  normal) was found and fixed - persisting an emitter's position for
  restart-recovery used to commit to disk once per emitter every single
  tick; now it's throttled to once a second per emitter and batched into
  one shared commit, removing a real source of occasional GUI-thread
  stalls that briefly delayed every emitter's update together.
  **Detection %** (session 76 - sub-project 1 of a 3-part STK-inspired
  radar detection engine, see `PROGRESS_LOG.md`): real, physically-
  grounded probability (0-100%) that the SUT would actually be detected
  by this emitter's radar right now - not pure geometric visibility.
  Computed from real slant range, real terrain occlusion (a 1Hz-
  throttled line-of-sight check against real elevation data), and the
  SUT's own aspect-dependent radar cross-
  section, via the exact single-pulse Swerling Case 1/2 closed-form
  result (`Pd = Pfa ** (1/(1+SNR))`). Shows **"--"** whenever a real
  probability can't be computed for this reading - in practice this
  means one of: the emitter's own **Radar type** is "None"; no SUT
  telemetry has arrived yet this session (nothing to compare the emitter
  against until the first sample lands); the elevation grid failed to
  load entirely (LOS itself can't be computed, so neither can Detection
  %); or, for an **airborne** emitter, it's been added but hasn't had
  its first live position tick yet. (The SUT's own **Radar profile** is
  not a real cause of "--" - it always has a real value, defaulting to
  **Large aircraft** even before you've touched the combo.) Shows a real
  **0%** rather than "--" for an otherwise-configured pair that terrain
  is currently blocking - that's a genuine computed result (zero
  probability of detection), not a missing value. Updates on the same
  ~once-a-second cadence as the LOS lines, not every telemetry sample.
  - **Radar type** (Add Emitter dialog, session 76): pick which built-in
    radar preset this emitter uses for detection modeling - **Long-range
    search radar** (detects 1 m² at 400 km), **Fire-control radar**
    (150 km), **Short-range acquisition radar** (50 km), or the default
    **None (geometric LOS only)**, which keeps every existing LOS/range-
    ring behavior completely unchanged (no Detection % computed for that
    emitter - always "--").
  - **Facing (deg)** / **Sector width (deg)** (Add Emitter dialog,
    session 104): two new fields shown only for **Static**, **Marine**,
    and **Ship** emitters - **Airborne** already has its own tracked
    flight heading and never offers these two fields at all. Facing is
    the compass bearing this emitter's own sensor points, 0 = north;
    Sector width is the full field-of-regard centered on Facing, and
    defaults to **360°**, which reproduces today's existing
    omnidirectional behavior exactly if left untouched. Narrowing Sector
    width gates BOTH of this emitter's detection mechanisms at once: the
    **Detection %** column above, and the **Emitter RWR** passive-
    intercept check below (that emitter's own "detects the SUT"
    direction) - once the SUT's true bearing from the emitter falls
    outside the sector, both read a hard "no" (0% / No) regardless of
    range or line-of-sight, exactly as if terrain were blocking it.
  - **Enable real-RF parameters** (Add Emitter dialog, session 105):
    an unchecked-by-default checkbox for **every emitter kind, including
    Airborne** (unlike Facing/Sector above). Checking it reveals 8 real
    radar parameters - **Transmit power (dBm)**, **Antenna gain (dBi)**,
    **Frequency (MHz)**, **Pulse width (us)**, **PRI (us)**, **Receiver
    bandwidth (MHz)**, **Noise figure (dB)**, **System losses (dB)** -
    pre-filled from whichever **Radar type** preset is picked (re-fills
    if you change the preset afterward), but freely editable per
    instance. Left unchecked, a newly-placed emitter keeps using the
    existing abstract **Detection %** calculation exactly as before this
    feature existed. Checked, **Detection %** is instead computed from
    the real monostatic radar range equation using these numbers - a
    genuine received-power-in-dBm calculation, not the old abstract
    spec-sheet range - and the new **Signal (dBm)** column (next to
    **Detection %**) shows that real number. Because this is real
    single-pulse physics rather than a manufacturer's spec sheet (which
    almost always assumes multi-pulse integration), the detection range
    you actually get from a preset's own real-RF defaults is noticeably
    *shorter* than that preset's abstract reference range - e.g. **Fire-
    control radar**'s defaults give 50% detection at ~57 km, not the
    abstract 150 km the preset's spec-sheet number implies. This is
    expected and documented (not a bug): real radars rarely make a
    reliable detection off one single pulse.
  - **Export PDW list...** (right-click a row, session 107): only enabled
    for an emitter with **Enable real-RF parameters** checked (greyed out
    with an explanatory tooltip otherwise - it needs real Pt/frequency/
    PRI/pulse width to export, which a legacy abstract-range emitter
    doesn't have). Picks a previously recorded Flight Log session, then a
    save path, and writes a CSV of individual pulses - importable
    straight into **Jaitra RF Studio**'s PDW Studio (the user's own
    hardware-control app for a real Keysight N5193A signal generator),
    for streaming to real RF hardware. Power is recomputed from that
    session's own real recorded SUT/emitter positions at every moment
    (via a one-way free-space link budget - a genuinely different
    physics model from Detection %'s monostatic equation, since a PDW
    represents a pulse directly intercepted, not reflected), resampled
    up from the ~1Hz logging rate to the emitter's own real PRI - so a
    short session can still produce many thousands of CSV rows. That's
    expected (real PRI rates are sub-millisecond), not a bug. Two known
    simplifications, documented rather than silently assumed away: the
    exported power only accounts for free-space path loss by range - no
    terrain line-of-sight gating during replay - and the SUT's own
    receive-antenna gain is a fixed 0 dBi (no setting for it exists
    anywhere in this app yet).
  - **SUT platform** (session 108): one combo, just before **Radar
    profile** on the same launcher row, that sets the SUT's **Radar
    profile**, **Transmit profile** and **IR/Visual signature** (all
    three described below) together - **Fighter**, **Stealth fighter**,
    **Bomber / Transport**, **AEW / Surveillance**, **Helicopter**, **UAV
    / Drone**. The three combos stay individually editable; changing one
    by hand so they no longer match a bundle shows **Custom**. It saves
    nothing of its own - the three settings are saved exactly as before.
  - **Radar profile** (session 76): a new combo next to **Aircraft** on
    the FlightGear launcher panel on the **Aircraft (SUT) tab** sets the
    SUT's own radar-cross-section preset - **Small fighter**, **Large
    aircraft** (the default), or **Low-observable** (session 105 adds
    **Bomber/Transport**, **Helicopter**, **UAV/Drone (small)**, and
    **Cruise missile (low-RCS)**, and widens every preset's aspect curve
    from 7 points/30° steps to 13 points/15° steps for finer resolution -
    the original 7 presets' own values at 0/30/60/90/120/150/180° are
    unchanged, this only adds detail between them) - each with its own
    aspect-dependent curve (0° = nose-on through 180° = tail-on), so the
    same emitter shows a different Detection % depending on both range
    and which way the SUT is actually pointed at it, and a stealthier
    preset reads lower at the same range/aspect than a bigger one.
    Persists across restarts the same way the Aircraft selection does.
  - **Two physics simplifications worth knowing**: aspect angle is
    derived from the SUT's heading (yaw) only - pitch/roll aren't
    factored in, so a SUT flying nearly overhead a radar reads a more
    nose/tail-on aspect than its real, closer-to-belly-on exposure would
    be. And a radar preset's "detects X m² at Y km" spec is interpreted
    as exactly 50% detection probability at that range/RCS/false-alarm
    rate - a real manufacturer's spec sheet sometimes quotes a different
    probability (e.g. 80% or 90%) for its stated range, so a preset's
    reference range isn't necessarily what a real radar's spec sheet
    would say if you looked it up.
  - **Emitter-vs-emitter detection is explicitly out of scope for this
    sub-project** - only the SUT has an RCS configuration here. The
    **Emitter Cross-Reference** table below also has a **Detection %**
    column, but it always shows "--"; that's a deliberate scope line
    (see `PROGRESS_LOG.md`), not a bug, kept as a placeholder column so a
    future emitter-RCS enhancement doesn't need a layout change.
  - **Not yet visually confirmed live** - verified with real, throwaway
    Python test scripts at every implementation step (including one
    close-range scenario that correctly produced ~100% detection,
    double-checked rather than assumed), but nobody has watched the
    actual Detection % column update against a real running FlightGear
    session yet. **Please check once:**
    1. Place a **static** emitter near the Delhi validation patch
       (roughly 77.0-77.3 E, 28.4-28.8 N - real terrain data lives here)
       with **Radar type** set to one of the three presets (not None).
    2. Fly the SUT closer to and farther from it, and through a turn so
       your aspect relative to the emitter changes - confirm **Detection
       %** shows a real number that visibly changes with range and
       aspect, rather than sitting frozen or stuck at "--".
    3. Add a second emitter with **Radar type** left at **None** and
       confirm its row always shows "--", regardless of range.
    4. Back on the **Aircraft (SUT) tab**'s FlightGear launcher panel,
       switch the **Radar profile** combo to a different preset and
       confirm the first emitter's Detection % changes for the same
       position - **Low-observable** should read noticeably lower than
       **Large aircraft** at the same range/aspect.
  **SUT RWR / Emitter RWR** (session 78 - sub-project B2 of the 3-part
  RWR-style detection decomposition, see `PROGRESS_LOG.md`): two new
  columns right after **Detection %**. Originally **airborne emitters
  only** (always "--" for Static/Marine/Ship); as of **session 104**
  both columns are computed for every emitter kind - "--" now means no
  SUT telemetry has arrived yet, or the relevant side's own preset
  (**Radar type**/**Transmit profile**) is "None," not "this kind has
  no antenna array." This is a *different physical mechanism* from
  **Detection %**: it models a Radar Warning Receiver passively picking
  up a transmission directly, not a radar detecting a reflection - so
  it's a plain **Yes/No**, not a percentage, and it depends on the
  8-antenna array geometry from the earlier antenna-array-geometry work
  (which side of the aircraft the signal comes from, and whether that
  side's antenna is blind at that elevation) as well as each side's own
  preset range.
  - **SUT RWR**: does the SUT's own antenna array detect this emitter's
    transmission (uses the emitter's own **Radar type** preset) - this
    mechanism already worked correctly for any transmitting emitter
    regardless of kind, so widening it to Static/Marine/Ship in session
    104 needed no new geometry, just running the existing check for
    those three kinds too.
  - **Emitter RWR**: does this emitter detect the SUT's transmission
    (uses the SUT's new **Transmit profile** preset, below) - i.e. can
    the emitter "hear" the SUT coming. For an **airborne** emitter this
    uses the same antenna-array mechanism as SUT RWR, just the other
    direction. For **Static/Marine/Ship**, the antenna array's blind-
    cone geometry is aircraft-mount-shaped and doesn't fit a ground/sea
    radar, so this instead checks real terrain line-of-sight, slant
    range against the SUT's own intercept range, AND whether the SUT's
    true bearing from the emitter falls inside that emitter's own
    **Facing**/**Sector width** (see above) - outside the sector, this
    reads a hard **No** regardless of range or line-of-sight, the same
    "hard no" as Detection % above.
  - **Transmit profile** (Aircraft (SUT) tab, FlightGear launcher panel,
    next to the existing **Radar profile** combo): which preset
    describes what the SUT itself transmits, for the **Emitter RWR**
    column above. Distinct from **Radar profile** (the SUT's
    *reflective* RCS, used by **Detection %**) - this one is the SUT's
    own *transmit* strength. Defaults to **Fire-control radar**.
  - **Not yet visually confirmed live** - same caveat as Detection %
    above; verified only with throwaway Python scripts this session.
    **Please check once:** add an airborne emitter within a few hundred
    km, fly the SUT so it's roughly ahead of/behind the emitter (not
    directly overhead/underneath), and confirm both new columns show
    **Yes** at close range and flip to **No** once you fly far enough
    away or the antenna geometry puts it in a blind octant.
  **RWR Scope window** (session 78 - sub-project B3 of the three-part
  RWR decomposition; redone in session 96 into an actual radar-style
  plot - see `PROGRESS_LOG.md`): a small circular display opens as its
  own window alongside Map (see the dock/float window notes above).
  Every emitter the SUT's own **SUT RWR** check (above) has actually
  detected is plotted as a colored dot at its real compass bearing and
  slant range from the SUT, nose always pointing up (it's heading-
  relative, so it turns with you automatically), inside concentric range
  rings labeled with their distance. No rotating sweep line. **Session
  104**: a blip now only appears once genuinely detected this way -
  previously every placed emitter within the selected range showed up
  unconditionally, regardless of SUT RWR/Detection %/EOIR %. This is a
  real behavior change for **Airborne** emitters too (not only new
  coverage for the other three kinds, which never fed the scope at all
  before this) - an emitter with no **Radar type** set simply never
  lights up here, the same as a missing/"No" entry in the Emitters
  tab's own SUT RWR column. Narrowing an emitter's **Facing**/**Sector
  width** (see above) has **no effect** on this check or on the Scope -
  the one-way SUT RWR mechanism never reads facing/sector at all; that
  gate only affects **Detection %** and **Emitter RWR** (below).
  A **Range** dropdown above the scope picks how far out it
  reaches - 10/20/40/80/160/320/640 km presets, remembered across
  restarts. Hover a dot to see which emitter it is and its exact range.
  This no longer shows the earlier 8-wedge passive-antenna display - that
  underlying SUT RWR/Emitter RWR physics (above) is unchanged and still
  real, it just doesn't have its own scope anymore; only the Emitters tab
  columns show it now.
  **EOIR %** (session 80 - first of three follow-on sub-projects, see
  `PROGRESS_LOG.md`): a new column, for **airborne emitters only** -
  "--" for Static/Marine/Ship, which have no EOIR sensor concept at all
  (unlike SUT RWR/Emitter RWR just above, which as of session 104 also
  work for those three kinds). Yet another *different* physical
  mechanism from both Detection % (radar
  reflection) and SUT RWR/Emitter RWR (radio reception): this models an
  electro-optical/infrared sensor seeing the SUT's own physical
  visibility/thermal signature directly - no transmission involved at
  all. It's a percentage like Detection %, gated by two independent
  checks: can the sensor resolve the SUT's size at this range, AND is
  the signal strong enough after atmospheric haze to clear the sensor's
  noise floor - both have to pass.
  - **EOIR sensor** (Add Emitter dialog, next to **Radar type**): which
    preset describes this emitter's own EO/IR sensor - "IR search and
    track" (50km-class) or "Optical tracking station" (100km-class).
  - **EOIR signature** (Aircraft (SUT) tab, FlightGear launcher panel,
    next to **Radar profile**/**Transmit profile**): which preset
    describes the SUT's own physical size/brightness as seen by an
    EO/IR sensor. Defaults to **Large aircraft**.
  - **Not yet visually confirmed live** - same caveat as every other
    detection column above; verified only with throwaway Python scripts
    and whole-branch code review this session. **Please check once:**
    add an airborne emitter with an EOIR sensor within its preset's
    range, confirm EOIR % rises as the SUT gets closer and drops to 0 at
    long range or through heavy haze, and that it reads near 0 for a
    target too small/dim to resolve even at close range (try the
    **Low-signature** signature preset for that last check).
  **Coverage Figures of Merit** (session 81 - second of the three
  follow-on sub-projects, see `PROGRESS_LOG.md`): a new **Start**/
  **Reset** button pair and a readout label directly above the main
  Emitters table - e.g. "Covered: 38% (4m 32s / 11m 58s)", or
  "Covered: -- (not started)" before the first Start. A live, manually
  controlled stat answering "how much of this flight was I detected by
  *anything*" - "covered" means at least one emitter currently shows
  **Detection %** >= 50%, **SUT RWR** = Yes, or **EOIR %** >= 50% (any
  one of the three columns above counts). Not persisted - it's
  per-session, in-memory only.
  - **Facing/sector note (session 104)**: since **SUT RWR** is
    deliberately never gated by an emitter's own **Facing**/**Sector
    width** (see the SUT RWR / Emitter RWR entry above), a
    Static/Marine/Ship emitter can count as "covering" the SUT through
    the SUT RWR column alone even while that emitter's own sector is
    pointed away from the SUT - that's intentional, not a bug, since
    SUT RWR models the SUT's own passive intercept, not the emitter's
    instantaneous facing. Only **Detection %**/**Emitter RWR** respect
    that emitter's sector.
  - **Start/Reset button**: click **Start** to begin accumulating;
    click it again (now reading **Stop**) to pause - pausing freezes
    the numbers but does NOT zero them, so **Start** again resumes
    adding to the same total. **Reset** is the only way to zero it,
    and works whether running or stopped.
  - A FlightGear **Disconnect** (clicking it in this app) pauses
    accumulation automatically - no extra step needed. A **silent
    stall** (FlightGear crashes, closes, or telemetry just stops
    arriving without you clicking Disconnect) also pauses it
    automatically, after up to a ~3 second delay - found and fixed
    during this sub-project's own final review, so a long stall
    doesn't quietly inflate the total.
  - **Not yet visually confirmed live** - same caveat as every other
    detection feature above; verified only with real tests against the
    actual tick method, not a live FlightGear session. **Please check
    once:** Start it, fly near a configured emitter and confirm the
    percentage/time climb roughly once a second, Stop and confirm it
    freezes, Start again and confirm it resumes (not resets), Reset
    and confirm it zeroes, and - the main thing this session's review
    added - close FlightGear (or pull its network cable) without
    clicking Disconnect here and confirm the total stops growing
    within a few seconds rather than continuing to climb.
  **Chain Log (SUT Custody)** (session 82 - third and final of the three
  follow-on sub-projects, see `PROGRESS_LOG.md`): a new group box below
  the Active Routes table, sharing the **Start**/**Stop**/**Reset**
  buttons above - this is the same session as Coverage Figures of
  Merit, just a different view of it. Answers a different question
  than the percentage above: not "how much of the time was I covered,"
  but "which *specific* emitter(s) have me right now, and did custody
  ever hand off cleanly?"
  - **Live readout**: "Covered by: E1, E3" (every emitter currently
    covering you, by name - lists more than one if several cover you
    at once), "GAP - no coverage" (nobody currently covers you), or
    "-- (not started)".
  - **Log table**: one row per interval, most recent first - which
    emitter (or "GAP"), when it started, when it ended (blank while
    still ongoing - its Duration keeps counting up live), and how
    long it lasted. A static/marine/ship emitter shows its plain name
    here (it has no "E#" label, but can still cover you via radar).
    Same facing/sector note as Coverage Figures of Merit above applies:
    a Static/Marine/Ship emitter can custody/cover you via the
    sector-independent **SUT RWR** column even when its own
    Facing/Sector width points elsewhere - intentional, not a bug.
  - **Export Chain Log...** button: saves the current log to Excel or
    CSV (pick the file type in the save dialog) for offline review.
    **Session 93**: Excel now gives each emitter its own worksheet (GAP
    intervals get their own sheet too, placed last) instead of one
    sheet with every emitter's intervals mixed together by timestamp -
    CSV stays one file (it can't have multiple sheets) but its rows are
    now grouped by emitter instead of interleaved by time.
  - **A pause (Stop, Disconnect, or the same silent-stall detection
    Coverage Figures of Merit uses) closes every currently-open row**
    rather than leaving it open across the gap - so if the SAME
    emitter is still covering you when you resume, you'll see TWO
    separate rows for it (one ending at the pause, one starting at the
    resume) rather than one continuous one. This is intentional - it
    keeps every row's own duration honest about what was actually
    observed, at the cost of looking "split" across a pause.
  - **Not yet visually confirmed live** - same caveat as every other
    detection feature above. **Please check once:** fly near one
    configured emitter and confirm the readout names it correctly;
    with two emitters covering at once, confirm both are listed;
    fly out of range of all of them and confirm a GAP row appears;
    Stop/Start/Reset and confirm the log behaves as described above;
    and confirm a Disconnect (or closing FlightGear outright) freezes
    the readout at a sensible state instead of leaving it stuck
    showing whoever covered you last - this exact bug was found and
    fixed during this sub-project's own final review, so it's worth
    specifically re-checking live.
- **Double-click an Airborne Emitter row** to open its control dialog -
  stays open and keeps updating live, doesn't block the rest of the app:
  - **Manual**: Latitude/Longitude/Altitude/Heading/Speed + Apply, same as
    before. Speed > 0 moves it continuously along the current heading.
    Applying here clears any active route (manual control always wins).
    **Session 62**: Lat/Lon/Heading still apply instantly (this is a
    manual reposition, not a maneuver), but a new **Altitude** now climbs
    or descends to it at a realistic rate (~1,500 ft/min) instead of
    teleporting there - watch the Emitters tab's own Altitude/Pitch
    columns update smoothly over the next several seconds. This only
    applies while **Speed > 0** (it's actually flying) - setting a new
    Altitude on a stopped/parked emitter (Speed = 0) applies it
    instantly instead, same as Lat/Lon/Heading, since a stopped emitter
    has no airspeed to climb with in the first place (**session 64
    fix** - this used to silently do nothing at all for a stopped
    emitter). **Session 63 (EXPERIMENTAL, not yet confirmed live)**:
    that real pitch value now also reaches FlightGear's own 3D model - a
    climbing/descending emitter should visibly tilt nose-up/down doing
    it, not just change altitude. Requires the same **Install Emitter
    Control Script** + restart FlightGear as any other FlightGear-side
    change here.
  - **Route**: fly a list of waypoints instead of a straight line - **Add
    Waypoint** (uses the Manual section's current lat/lon/altitude),
    **Remove Selected**, **Clear Route**, or **Generate...** for a preset
    **Circle**, **Racetrack**, or **Figure-8** pattern (each asks for its
    own dimensions - radius, or leg length/width, or loop radius - centered
    wherever you like). Set a **Speed**, choose **Repeat Route** (loops
    forever) or not (stops at the last waypoint), then **Start Route** /
    **Stop Route**. You can also build the route by **right-clicking the
    map** and choosing **Add Route Waypoint To** -> this emitter (offered
    for any airborne emitter, opening this dialog automatically if it
    wasn't already) instead of typing lat/lon by hand. **Session 72**: a
    hand-built route's own corners now fly a real banked turn (a fillet
    arc sized from the real achievable turn radius at your set Speed) -
    previously every corner on a custom route was an instantaneous,
    unbanked heading snap, a real zero-radius-turn bug. A corner too
    sharp for its own short adjacent legs still turns, just at a tighter
    radius than ideal, rather than overshooting past the waypoints.
    **Session 79**: fixed a second, separate bug in the same area - a
    short or sharp corner (small turn angle) could end before the bank
    angle had time to ramp up to what that turn radius actually needs,
    so the model visibly under-banked (and the live Turn Radius reading
    briefly showed a larger, wrong number) through quick direction
    changes specifically. The bank now starts rolling in slightly before
    reaching a sharp corner, not only once already inside it - the
    actual flown path was always correct either way, only the visible
    bank/displayed number lagged.
  - **Live**: position/heading/speed and, while a route is active, which
    waypoint (or leg/turn phase, for a Circle/Racetrack/Figure-8/Standoff
    Orbit/S-Turn pattern -
    those fly an exact continuous arc now, not a polygon of waypoints) it's
    on and the distance remaining - updates every second the dialog stays
    open. While actually turning, also shows a **Bank** angle and derived
    turn radius (session 33 - a real coordinated-turn bank, pushed to
    FlightGear so the model visibly banks into the curve, not just level
    while turning) - blank/omitted on a straight leg or a stopped emitter.
    The Emitters tab's live table (and every Excel/CSV/text Turn Analysis
    export) now shows turn radius in **both km and feet** (session 72).
  - **View This Emitter (3rd Person)** / **Stop Viewing** (session 35,
    experimental - see "Enable emitter chase view" above): switches
    FlightGear's own view to follow this emitter from the SUT's vantage
    point, like padlocking a bogey. A no-op unless the chase-view setting
    is on and FlightGear was launched via FlightCore's own launcher.
    **Session 54 fix**: removing the emitter you're currently viewing now
    automatically switches the view back to normal instead of leaving the
    camera pointed at a slot that no longer has anything in it.

  Up to **24 airborne emitters** can be live-controlled at once (32
  pre-allocated slots in the FlightGear-side script, minus 8 reserved for
  session Replay's own ghosts - 1 for the aircraft's own replay plus 7 for
  replayed emitters - see "Replay" on the Flight tab) - a 25th real emitter
  shares a slot with an earlier one, a known limit. **Session 67**: this
  now shows a status-bar warning naming both emitters the moment it
  actually happens, instead of silently letting two emitters drive the
  same FlightGear 3D model. Static/Marine/Ship emitters have no such
  limit. Routes aren't remembered across app restarts (same as manual
  altitude/heading/speed already weren't).
- **Active Routes**: every airborne emitter currently flying a route, at a
  glance - name, waypoint/segment progress, speed, repeat, distance to
  next - without opening each one's control dialog. Double-click a row to
  open/raise that emitter's dialog.
- **Emitter Cross-Reference**: range/bearing/AOA between every *pair* of
  emitters (not involving your own aircraft - the table above already
  covers that) - AOA is blank on a side with no heading. Airborne always
  has one (its own tracked flight heading); as of **session 104**,
  Static/Marine/Ship now get a real AOA too, since the Add Emitter
  dialog always supplies a real **Facing (deg)**/**Sector width (deg)**
  default (0.0/360.0) for those three kinds - every newly-placed
  Static/Marine/Ship emitter has a heading immediately, no extra step
  needed. Only emitters placed **before** this feature shipped (whose
  saved `facing_deg` is `None` from before the field existed) still show
  a blank AOA here, since nothing but Airborne had a tracked heading
  before this. Its own **Detection %** column
  (session 76) always shows "--" - emitter-vs-emitter detection
  probability is out of scope for this sub-project (see the Detection %
  entry above).

### Patterns

A dedicated way to fly a generated pattern (or a hand-built Custom
Waypoints route) without first placing an emitter, opening its dialog, and
clicking Generate. Five pattern cards, top to bottom: **Circle**,
**Racetrack**, **Figure-8**, **Standoff Orbit**, **S-Turn** (then the
Custom Waypoints card). Each card shows exactly the dimensions that define
its shape, a center lat/lon (**Use Aircraft Position** fills it from
where you currently are, if connected), altitude, speed, and whether to
**Repeat** forever or fly it once (every card except S-Turn - see
below). Defaults (room enough for a fast
aircraft's real turn radius at typical pattern speeds):

- **Circle** - diameter (10 km).
- **Racetrack** - length x diameter (15 km x 8 km), plus orientation.
- **Figure-8** - loop diameter (8 km), plus orientation.
- **Standoff Orbit** - a circle of a set **standoff radius** (10 km)
  around a target, for stand-off ESM/RWR orbits. On this card the
  center lat/lon *is* the target - type the target emitter's position.
  The easier way is the scenario options tree's **Standoff Orbit**
  entry: arm it and click an emitter's marker on the map, and the
  center is filled from that emitter for you. The orbit is fixed where
  the target was when it started - it doesn't follow a moving target.
- **S-Turn** - weaves right and left of a **base heading** (0 deg) by
  +/- the **sweep** angle (30 deg) using constant-radius turns (**turn
  radius**, 5 km), for a continuous aspect-angle sweep against a target.
  Each cycle is three turns (right by the sweep, left by twice the sweep,
  right by the sweep). It ends back on the base track line, pointing
  along the base heading, so the overall track runs exactly along the
  base heading with no sideways drift. With the defaults each cycle moves
  you 10 km forward (4 x radius x sin(sweep)). The weave stays on the
  right of the base track line (up to 1.3 km off it with the defaults)
  and touches it at the end of every cycle. **Weave cycles** (4) sets how
  many cycles it flies. Here the lat/lon is where the weave **starts**,
  not a center it returns to.
  - **No Repeat option, on purpose (not a bug).** Repeat works by
    jumping back to the pattern's start point and flying it again. An
    S-Turn ends tens of km ahead of where it started, so Repeat would
    teleport the aircraft back to the start at the end of every run.
    Use **Weave cycles** for a longer S-Turn instead. An S-Turn flies
    once and stops.

Straight-Line Run (point A to point B) has no card of its own - it's the
same thing as a 2-waypoint Custom Waypoints route, and the scenario
options tree's **Straight-Line Run** entry builds one from two map
clicks.

Two buttons per card:

- **Start [X] Pattern Here (New Emitter)** - creates a brand-new airborne
  emitter and flies it immediately.
- **Fly [X] With Main Aircraft (SUT)** - sends *your own* aircraft around
  the same shape instead. **Session 33 rewrite**: this used to chase a
  ~16-sided polygon of waypoints via the plain Fly-To mechanism, sized for
  cross-country navigation - a real bug, found live ("it doesn't circle
  with the points added on map"), since a default-sized pattern's polygon
  legs were often shorter than that mechanism's 1.5km "close enough"
  radius. Now flies the exact same continuous curve an airborne emitter
  does, tracked with real pursuit-guidance (aims the heading bug at a
  point a few seconds ahead on the curve, not a fixed corner) - and now
  genuinely **loops** if Repeat is checked (the old approach couldn't).
  **Stop SUT Pattern** (next to a live status line showing what it's
  currently flying, with dimensions/altitude, Speed Hold target, and - a
  live "tracking N m off the true curve" reading, updated every tick)
  ends it early and holds whatever heading/speed the aircraft was last
  given, same as any other completed Fly-To. **Real fix (session 38)**:
  the pursuit guidance above tracked progress by raw distance flown with
  no feedback about whether that distance was actually along the
  intended curve - it could (and did, confirmed via simulation) converge
  onto a smaller-than-configured circle. Now corrects progress against
  the aircraft's real position on the curve every tick, closing that gap
  - see PROGRESS_LOG.md's session 38 entry for the full story.
  **Session 39, a second real live bug** ("im in airport engine running
  just put the figure 8 pattern on the map the sut aint moving"): starting
  a pattern used to only ever command HEADING (via the Heading Bug axis) -
  if the aircraft was stationary with idle throttle, nothing would ever
  move it, no matter how correct the heading logic was. Starting a
  pattern now engages **Speed Hold (Throttle)** at the pattern's own
  configured speed - but only when the aircraft is actually stationary/
  taxiing (below 20 kt, or before the first telemetry sample). **Session
  41, a third real live crash caused by that same fix**: engaging Speed
  Hold UNCONDITIONALLY meant an aircraft already flying at real cruise
  speed (a fast jet at 250kt+) had its throttle instantly yanked down
  toward the pattern's own configured speed (Patterns tab default: 80kt)
  - confirmed live (read directly off the running session) as a genuine
  stall: groundspeed near 0, wild roll, nose pitched down, bouncing on
  the ground. If you're already flying at or above 20 kt when you start a
  pattern, your own throttle/speed is now left completely alone - the
  status line says "your own throttle (already flying)" instead of
  "Speed Hold N kt" in that case, and the corner-cutting fix above
  already tracks the curve correctly at whatever real speed you're
  actually flying, with no need to match the pattern's configured speed
  at all.
  **Also session 41**: a note now appears if a pattern's own tightest
  turn is smaller than what its governing speed can achieve without an
  unrealistically steep bank ("...it'll fly the tightest turn it
  actually can instead") - the aircraft was always going to gracefully
  fly the tightest circle it physically can rather than the literal
  impossible geometry (that's what the corner-cutting fix already
  degrades to), this just tells you up front instead of only showing up
  afterward as "why doesn't it match the shape exactly."
  **Also session 41**: the lookahead distance the pursuit guidance aims
  ahead of the aircraft now scales with your REAL speed (was a fixed
  0.5 km, tuned for the 80 kt default - far too short a horizon at a
  fast jet's real speed, which made joining/tracking a pattern feel
  aggressive and slow to settle) - smoother at any speed now, with slow/
  GA aircraft unaffected (the fixed 0.5 km floor still applies there).
  **Also session 41**: whichever mode a pattern (or a plain Fly-To)
  actually engages now shows up in the **Autopilot tab's own Heading/
  Speed dropdowns**, not just their separate live "FG:" readouts - so
  the tab's controls always visibly match what's really happening,
  instead of the dropdown silently sitting on "Off" while something else
  drives the aircraft underneath it.
  **Session 42, a fourth real live bug, found right after session 41's
  crash fix** ("now it has trouble flying its stick to the land" /
  "its going left right on land not flying at all"): starting a pattern
  had NEVER engaged anything on the **Altitude** axis at all - the
  pattern's own configured altitude was already shown in the status line
  but never actually commanded to the real autopilot. That gap was
  invisible while session 39-40's Speed Hold fix engaged unconditionally,
  because a stationary aircraft given full throttle with no altitude
  command just stalled and crashed (session 41's louder bug, masking this
  quieter one underneath). With the crash fixed, a ground-started
  aircraft now accelerates cleanly - and with nothing ever commanding the
  elevator, it just weaves down the runway chasing the heading bug at low
  speed, never climbing. Starting a pattern now also engages **Altitude
  Hold** at the pattern's own configured altitude, using the exact same
  mechanism the Autopilot tab's own Altitude control already drives -
  unconditionally (unlike Speed Hold above), since Altitude Hold
  converges smoothly via pitch/elevator rather than snapping a throttle
  target, so there's no equivalent stall risk to gate against. The
  Autopilot tab's **Altitude dropdown** now syncs to "Altitude Hold" too,
  same as Heading/Speed already did.
  **Session 43, a fifth real live bug, confirmed via live telnet diagnosis
  again**: even with Altitude Hold fixed above, a pattern started on the
  ground could spin in place instead of taking off ("heading to it
  randomly going around map") - Heading Bug steers by BANKING, which does
  nothing useful with weight on the wheels, and was found live driving
  the aircraft's ground-handling into a runaway spin (real heading
  cycling through the entire compass every few seconds while roll stayed
  near level). Starting a pattern (or a plain Fly-To) stops pushing new
  heading-bug bearings while the aircraft is genuinely on the ground -
  status line says "accelerating for takeoff before steering into the
  pattern..." - and only starts steering once telemetry confirms it's
  actually airborne.
  **Session 44 correction, confirmed live a THIRD time**: not pushing a
  new bearing turned out not to be enough - if Heading Bug was already
  engaged before touching down, the autopilot kept fighting for a bank
  toward whatever bearing was last set, forever, live data showed it
  frozen for 20+ seconds while the real heading still swung +-25 degrees.
  Starting a pattern (or a plain Fly-To) now actually turns the heading
  axis OFF the moment the aircraft is found on the ground (visible on the
  **Autopilot tab's Heading dropdown**, which now shows "Off" during this
  phase instead of a stale "Heading Bug"), and re-engages it fresh once
  airborne - including after a later touch-and-go mid-pattern. Speed
  Hold/Altitude Hold do the work of getting it off the ground with the
  ailerons genuinely neutral; pursuit steering picks up automatically the
  moment it's airborne.
  **Session 46, live-diagnosed hunting/oscillation while actually flying a
  pattern** ("not able to fly in CIRCLE correctly... the way its taking
  turns"): a fast aircraft on a small/tight pattern could visibly hunt -
  bank oscillating rather than holding steady - because the lookahead
  point (session 41's speed-scaled distance) worked out to a much bigger
  swept ANGLE around a small circle than a large one; confirmed live at
  roughly 80 degrees of arc ahead on a ~2km-radius circle at ~540kt, well
  outside the ~20-30 degree range that tracks smoothly. The lookahead is
  now also capped at whatever distance keeps that swept angle around 25
  degrees on the pattern's own tightest turn - a no-op for any pattern
  whose size already dwarfs the speed-scaled lookahead (most patterns,
  most speeds), only kicking in for a genuinely small/tight pattern flown
  fast. Applies to circle, racetrack, and figure-8 alike (whichever
  segment's own turn is tightest).
  **Session 47, "make the transition when getting into a pattern
  smoooth... it should know and be ready"**: starting a circle or figure-8
  pattern from far away now aims at the true TANGENT POINT onto the curve
  first - the same "straight line, then curve" join real aviation holding-
  pattern entries use - instead of a pursuit point with no particular
  relationship to a good approach angle. You'll see "joining - intercepting
  the curve (N m out)" in the pattern status during this phase, switching
  to the normal "tracking N m off the true curve" wording the moment it's
  actually on the curve - the app now visibly knows which phase it's in.
  Honest limit: this doesn't make a big required turn instant - if you
  start pointed nearly opposite a distant pattern, it still needs real
  time to turn around, same as a real aircraft; what changed is the SHAPE
  of the approach (one clean straight line at a real intercept point), not
  the physics of how fast it can turn. Doesn't apply to a racetrack (its
  turns are partial, not full loops) - those still use the ordinary
  pursuit approach, which already tracks smoothly on its own.
  **Session 48, a real live CRASH found and fixed**: a bounce right at the
  edge of flying speed (weight-on-wheels briefly reading "airborne" while
  still only ~7-8 ft off the ground) could get Heading Bug re-engaged into
  a hard bank before the aircraft had genuinely climbed away, crashing it.
  Taking off during a pattern (or a plain Fly-To) now also requires a real
  100 ft altitude-AGL margin, not just a single "not on the ground" sensor
  reading, before it trusts the aircraft is actually flying enough to
  start steering - a normal climb-out clears that in a couple of seconds
  and is barely affected; a bounce or a wheel briefly leaving the runway
  no longer triggers a premature, dangerous bank.
  **Session 49, root cause found for a real crash**: an unrealistically
  high configured **Speed** (494-1000kt in live testing - far beyond what
  most aircraft can fly) pins the throttle at maximum forever, since the
  speed-with-throttle autopilot can never stop asking for more power - a
  full-power ground roll with no rudder correction (this app has never
  modeled rudder/nosewheel steering on any axis) is a real, well-known
  cause of an uncontrollable takeoff swerve, and that's exactly what live
  data showed before it crashed. **If your Speed field is set far above
  what your loaded aircraft can actually fly, lower it** - a typical GA
  aircraft is comfortable around 80-150kt, even a fast jet rarely needs
  more than ~500-600kt. Starting a pattern with an unrealistic speed now
  shows a standing warning in the status bar ("N kt is unusually fast for
  most aircraft...") so this doesn't just get noticed once and forgotten.
  **Session 51, "figure 8 has issues... almost did 8 but next half it
  circled around"**: confirmed and fixed - a figure-8's two loops share
  one crossing point, and the pattern tracker had no way to tell "just
  finished loop 1" apart from "still on loop 1", so it kept re-flying the
  first loop forever instead of ever reaching the second. Now tracks
  progress through each loop explicitly (the same way a route tracks
  which leg it's on) and correctly hands off at the crossing - verified
  flying a full figure-8 and back around for a second lap in simulation.
  Circle and racetrack were never affected by this specific bug.
  **Session 52, "should be able to know whats its optimal speed"**: the
  map's right-click pattern dialog now defaults its **Speed** field to
  whatever speed the aircraft is ALREADY flying at (when you're flying
  the pattern with the main aircraft and it's genuinely airborne) instead
  of a fixed generic number - if 200kt works well for your Jaguar, that's
  now what the dialog starts at instead of making you re-type it every
  time. Still fully editable; a brand-new airborne emitter (with no
  "current speed" of its own) and the Patterns tab's own permanent form
  cards are unaffected. Also investigated a reported racetrack "locks at
  one turn" issue - couldn't reproduce it in simulation with that
  session's fixes.

  **Session 61 update**: a whole-codebase review found a real bug that's
  a strong candidate for that exact report - the internal math tracking
  "how far around a racetrack's 180-degree turn am I" only ever clamped
  toward the far end of the turn when a position fell just outside its
  own span, even when the aircraft was actually much closer to the turn's
  START by wrapping the other way around. Fixed. If a racetrack pattern
  still seems to lock up on one turn after this, it's a different cause -
  please report it again with the pattern's exact size/speed settings.

Both entry points now fly the exact same real curve, whether started here
or from the map's **Fly Pattern Here** right-click - and each active
pattern's true shape is drawn on the map as a dashed outline (session 33 -
"make it in a way we can see how big" it is) the moment it starts, so you
can see the actual size before/while flying it. **Active Patterns** below
shows every pattern-tagged emitter's live progress including its current
bank angle and derived turn radius, plus (session 37) separate **Diameter
/ Length / Orientation** columns alongside the existing combined
"Dimensions" text - whichever of those three don't apply to a given
pattern's kind (a circle has no length or orientation) show blank rather
than a fabricated value - separate from the Emitters tab's more general
Active Routes table (a hand-built route from the Emitters tab's own
dialog doesn't have a single defining shape, so it never shows up here).
**Clear All Emitter Patterns** (below that table) stops every currently-
pattern-following emitter at once without deleting any of them - a bulk
version of the per-emitter Stop Route already in each control dialog.

**Session 54 - pattern cycle/timing**: a repeating pattern's **Cycle**
(1-based - the very first pass is Cycle 1), **Status** (RUNNING/STOPPED),
**Elapsed** (time flown so far in the current cycle, resets to ~0 when a
new cycle begins), **Last Duration** (how long the previous cycle took -
blank until the first one actually finishes), and **Completed Cycles**
now show as their own columns in Active Patterns, and the SUT's own
**Stop SUT Pattern** status line now includes the same information
(lap-counting already existed internally for the SUT since session 51,
but was never actually shown anywhere before this).

**Session 60 fixes/additions**:
- An emitter's dashed pattern-preview outline used to paint in the exact
  same color as that emitter's own solid trail, so the two visually
  merged wherever they overlapped (the common case). The dashed preview
  now paints in a lightened version of the emitter's own color instead -
  still identifiable as "this emitter's pattern", just no longer the same
  visible line as its trail.
- Every emitter's own **Pattern** column on the Emitters tab table now
  shows live whether it's currently flying a tagged pattern, e.g. "Circle
  (Running)" / "Circle (Stopped)" / "--" (no tagged pattern). The SUT's
  own live status line above still lives on the Patterns tab, unchanged.
- Every pattern **start and stop**, for the SUT and for each individual
  emitter, is now written to a durable log (not just shown live) -
  exported as a new **Pattern Events** sheet/file (see Data Logging
  below).

## Fuel & Weather tab

**Session 94**: every action on this tab now shows "Connect to
FlightGear first." in the status bar if you click it before connecting
(previously silent - nothing visibly happened, you had to go check
inside FlightGear itself to tell), plus a real confirmation message
once it actually runs (e.g. "Wind applied: 15 kt from 270 deg").

- **Fuel**: **Unlimited Fuel** is on by default as soon as the autopilot
  connects (session 103) - no need to toggle it yourself. The
  **Unlimited Fuel** toggle (freezes fuel burn) still works manually too
  - check/uncheck it anytime - but it's forced back on the next time the
  connection comes up (e.g. after a reconnect). **Refuel All Tanks**
  (one-click, works whether or not unlimited fuel is on).
- **Manual Weather Control**: check this *first* - it disables FlightGear's
  own live-METAR/weather-scenario interpolation, which otherwise silently
  drifts your manual values back within seconds (a real bug found and
  fixed session 18 - values genuinely hold now once this is checked).
  Uncheck to hand weather back to FlightGear's normal scenario.
- **Clear Skies** / **Stormy Weather**: one-click presets (also turn
  Manual Weather Control on for you).
- **Time of Day**: **Morning** / **Noon** / **Evening** / **Night** -
  one-click buttons that set FlightGear's clock so it's roughly that time
  of day at the aircraft's current longitude (falls back to Greenwich if
  no position is known yet, e.g. before FlightGear connects). Independent
  of Manual Weather Control - works either way. **Session 39, real fix**:
  the first version wrote a guessed date/time string directly to
  `/sim/time/gmt` - reported live as not working at all ("timing is not
  working like its not changing"). Re-researched properly: FlightGear's
  own "Environment > Time Settings" menu and its Shift+</Shift+> time-warp
  keys are themselves built on `/sim/time/warp` (a plain seconds-offset
  added to the real system clock), not `/sim/time/gmt` - these buttons now
  drive that same confirmed mechanism instead.
- **Wind**, **Visibility**, **Temperature / Pressure**, **Turbulence**,
  **Clouds** (up to 3 layers, coverage/elevation/thickness each) - each
  group has its own **Apply** button, so you only push the values you
  actually changed. **Clear All Clouds** resets every layer to clear in
  one click.

## System tab

### Property Tree

Browses FlightGear's live property tree directly (the same `ls` telnet
command the Custom Property panel's Get/Set uses `get`/`set` for) - for
finding or verifying a property path without digging through FlightGear's
own XML source files by hand.

- Expand `/` and drill down - each node fetches its children the first
  time you expand it (collapsing and re-expanding does **not** refetch;
  use **Refresh Selected** for that).
- **Double-click a leaf** to load its path into the Autopilot section's
  Custom Property **Path** field, ready for Get/Set.
- Confirmed live against real FlightGear 2024.1.3 (session 13) - see
  `NOTES.md` for the exact reply format and two telnet client bugs found
  and fixed while testing it.

### Data Logging

Enter a session name, **Start Logging** to begin recording every
telemetry sample (plus a periodic snapshot of every placed emitter) to
`flightgear_logs.sqlite3`, **Stop Logging** to close it. **Refresh** lists
past sessions; pick one and **Export CSV / Export Excel / Export Text**
to save it out.

**Session 75**: **Manage Sessions...** opens a dialog to permanently
delete old sessions so the picker doesn't get cluttered over time - check
the ones you want gone and **Delete Selected**, or set a number and
**Delete All Except Last N** to keep only the most recent sessions.
Deleting a session removes its telemetry/emitter/pattern-event rows too,
not just the session entry - this cannot be undone, and there's a
confirmation prompt before anything is deleted.

**Session 37**: every export now also covers emitter snapshots and a
dedicated turn-analysis breakdown (user ask: "can we seperately log the
turn radius... when the flight starts to turn we should be able to
analyze that with all the data from SUT and airborne emitters").
- **Export Excel** adds a **Turn Analysis** tab per source (the SUT and
  each emitter get their own "Turns <name>" sheet - session 70, previously
  one shared "Turn Analysis" sheet interleaved every source's rows
  together by time, a mess to read with more than one emitter turning),
  filtered down to just the moments something was actually turning, with
  a shared Lat/Lon/Heading/Roll/Pitch/Speed/Turn Radius column set.
  Two emitters given the same display name are still told apart (each
  tab/row is labeled with its marker id too). Absent if nothing ever
  turned.
- **Session 60 ("all emitter should individually be logged in excel")**:
  Export Excel now adds one sheet PER EMITTER (`"E<id> <name>"`), not one
  shared "Emitters" sheet - each emitter's own logged snapshots on its
  own sheet. A new **Pattern Events** sheet lists every pattern start/
  stop, for the SUT and for each emitter, with the pattern's kind and
  dimensions. **Session 94**: in Excel, Pattern Events is now one tab
  PER SOURCE too (same per-source treatment Turn Analysis above already
  got) - previously one shared sheet interleaving every source's
  started/stopped rows together by timestamp. CSV/Text keep a single
  "_patterns" file (no per-source split there, same as Turn Analysis's
  own CSV/Text), but its rows are now grouped contiguously by source
  instead of interleaved. Any of these sheets is simply absent if there's nothing to
  put in it (no emitters were placed, nothing ever turned, no pattern was
  ever started). **Session 62/63**: each emitter's own sheet/file now
  also includes real `pitch_deg` and `vertical_speed_fps` columns
  (previously hardcoded 0/never logged at all) - a climbing/descending
  emitter's actual rate of climb is now in the exported data, not just
  live on screen.
- **Export CSV / Export Text** can't hold multiple sheets, so the same
  data instead lands in separate companion files next to the one you
  chose - one `<name>_emitter_<id>_<name>.csv`/`.txt` file per emitter
  (was one shared `<name>_emitters.csv`), plus `<name>_turns.csv` and a
  new `<name>_patterns.csv` (or `.txt`). The "Export complete" dialog
  always says exactly what else was written, if anything.
- **Session 54**: the main flight sheet/file no longer includes Wall
  Time, Fuel, or On Ground columns (user ask: "we dont need that to be
  logged wasting resources") - `sim_time_sec` already gives every row its
  own time reference. This only trims the exported report; the
  underlying database still records everything (Replay depends on it).

### Console

Every Python log message, stdout/stderr, and uncaught exception from
FlightCore itself lands here - check this first if something looks wrong
and the status bar's message already scrolled away.

## Screenshot button

Bottom-right of the status bar, on every tab - saves whatever's currently
on screen as a PNG.

## Known limitations worth knowing about

- Session Replay (Flight tab) is newly built and offscreen-tested, but not
  yet confirmed against a real live FlightGear session end to end from the
  GUI itself - the underlying playback/interpolation logic and the ghost's
  push path (including the session-28 multi-emitter version) are verified,
  actually watching one play out live is the one remaining check.
- A replayed session with more than 7 distinct emitters shows all of them
  on the 2D map, but only the first 7 get an actual FlightGear ghost - a
  fixed FlightGear slot-count trade-off, not a bug, but there's currently
  no on-screen count of how many emitters a loaded session actually has.
- Map points (waypoints, all emitter kinds) are wiped every time FlightCore
  starts - there's no way to keep a map layout across restarts right now.

- The map's target-line/Navigation tracking for a Route Manager
  destination only works if that ICAO is in FlightCore's bundled
  120-airport India list or already loaded as a marker - a typo'd or very
  small airport won't get a line, just a status-bar note.
- "Fly ILS Approach" is genuinely not autoland - most aircraft (fighters
  included) have no flare/touchdown logic FlightCore could safely trigger,
  so it deliberately hands control back before touchdown.
- The Route Manager's full waypoint table and the ILS approach's real
  in-flight behavior are both still flagged as "not yet verified live" in
  `PROGRESS_LOG.md` - they're built and reasoned through carefully, just
  not yet confirmed against a real flight.
- Airborne emitters' altitude/heading/speed aren't remembered between app
  restarts (only their last position is) - you'll need to re-enter those
  after relaunching FlightCore if you want one moving again.
- No Excel export yet for markers/emitters/routes - only logged telemetry
  sessions export.
