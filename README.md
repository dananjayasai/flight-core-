# FlightCore

PySide6 GUI that connects to a running FlightGear session for live
telemetry, autopilot control, flight data logging, and India-region
navigation. Formerly "FlightGear Live Link".

Architecture: FlightGear <-> Python/PySide6 GUI, using a hybrid link -

- **Telemetry (FG -> Python):** FlightGear's Generic Protocol, streamed
  over UDP at 10 Hz. Fast, low overhead, drives the live instrument
  readouts and the data logger.
- **Autopilot control (Python -> FG):** FlightGear's telnet property-tree
  interface. Lets us read/write any property (autopilot locks, target
  altitude/heading/speed) without pre-declaring every field in an XML file.
- **Logging:** every telemetry sample is written to a local SQLite
  database (`flightgear_logs.sqlite3`) in named sessions. Sessions can be
  exported on demand to CSV, Excel (.xlsx), or plain text.

## One-time setup

1. Install [Git](https://git-scm.com/downloads) if you haven't already
   (not required to run the app, just for version control).
2. For an offline PC, use the setups described in [INSTALL.md](INSTALL.md) instead of the steps below; these steps are for a development checkout.
   Create/activate the virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Copy the telemetry protocol file into FlightGear's `Protocol`
   directory so FlightGear knows the `telemetry` protocol name used on
   the command line below:

   ```powershell
   Copy-Item "fgcore\protocol\telemetry_protocol.xml" "C:\Program Files\FlightGear 2024.1\data\Protocol\telemetry.xml"
   ```

   (Adjust the FlightGear install path/version to match your system.)

## Launching FlightGear

Add these flags to your FlightGear launch command (or the "Additional
Settings" box in the FlightGear Launcher):

```
--generic=socket,out,10,127.0.0.1,5500,udp,telemetry
--telnet=5501
--altitude=3000
--vc=100
--heading=270
```

- `5500` is the UDP telemetry port, `5501` is the telnet control port -
  both match the defaults in `fgcore/config.py` and the GUI's connection
  bar. Change all three together if you need different ports (e.g. to
  run FlightGear on another machine on your network).
- `10` is the telemetry rate in Hz.
- `--altitude`/`--vc`/`--heading` start the aircraft already airborne
  instead of cold-and-dark on the ground. This matters beyond convenience:
  for the c172p (FlightGear's default aircraft), starting on the ground
  leaves the battery/alternator/avionics/magnetos off and the KAP 140
  autopilot fails its power-on self-test ("FAIL" on its display) - it
  needs the avionics bus powered before it'll accept any commands, from
  this app or otherwise. Starting airborne makes the c172p's own
  `state_manager()` startup logic (`Aircraft/c172p/Nasal/state-manager.nas`)
  run automatically, which powers everything up and gets the engine
  running - the plane is flying and the autopilot is usable the moment
  FlightGear finishes loading, no manual switch-flipping required.
  Adjust the numbers (or drop them to start on the ground as normal) as
  you like; this combination just avoids the cold-start by default.
  Other aircraft may not have an equivalent airborne-start routine, in
  which case you'll still need to power things on manually per that
  aircraft's checklist.

### Auto-launch over India with scenery downloading (recommended)

Instead of typing the flags above into the FlightGear Launcher every time,
`scripts\Launch-FlightGear-India.ps1` starts FlightGear already positioned
at an Indian airport (VABB/Mumbai by default) with all of FlightCore's
connection flags baked in, **and** `--enable-terrasync` turned on so real
scenery downloads automatically as you fly:

```powershell
.\scripts\Launch-FlightGear-India.ps1
.\scripts\Launch-FlightGear-India.ps1 -Airport VIDP    # or any other ICAO
```

- TerraSync downloads scenery tiles **on demand as you approach them**,
  not a bulk pre-download of all of India (that would be tens of GB) - the
  first flight over a new area will look lower-detail until its tiles
  finish downloading in the background. This needs internet on the
  machine running FlightGear; FlightCore itself never touches the
  network.
- Downloaded scenery is cached in `D:\Project jaitra\Flight gear\TerraSync` (created
  automatically) so it doesn't re-download on later flights.
- The `$FgfsPath`/`$FgRoot` variables at the top of the script point at
  this machine's install - edit them if you reinstall FlightGear
  somewhere else.

## Running the GUI

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

With FlightGear already running (aircraft loaded, sim not paused), click
**Connect** in the GUI. You should see the live telemetry panel start
updating and a "Autopilot telnet connected" status message.

## Autopilot control

The Heading/Altitude/Speed/Vertical-Speed hold controls write to the
default FlightGear autopilot properties (`/autopilot/locks/...`,
`/autopilot/settings/...`), matching the stock autopilot used by the
c172p and most default GA aircraft. If you're flying an aircraft with a
custom autopilot (different property paths), these controls may not do
anything visible - use `fgcore/network/telnet_client.py`'s
`get`/`set` directly against that aircraft's real property paths instead.

## Data logging & export

- Enter a session name and click **Start Logging** to begin recording
  every telemetry sample to SQLite. **Stop Logging** closes the session.
- Under the Session dropdown, **Refresh** lists all recorded sessions;
  pick one and use **Export CSV / Export Excel / Export Text** to save
  it out in that format.
- The database file `flightgear_logs.sqlite3` lives in the project root
  and accumulates every session - safe to inspect directly with any
  SQLite browser if you want to query it yourself.

## Project layout

```
fgcore/
  config.py                 connection defaults (host/ports/rate)
  protocol/telemetry_protocol.xml   FlightGear Generic Protocol definition
  models/telemetry.py        TelemetrySample dataclass + CSV parsing
  network/
    udp_telemetry.py         UDP receiver (QThread worker)
    telnet_client.py         minimal telnet property-tree client
  autopilot/controller.py    autopilot control (QThread worker over telnet)
  flightlog/
    database.py              SQLite schema + queries
    logger.py                background buffered SQLite writer (QThread)
    exporters.py              CSV / Excel / text export
  gui/
    main_window.py            wires everything together
    widgets/                   telemetry / autopilot / logging panels
main.py                        entry point
```

## Live map

The map panel is a custom-painted 2D map using a real Web Mercator
projection (session 13 - same projection every standard map tile provider
uses), so real high-resolution world imagery renders pixel-accurate. The
app itself still never touches the network at runtime - imagery is
fetched once, offline, by a separate script:

- **`scripts\fetch_map_tiles.py`** downloads real high-resolution satellite/
  aerial tiles for a region and zoom range you choose (`--region india`,
  `--region world`, or explicit `--min-lat`/etc. + `--min-zoom`/`--max-zoom`),
  caching them under `fgcore/data/tile_cache/`. It prints an exact tile-
  count/storage estimate and asks for confirmation first - "the whole
  world at maximum precision" isn't practically downloadable, so fetch
  what you actually need. If that cache exists when FlightCore starts, it's
  used automatically - no configuration needed.
- Alternatively, **Load Map...** opens a file picker for any single image
  (PNG/JPG/BMP) with manually-entered edge coordinates - still supported,
  and takes precedence over the tile cache if loaded. **Clear Map** falls
  back to the tile cache (if present) or the bundled India image.
- A live flight-path trail and heading-oriented aircraft icon (labeled
  "SUT"), driven by the same telemetry stream as the instrument readouts.
- Mouse wheel to zoom (toward the cursor), left-drag to pan, **Reset
  View** to fit the loaded map's bounds again, **Center on Aircraft**
  to recenter on the current position.
- Right-click anywhere to add a waypoint or emitter; right-click directly
  on an existing marker to **Remove** it. Points persist in
  `flightgear_logs.sqlite3` (table `map_markers`) across restarts.

## Emitters, radar detection, and RWR scope

Beyond the live map's plain waypoints, FlightCore can place **emitters**
(static/airborne/marine/ship radar sources) and models real line-of-sight
and radar-detection physics between them and the SUT (your aircraft),
via the **Emitters** tab:

- **Detection %**: a real, physically-grounded probability (not just
  geometric visibility) that a radar-equipped emitter would detect the
  SUT by reflection right now - real terrain occlusion, slant range, and
  the SUT's own aspect-dependent radar cross-section all factor in
  (single-pulse Swerling closed-form detection probability).
- **SUT RWR / Emitter RWR**: a second, genuinely different detection
  mechanism - a **Radar Warning Receiver** (RWR) is what a real aircraft
  carries to passively detect *another* radar's transmission arriving
  directly, rather than detecting a reflection of its own signal. It's
  "hear them before they can see you": a receiver just needs the signal
  to cross a sensitivity threshold, so unlike Detection %'s continuous
  probability, RWR detection is a plain yes/no. The SUT and every
  airborne emitter each have a virtual 8-antenna array around the
  airframe (alternating top-mounted/belly-mounted coverage, each with its
  own blind cone) - **SUT RWR** is whether the SUT's own array currently
  hears a given emitter; **Emitter RWR** is the reverse.
- **RWR Scope window**: a small circular, plan-position radar-style
  display, opening alongside the Map window, that plots every placed
  emitter at its real compass bearing and slant range from the SUT
  (nose-up), with concentric range rings - no rotating sweep, no
  detection filtering, just real positions. A dropdown above the scope
  sets how far out it reaches, from 10 km up to 640 km. Hover a blip to
  see which emitter it is and its exact range.

See `PROGRESS_LOG.md` and `HOW_TO_USE.md` for the full build history and
detailed usage notes on all three.

## Testing without FlightGear

`scripts/simulate_fg.py` is a dev-only stand-in for a running FlightGear
instance: it sends fake Generic Protocol telemetry over UDP (an aircraft
flying a slow circle over Nagpur) and runs a minimal fake telnet server,
so you can exercise the whole GUI - live map, trail, logging, autopilot
connection - without FlightGear installed:

```powershell
.\.venv\Scripts\Activate.ps1
python scripts\simulate_fg.py
# in another terminal
python main.py
```

## What's next

Built so far: telemetry + autopilot + logging + a live offline map with
addable points. Planned next: proper navigation/waypoint routing (fly-to
commands), richer flight instruments, turn detection/turn-angle logging,
graphs, and post-flight analysis.
