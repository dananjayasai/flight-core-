# FlightCore - How to Use

Everything the app actually does, screen by screen. For getting it
installed in the first place, see `INSTALL.md`.

---

## Connecting

1. Launch FlightGear first - either `.\scripts\Launch-FlightGear-India.ps1`
   (starts you over India with real scenery downloading and every flag
   FlightCore needs already set) or your own setup with the flags from
   `README.md`'s "Launching FlightGear" section.
2. Launch FlightCore (`python main.py`).
3. In the top bar (visible on both tabs), check Host/Telemetry UDP
   port/Telnet port match how FlightGear was launched (defaults -
   `127.0.0.1`, `5500`, `5501` - match `Launch-FlightGear-India.ps1` and
   the README flags out of the box), then click **Connect**.
4. Live Telemetry should start updating within a second or two. If
   nothing happens: check the **Console** section (Panels tab) for the
   actual error, and confirm the sim isn't paused.

Click **Disconnect** to cleanly close both the telemetry and telnet
connections (also clears the map's flight trail, so reconnecting doesn't
draw a line jumping between the old and new session's positions).

## Two tabs, not one long screen

- **Flight** - FlightGear status plus the full 2D map. This is where
  you fly.
- **Panels** - everything else (Telemetry, Autopilot, Navigation, Route
  Manager, Emitters, Property Tree, Data Logging, Console), each its own
  collapsible
  section - click a section's header to expand/collapse it. Telemetry/
  Autopilot/Navigation start expanded; the rest start collapsed.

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
3. **Launch FlightGear** - Status shows Starting -> Running. **Stop** asks
   it to close (falls back to a forced kill after 5 seconds if it doesn't).
4. Once FlightGear finishes loading, use the connection bar above as
   usual - launching doesn't auto-connect FlightCore's own telemetry/telnet
   link.

The old `scripts\Launch-FlightGear-India.ps1` still works too, if you'd
rather launch from a terminal.

### Map / FlightGear View toggle

Below the FlightGear launch controls, two buttons - **Map** and
**FlightGear View** - switch the same screen area between the 2D map and
FlightGear's own live 3D view, embedded directly inside FlightCore's
window (not a separate window). Only one shows at a time - Qt itself
doesn't allow drawing anything on top of an embedded window, so this is a
toggle rather than a side-by-side split. Once FlightGear finishes loading
after **Launch FlightGear**, the toggle switches to **FlightGear View**
automatically. If FlightGear stops or crashes, that pane shows a
placeholder ("FlightGear is not running...") instead of a dead/black area
- switch back to **Map** any time, launching/stopping doesn't affect it.

### The map

- **Real high-resolution world imagery** (session 13): run
  `python scripts\fetch_map_tiles.py --region india --min-zoom 4 --max-zoom 11`
  (or `--region world`, or your own `--min-lat`/`--max-lat`/`--min-lon`/
  `--max-lon` + zoom range) once, with internet - it prints an estimate and
  asks for confirmation before downloading anything. FlightCore auto-uses
  the cache (`fgcore/data/tile_cache/`) on startup if present, same
  zero-configuration pattern as the old India-only image. Missing tiles
  for an area just show blank with a hint to run the script for that
  region - not an error. **Load Map...**/**Clear Map** still let you load
  a single custom image instead (takes priority over the tile cache while
  loaded).
- **Right-click anywhere on the map** for:
  - **Add Waypoint Here** - names the point, adds it as a marker, appends
    it to the Route Manager's route, and activates the route
    automatically - the aircraft heads there on its own, no separate
    "Activate Route" click needed. Adding a second (or third, ...)
    waypoint while the aircraft is still flying toward an earlier one
    doesn't jump the Navigation panel to the new one - it queues, and the
    panel automatically advances to each one in the order you added them,
    as each is actually reached.
  - **Add Emitter** submenu - **Static**, **Airborne**, **Marine**, or
    **Ship**. All four show up as map markers and in the Emitters section
    (Panels tab) with live range/Angle of Arrival relative to your
    aircraft. **Airborne** additionally supports live position control -
    see "Emitters" below and `INSTALL.md` Step 7 for the one-time setup.
- **Right-click directly on an existing marker** to **Remove** it - deletes
  it from the map immediately (no confirmation prompt). For an airborne
  emitter, this also frees its FlightGear slot and closes its control
  dialog if one's open, so nothing keeps controlling a marker that's gone.
- **+ / -** buttons zoom (same as mouse wheel, which still works too,
  anchored at the cursor either way).
- **Lock Map** disables wheel-zoom and drag-pan, so the view can't be
  nudged by accident - the +/- buttons and Reset View/Center on Aircraft
  still work, since those are deliberate.
- **Fullscreen** expands just the map to fill the screen (Esc or the
  button again to exit) - the rest of the window doesn't move around
  while it's up.
- **Reset View** reframes India (or your loaded map's bounds);
  **Center on Aircraft** recenters on the current position.
- **Show:** toggle the aircraft/flight-trail layer and the markers layer
  independently.

Airports are **not** loaded onto the map as markers anymore - find and add
them from the **Route Manager** section instead (see below). The map now
only ever shows points you've added yourself (waypoints, emitters).

## Panels tab

### Telemetry

Read-only, updates in real time: position, altitude (MSL and AGL),
airspeed/groundspeed, vertical speed, heading, pitch/roll, turn radius,
throttle, RPM, fuel, on-ground state.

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
every telemetry sample. **Clear Target** stops tracking.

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

### Emitters

Add emitters via the **map's right-click menu** (see above), not here -
this section is the live readout plus (for Airborne) the control point.

- **Airborne Emitter Setup**: one-time setup for live-controlled airborne
  emitters - see `INSTALL.md` Step 7. Set the **FlightGear home
  ($FG_HOME)** path (Browse if the default doesn't look right for this
  machine) and click **Install Emitter Control Script**.
- **Table**: every emitter you've added, with live **Range** and **AOA**
  (Angle of Arrival, degrees relative to your aircraft's nose - 0 = dead
  ahead, positive = right, negative = left) - updates every telemetry
  sample.
- **Double-click an Airborne Emitter row** to open its control dialog -
  stays open and keeps updating live, doesn't block the rest of the app:
  - **Manual**: Latitude/Longitude/Altitude/Heading/Speed + Apply, same as
    before. Speed > 0 moves it continuously along the current heading.
    Applying here clears any active route (manual control always wins).
  - **Route**: fly a list of waypoints instead of a straight line - **Add
    Waypoint** (uses the Manual section's current lat/lon/altitude),
    **Remove Selected**, **Clear Route**, or **Generate...** for a preset
    **Circle**, **Racetrack**, or **Figure-8** pattern (each asks for its
    own dimensions - radius, or leg length/width, or loop radius - centered
    wherever you like). Set a **Speed**, choose **Repeat Route** (loops
    forever) or not (stops at the last waypoint), then **Start Route** /
    **Stop Route**.
  - **Live**: position/heading/speed and, while a route is active, which
    waypoint it's headed to and the distance remaining - updates every
    second the dialog stays open.

  Up to **8 airborne emitters** can be live-controlled at once (a fixed
  number of pre-allocated slots in the FlightGear-side script) - add a 9th
  and it shares a slot with an earlier one, a known limit. Static/Marine/
  Ship emitters have no such limit. Routes aren't remembered across app
  restarts (same as manual altitude/heading/speed already weren't).
- **Active Routes**: every airborne emitter currently flying a route, at a
  glance - name, waypoint progress, speed, repeat, distance to next
  waypoint - without opening each one's control dialog. Double-click a
  row to open/raise that emitter's dialog.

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
telemetry sample to `flightgear_logs.sqlite3`, **Stop Logging** to close
it. **Refresh** lists past sessions; pick one and **Export CSV / Export
Excel / Export Text** to save it out.

### Console

Every Python log message, stdout/stderr, and uncaught exception from
FlightCore itself lands here - check this first if something looks wrong
and the status bar's message already scrolled away.

## Screenshot button

Bottom-right of the status bar, on both tabs - saves whatever's currently
on screen as a PNG.

## Known limitations worth knowing about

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
