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
3. In the **Flight** tab's top bar, check Host/Telemetry UDP port/Telnet
   port match how FlightGear was launched (defaults - `127.0.0.1`, `5500`,
   `5501` - match `Launch-FlightGear-India.ps1` and the README flags
   out of the box), then click **Connect**.
4. Live Telemetry should start updating within a second or two. If
   nothing happens: check the **Console** tab for the actual error, and
   confirm the sim isn't paused.

Click **Disconnect** to cleanly close both the telemetry and telnet
connections (also clears the map's flight trail, so reconnecting doesn't
draw a line jumping between the old and new session's positions).

## The Flight tab

### Live Telemetry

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
Fly To on the map, or setting a Route Manager destination): **Target**
name, **Bearing to Target**, **Distance Remaining** (nm and km), **ETA**,
and **Heading Error** (how far your current heading is off from the
bearing you'd need). All computed live from the aircraft's real position,
every telemetry sample - so it's an independent check that the autopilot
is actually taking you where you told it, not just trusting the mode
readout. **Clear Target** stops tracking.

### The map (right side of the Flight tab)

- Shows a real satellite photo of India by default
  (`fgcore/data/india_map.jpg`, if `scripts\fetch_india_map.py` has been
  run) - **Load Map...**/**Clear Map** let you swap in any other image.
- **Load FG Airports** preloads FlightCore's bundled list of ~120 real
  Indian airports as map markers - a good starting point if the map looks
  empty.
- Select a marker in the **Points on Map** table, then:
  - **Fly To** - points the heading bug at it and engages the KAP 140's
    HDG mode if the aircraft has one; also sets it as the Navigation
    panel's tracked target (dashed green line drawn on the map).
  - **Add to Route** - appends it to the Route Manager's route (by ICAO
    if it's a loaded airport, otherwise by coordinates).
  - **Remove Selected** / **Clear All** - delete markers.
- Mouse wheel to zoom (toward the cursor), left-drag to pan, **Reset
  View** to reframe India, **Center on Aircraft** to recenter on the
  current position.
- **Show:** toggle the aircraft/flight-trail layer and the markers layer
  independently.

## Route Manager tab

Drives FlightGear's own built-in Route Manager (not a custom flight-plan
engine) - so anything you set here is exactly what FlightGear itself sees
under `/autopilot/route-manager/...`.

- **Departure**/**Destination**: enter an ICAO (e.g. `VABB`) and
  optionally a runway, click **Set**.
- **Cruise**: target speed (kt) and altitude (ft), click **Set**.
- **Route Status**: **Refresh Status** pulls the current total
  distance/distance remaining/ETE/flight time/next waypoint from
  FlightGear. **Activate Route** engages the route manager's own
  navigation. **Fly ILS Approach** couples the autopilot to the tuned ILS
  (NAV1 course + glideslope) toward the destination - **read the tooltip
  on that button**: it does not flare or land, and automatically hands
  control back once altitude drops below the decision height (you'll see
  a status-bar message when that happens). NAV1 must already be tuned to
  the destination's ILS frequency/course yourself first.
- **Waypoints**: type a waypoint in FlightGear's own route-manager syntax
  (see the field's tooltip for the exact format, e.g. `VABB@900` for an
  airport with an altitude) and **Add**, or **Remove First** / **Clear
  All**. The table below is best-effort (only the next waypoint is
  confirmed reliable - the full multi-waypoint table needs re-verifying
  against a live FlightGear session).

## Data Logging tab

Enter a session name, **Start Logging** to begin recording every
telemetry sample to `flightgear_logs.sqlite3`, **Stop Logging** to close
it. **Refresh** lists past sessions; pick one and **Export CSV / Export
Excel / Export Text** to save it out.

## Performance tab

Real measured round-trip latency for telnet GET/SET and the UDP telemetry
sample interval (not estimates), FlightGear's own self-reported frame
rate/frame time, and CPU/memory for both FlightCore itself and FlightGear's
`fgfs` process (found by name, so this works even if FlightCore didn't
launch it). **Reset Stats** clears the accumulated numbers.

## Console tab

Every Python log message, stdout/stderr, and uncaught exception from
FlightCore itself lands here - check this first if something looks wrong
and the status bar's message already scrolled away.

## Screenshot button

Bottom-right of the status bar, on every tab - saves whatever's currently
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
