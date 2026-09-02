# FlightCore - Install Guide

Everything needed to get FlightCore running against FlightGear from a
clean machine. For what each screen/button actually does once it's
running, see `HOW_TO_USE.md`. For what depends on what, see
`LIBRARIES.md`.

---

## Prerequisites

- **FlightGear** already installed (2024.1 or later recommended - this
  was built and tested against 2024.1.3). FlightCore connects to a
  FlightGear that's already running; it doesn't install or launch
  FlightGear on its own the first time.
- **Python 3.13+** on the machine running FlightCore. (Same machine as
  FlightGear, or a different one on the same network - see "Running
  across two machines" below.)
- Internet access is **not** required to run FlightCore day to day. It's
  only needed once, for the two optional one-time steps below (fetching
  the India map image, regenerating the airport list) - see step 4.

## Step 1 - Get the project

If you received this as a folder already, skip to Step 2. Otherwise clone
or copy it to wherever you want it to live, e.g. `F:\FlightCore\`.

## Step 2 - Python environment

```powershell
cd "d:\Project jaitra\FlightGear Saves\Flight Core V2"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

This installs PySide6 (the GUI) and openpyxl (Excel export). Nothing else
- see `LIBRARIES.md` for the full breakdown of what's used where.

## Step 3 - Tell FlightGear about the telemetry protocol

FlightCore listens for FlightGear's Generic Protocol telemetry stream,
which needs a protocol definition file copied into FlightGear's own
`Protocol` folder so FlightGear recognizes the protocol name (`telemetry`)
used on the launch command line:

```powershell
Copy-Item "fgcore\protocol\telemetry_protocol.xml" "<your FlightGear data folder>\Protocol\telemetry.xml"
```

Find `<your FlightGear data folder>` from the FlightGear Launcher's
"Settings" screen (it's whatever `--fg-root` points at), e.g.:

```
D:\Project jaitra\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1\Protocol\telemetry.xml
```

You only need to redo this if you reinstall/upgrade FlightGear to a
different data folder.

## Step 4 - Optional one-time setup (needs internet, only run once)

Both of these are already done if you're using the copy of this project
that shipped with `fgcore/data/major_airports.csv` and
`fgcore/data/india_map.jpg` already present - check those two files
exist before bothering with this step.

- **India airport list** (powers the map's preloaded markers and the
  Route Manager's destination lookup): needs your FlightGear install's
  `apt.dat.gz` airport database, no internet required for this one:

  ```powershell
  python scripts\build_airport_list.py "<path to>\Airports\apt.dat.gz" --icao-prefix VA,VE,VI,VO
  ```

- **India map background image** (a real satellite photo used as the
  map's default background): needs internet, on whichever machine you
  run it on -

  ```powershell
  python scripts\fetch_india_map.py
  ```

  Restart FlightCore afterward to pick up the new image. FlightCore
  itself never fetches this at runtime - it only reads the local file
  this script produces (`fgcore/data/india_map.jpg`).

## Step 5 - Launch FlightGear

Easiest: use the bundled launcher, which starts FlightGear already
positioned over India with real scenery downloading on demand
(TerraSync) and all the flags FlightCore needs already set:

```powershell
.\scripts\Launch-FlightGear-India.ps1
```

Or pick a different starting airport:

```powershell
.\scripts\Launch-FlightGear-India.ps1 -Airport VIDP
```

The `$FgfsPath`/`$FgRoot` variables at the top of that script are
hardcoded to this machine's install paths - edit them if FlightGear gets
reinstalled somewhere else (this script isn't GUI-configurable yet;
launching FlightGear from within FlightCore itself, with these paths set
through the GUI instead of edited in a script, is a planned feature not
built yet - see `PROGRESS_LOG.md`'s deferred-items notes). If you'd rather
configure things manually through the FlightGear Launcher's UI instead,
see `README.md`'s "Launching FlightGear" section for the exact flags to
paste into "Additional Settings".

## Step 6 - Run FlightCore

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

With FlightGear already running (aircraft loaded, sim not paused), click
**Connect** in the top-left of the **Flight** tab (the 2D map and
FlightGear status live together on this tab). Live Telemetry should start
updating within a second or two. Telemetry/Autopilot/Navigation/Route
Manager/Emitters/Data Logging/Console all live in the **Panels** tab as
collapsible sections, not separate tabs of their own.

## Step 7 - Optional: enable airborne emitter control

Right-click the map lets you add four kinds of emitter (Static/Airborne/
Marine/Ship). Static/Marine/Ship are map markers only, no setup needed.
**Airborne** emitters can actually move in FlightGear itself, driven live
from FlightCore - this needs a one-time script install, since it requires
a small FlightGear-side Nasal script:

1. Open the **Panels** tab → **Emitters** section.
2. Check the **FlightGear home ($FG_HOME)** field - it defaults to the
   Windows convention (`%APPDATA%\flightgear.org`, e.g.
   `C:\Users\<you>\AppData\Roaming\flightgear.org`), but every machine's
   real FlightGear install can differ (portable installs, custom
   `--fg-home=` flags, etc.) - use **Browse...** if the default doesn't
   look right for this machine. This is unrelated to the `--fg-root`
   data-folder path from Step 3; `$FG_HOME` is FlightGear's per-user
   settings directory, not its install/data location.
3. Click **Install Emitter Control Script**. This copies
   `fgcore/protocol/flightcore_emitters.nas` into
   `<FG_HOME>\Nasal\flightcore_emitters.nas` - FlightGear loads anything
   in that folder automatically on every startup, for any aircraft, with
   no launch flag needed (confirmed live against FlightGear 2024.1.3 -
   see `PROGRESS_LOG.md` session 12).
4. Restart FlightGear if it was already running when you installed the
   script.
5. Add an Airborne Emitter via the map's right-click menu, then
   double-click its row in the Emitters table to set lat/lon/altitude/
   heading/speed. Up to **32 airborne emitters** can be live-controlled at
   once (a fixed number of pre-allocated slots in the script - raised
   from an original 8, session 16; see `AIRBORNE_EMITTER_SLOT_COUNT` in
   `fgcore/autopilot/controller.py` and `FLIGHTCORE_EMITTER_SLOT_COUNT` in
   the `.nas` script, which must always match) - Static/Marine/Ship
   emitters have no such limit, since they're just map markers with no
   FlightGear-side resource behind them.
6. **If an airborne emitter shows on FlightCore's map but never appears
   in FlightGear itself**, this script wasn't loaded by that FlightGear
   session - almost always one of: the script was installed but
   FlightGear wasn't restarted afterward (step 4 above, easy to miss),
   `$FG_HOME` pointed at the wrong directory for this particular machine/
   install (step 2 - check it explicitly on every new machine, don't
   assume the default is right), or the script was never installed on
   this machine at all (a fresh FlightCore install on a second PC needs
   its own one-time Step 7, the same as the first). FlightCore now checks
   for this automatically after Connect and shows a status-bar warning if
   the script doesn't appear to be loaded - see "Airborne emitter script
   not detected" in `HOW_TO_USE.md` if you see that message.
7. **If only emitters past a certain slot number never appear** (session
   35 - real live report, "still... 8 not working") while earlier ones
   work fine, the *installed* copy of the script is older than this
   repo's current one (e.g. from before session 16 raised the slot count
   from 8 to 32) - re-running step 3 (**Install Emitter Control Script**)
   overwrites it with the current version. FlightCore checks for this
   mismatch too now and shows a distinct "Installed emitter script is out
   of date" status-bar message when it detects it.
8. **Optional - Enable emitter chase view** (session 35, experimental):
   a checkbox in the Emitters panel, off by default, lets you view an
   airborne emitter in 3rd person from FlightGear's own view (a "View
   This Emitter" button appears in each emitter's control dialog).
   Requires launching FlightGear via FlightCore's own Flight-tab launcher
   (it adds a `--config=fgcore/protocol/flightcore_emitter_view.xml`
   flag when this is on). Unlike every other FlightGear-side piece in
   this project, this specific mechanism has not yet been confirmed
   against a real FlightGear session - try it and report back.

## Running across two machines

FlightGear and FlightCore don't have to be on the same computer - set the
**Host** field in FlightCore's connection bar to the IP address of the
machine running FlightGear instead of `127.0.0.1`, and make sure the UDP
telemetry port (5500) and telnet port (5501) are reachable between them
(same LAN, firewall allowing those ports). No other changes needed.

## Verifying the install worked

1. `python scripts\simulate_fg.py` in one terminal (a fake FlightGear
   stand-in - no real FlightGear or internet needed).
2. `python main.py` in another, click **Connect**.
3. Live Telemetry should show a slowly circling aircraft over Nagpur,
   India within a couple of seconds. If it does, FlightCore itself is
   installed correctly and the problem (if any) is specific to your real
   FlightGear's launch flags, not this install.

## Building a standalone .exe later

Not done yet, but the pieces are in place for it:
`fgcore/gui/icons/flightcore_logo.ico` is a multi-resolution icon
(16-256px) ready for PyInstaller's `--icon=` flag, e.g. roughly:

```powershell
pyinstaller --name FlightCore --icon fgcore\gui\icons\flightcore_logo.ico --onefile --windowed main.py
```

Not tested yet - flag this back if you want it actually built and
verified rather than just scaffolded.
