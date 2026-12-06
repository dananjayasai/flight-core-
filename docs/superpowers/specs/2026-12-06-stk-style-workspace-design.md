# STK-Style Workspace (Phase 0a) — Design

**Status:** Approach approved by the user on 2026-12-06 ("yes do everything with more updated UI make it clean without bugs check for any bugs and fix bugs and make a clean working UI aswell"). Detailed design below, written for the user's review before planning.

**Roadmap:** Phase 0a of `docs/superpowers/specs/2026-12-06-stk-parity-roadmap.md`. Phase 0b (several radars/sensors attached to one platform, scenario format v2) is a separate spec that plugs into this one.

## What the user asked for

The user showed four STK 11 screens and said "see this how we want our app to have":
1. **Welcome to STK:** Create a Scenario / Open a Scenario / Training and Tutorials / Help / Exit STK.
2. **New Scenario Wizard:** Name, Description, Location, Start and Stop time (UTC).
3. **Main window:** menu bar, toolbars with an animation toolbar (reset, step back/forward, reverse, pause, play, slower/faster, current time, time step), **Object Browser** docked on the left, **3D Graphics** and **2D Graphics** windows side by side, **Timeline View** docked at the bottom.
4. **Insert STK Objects:** "Scenario Objects" and "Attached Objects" on the left, "Select A Method" on the right (Search by Address, From City Database, From Shapefile, Insert Default, Define Properties), Insert / Close.

User decisions in this conversation:
- **Layout:** replace the five tabs with the STK layout. Tab contents move to Properties windows and dockable panels; nothing is removed.
- **Startup:** a Welcome dialog with Create / Open Scenario **plus a "Quick Fly (Live Mode)" button**.
- **Attachments:** real multi-attach. That's Phase 0b; 0a gets the UI ready for it.
- **Quality:** clean, modern UI; a bug sweep is in scope.

## Hard constraints (verified in code and notes)

- **Nothing in FlightCore's window may overlap the embedded FlightGear view.** It's a foreign native window (`window_embed.py`), and Qt can't draw host widgets on top of it (`progress/NOTES.md`, the "nothing can be drawn on top" note). So the 2D and 3D views are **non-overlapping tiles in a splitter**, not STK's overlapping sub-windows. Menus, dialogs, tooltips and floating docks are separate top-level windows, so they can still appear above it.
- **The embedded view must be resized explicitly** (`window_embed.resize_window` via `SetWindowPos`) whenever its tile changes size, including splitter drags and layout switches. Qt's automatic container resize isn't reliable for it (NOTES.md, session 16).
- **Live time can't run backwards.** FlightGear can pause (`/sim/freeze/master`, `AutopilotController.set_full_freeze`) and speed up (`/sim/speed-up`), but it can't rewind a live flight. Step-back and reverse are enabled only when a recorded flight is open in Replay.
- **Fully offline, all our own work:** no web UI, no downloaded icon packs or fonts. Icons are SVGs we draw ourselves; the font is Windows' own Segoe UI.
- **Single FlightGear process and single settings connection** stay as they are (owned at startup and handed to the main window, per the current `ScenarioSetupWindow` docstring).

## Design

### 1. Startup: Welcome dialog (replaces the Live/Simulation mode chooser)

FlightGear keeps auto-launching in the background at startup, as today, frozen until a scenario starts. The Welcome dialog shows meanwhile:

- **Create a Scenario** opens the New Scenario wizard (section 2).
- **Open a Scenario...** opens a file picker on the `scenarios/` folder, then loads the file through the existing scenario-load path.
- **Recent scenarios:** the last 8 opened or saved files, stored in `AppSettingsStore`. A file that no longer exists is shown greyed out and removed on click, with a message.
- **Quick Fly (Live Mode)** opens the workspace with an unnamed, unsaved scenario containing only the SUT, and unfreezes FlightGear immediately, like Live Mode today.
- **Help** opens `progress/HOW_TO_USE.md` in the default viewer. **Exit** closes FlightCore and stops FlightGear (existing `force_stop`).
- The "FlightGear: starting... / ready" status from today's setup window stays visible at the bottom of the dialog.

The old Scenario Plan dialog (emitter counts) and the separate setup-phase map builder are retired. The workspace itself is now the builder, as in STK.

### 2. New Scenario wizard

One dialog with these fields:
- **Name** (required, safe as a file name) and **Description**.
- **Location:** folder, default `scenarios/`.
- **Start / Stop (UTC):** default start is now rounded up to the next half hour; default stop is start + 2 h. Stop must be after start.
- **SUT aircraft:** the same aircraft list the launcher uses today.
- **Start position:** airport + runway from the airport database, either **On runway** (default, matching the current uncommitted change of the default start to 0 ft / 0 kt) or **Airborne** at an altitude, speed and heading.

On OK, FlightCore creates the scenario, moves the SUT to the start position, sets FlightGear's clock to the scenario start time (so sun position and lighting match, which matters for EOIR), and opens the workspace paused at the start time.

### 3. Workspace layout (replaces the five tabs and the connection bar)

```
File Edit View Insert Scenario Analysis Tools Window Help
[New][Open][Save] [Insert Object]   [|<][<|][||][|>][-][ 1x ][+]  06 Dec 2026 06:30:00 UTC
+-Object Browser---+---------2D Map----------+------3D FlightGear------+
| Scenario1        |                         |                         |
|  SUT  Jaguar     |                         |                         |
|  Aircraft (1)    |                         |                         |
|  Facilities (2)  |                         |                         |
|  Ships (1)       |                         |                         |
|  Map points      |                         |                         |
+------------------+-------------------------+-------------------------+
| Timeline   06:30        07:00        07:30        08:00        08:30 |
|  SAM site 1   ####   #######                                        |
|  Frigate          ##          ####                                   |
+-----------------------------------------------------------------------+
 Connected 127.0.0.1:5501 | FlightGear running | Scenario1 (unsaved)
```

- **Menu bar.**
  - **File:** New Scenario, Open, Open Recent, Save, Save As, Close Scenario (back to Welcome), Open Recorded Flight (Replay), Exit.
  - **Edit:** Rename, Delete, Properties.
  - **View:** show/hide each dock; Layout: 2D + 3D side by side / 2D only / 3D only.
  - **Insert:** Insert Object..., plus one direct entry per object type.
  - **Scenario:** Scenario Properties, Reset to Start.
  - **Analysis:** Coverage Figures of Merit, Chains, Flight Log sessions + Excel export, Export PDW. Later phases add reports and graphs here.
  - **Tools:** Connection Settings, FlightGear Home + Install Emitter Control Script, Platform Library, Property Tree, Console.
  - **Window:** reset dock layout. **Help:** How to Use, About.
- **Toolbars:** a scenario toolbar (New, Open, Save, Insert Object) and an animation toolbar (section 5), with the current scenario time in UTC.
- **Object Browser** (left dock, the main navigation), detailed in section 4.
- **Centre:** 2D Map and 3D FlightGear view as two tiles in a splitter. The FlightGear tile shows a "FlightGear not running / Launch" placeholder until the render window is embedded. The Map's existing pop-out/dock mechanism (`_DockablePanel`, `_FloatingPanelWindow`) is replaced by this fixed tile plus the View → Layout presets.
- **Timeline** (bottom dock), detailed in section 6.
- **Live panels** as dockable panels, hidden by default, opened from View: Telemetry, Autopilot, Navigation, Patterns, RWR Scope, Data Logging. Each is the existing panel widget, re-hosted without being rewritten. Fuel & Weather and the Route Manager are *not* docks: each lives in exactly one place, the Properties window (section 4), because one widget can't be shown in two places at once.
- **Status bar:** connection state with a Connect/Disconnect button, FlightGear process state, and the scenario name with a "(modified)" flag. Host and port fields move to Tools → Connection Settings.

Dock widgets keep the fix from `8e59aa2b` (QDockWidget overriding forced floating flags). The dock layout is saved and restored per user with `QMainWindow.saveState`/`restoreState` in `AppSettingsStore`.

### 4. Object Browser and Properties windows

**Tree:** the Scenario at the root, then:
- **SUT:** the aircraft, with its route below it.
- **Aircraft:** airborne emitters.
- **Facilities:** static emitters.
- **Ships:** ship emitters.
- **Marine craft:** marine emitters.
- **Map points:** waypoints, destinations, airports.

Empty groups are hidden. Each emitter shows its radar and EOIR settings as child nodes ("Radar - Fire-control radar", "EOIR sensor - ..."). Phase 0b turns these into real, multiple attachments.

**Interactions:** a single click selects the object and highlights it on the map. A double click opens its Properties window. The right-click menu has Properties, Rename, Delete, Zoom To on the map, and Follow in 3D (the existing airborne-emitter chase view). Delete asks for confirmation. Selection is shared both ways with the map.

**Properties window** (STK style: page tree on the left, page on the right, OK / Apply / Cancel; Apply is enabled only when something changed). It is **non-modal**, so weather or route changes can be made while flying. There's one window per object: opening Properties again for the same object brings the open window to the front. Deleting an object closes its window. Pages:
- **Scenario:**
  - Basic: name, description, time period
  - Environment: today's Fuel & Weather panel
  - Platform Library: today's dialog contents
  - FlightGear: aircraft, FG_HOME, Install Emitter Control Script
- **SUT:**
  - Basic: aircraft, start position
  - Signature: today's SUT platform, RCS, radar and EOIR selectors
  - Route: the Route Manager
- **Emitter** (STK's radar page structure, added 2026-12-06 after the user asked to "see more detailed options for emitters and transmitters"; full option list and phase mapping in `2026-12-06-stk-emitter-transmitter-options.md`):
  - Basic: name, latitude, longitude, detection range ring
  - Radar: Radar type preset and the "Use real RF values" switch, with four sub-pages holding today's Add Emitter fields regrouped as STK groups them:
    - Mode: pulse width, PRI with PRF shown alongside, probability of false alarm (read-only)
    - Antenna: gain, mast/antenna height, facing and sector (Facility/Ship/Marine craft only)
    - Transmitter: frequency, peak power
    - Receiver: bandwidth, noise figure, system losses
  - EOIR: EOIR preset
  - Route/Pattern: airborne emitters only
  - 3D Model: the model assigned to its kind (read-only, with a button to the Platform Library page)

  STK options FlightCore can't compute yet (jamming, clutter, antenna pattern models, polarization, pulse integration, modulators) are not shown until the phase that implements them.

The Properties pages reuse the existing field widgets and validation from `AddEmitterDialog`, `PlatformLibraryDialog` and `FlightGearLauncherPanel`, moved into shared page widgets so the same form is never built twice.

### 5. Animation toolbar and scenario clock

- **Clock:** the scenario clock is FlightGear's own simulation clock (`/sim/time/gmt`), shown in UTC.
- **Play / Pause** maps to `/sim/freeze/master`. While paused, live detection keeps evaluating the frozen geometry, so the readouts stay correct.
- **Speed:** 1x, 2x, 4x and 8x via `/sim/speed-up`. Higher speeds are left out because FlightGear's flight model becomes unreliable at high time acceleration; the plan verifies 8x live and drops it if unstable.
- **Reset to Start:** moves the SUT back to the scenario's start position, sets the clock back to the start time, puts every airborne emitter back at its route start, clears the Timeline and pauses.
- **Step back, reverse and seek** are enabled only in Replay mode. The existing Replay transport bar is merged into this toolbar, so there is one set of time controls.
- **Stop time reached** (live): FlightGear pauses and a non-blocking bar appears saying "Scenario period ended", with "Extend by 1 hour" and "Keep flying (no stop time)" buttons.

Setting FlightGear's clock to an exact UTC time uses the existing time mechanism in `AutopilotController` (`/sim/time/warp`, see the comment at `controller.py` near `set_time_of_day`). The plan confirms the exact property writes against real FlightGear before relying on them.

### 6. Timeline

- **Axis:** the scenario time period, with a cursor at the current scenario time and horizontal scroll and zoom.
- **Rows:** one per emitter, built from live detection results already computed every tick:
  - **red bars** where that emitter detects the SUT (the same per-emitter "detected" boolean that Detection% and Coverage FoM already use);
  - **amber bars** where the SUT's RWR detects that emitter.
  - Bars grow live while flying; nothing is recomputed afterwards.
- **In Replay**, the axis is the recorded flight's span, and clicking the Timeline seeks there. Detection bars come from the recorded samples if the flight log stores enough to rebuild them; the plan checks what `emitter_samples` actually holds. If it doesn't, the rows say "not recorded" instead of drawing wrong bars.
- Phase 5 (analysis engine) later adds rows computed ahead of time from a planned route. That is not part of 0a.

### 7. Insert Object dialog

- **Left, Scenario Objects:** Aircraft (airborne emitter), Facility (ground radar site), Ship, Marine craft, Waypoint, Destination.
- **Left, Attached Objects:** Radar, EOIR Sensor, shown **greyed out with the tooltip "Coming in the next update (Phase 0b)"**. Object types that don't exist yet (ground vehicle, missile, area target) are not listed at all, so nothing fake is shown.
- **Right, Select a Method:**
  - **Click on 2D Map** (default): closes the dialog and arms a one-shot map click.
  - **Define Properties:** enter latitude, longitude and altitude, then the Properties window opens.
  - **From Airport Database:** places the object at a chosen airport.
  - **Insert Default:** places the object at the map centre with Platform Library defaults.
- **After inserting,** the new object is selected and its Properties window opens, except for Insert Default.
- **Existing paths:** the map's right-click "Add Emitter" menu and the Add Emitter dialog both keep working, routed through the same insert path.

### 8. Visual refresh

- **Theme:** one application stylesheet (`fgcore/gui/theme.qss`) replaces scattered per-widget styling. It keeps the existing dark navy and teal look, with consistent 8 px spacing, one font family (Segoe UI), 4 px corner radius, clear focus outlines and disabled states.
- **Icons:** about 30 SVG icons drawn by us in `fgcore/gui/icons/` (play, pause, reset, insert, the object types, radar, sensor and so on), loaded through `QIcon`. Nothing is downloaded.
- **Forms:** every dialog uses the same OK / Apply / Cancel button order and the same validation-message style (a red border plus a message under the field, not a popup).

### 9. Bug sweep (in scope)

Known bugs, verified in the current code or recorded from earlier reviews:

1. **Ground radar can't see an aircraft below its own antenna height.** `AzElMask` (`fgcore/los/engine.py:93-138`) starts each azimuth's required elevation at 0° and, with no terrain data, returns 0°. A target below the radar's height therefore always counts as hidden, even over flat ground; for example, a hilltop radar never sees a low-flying aircraft. It also takes the worst terrain angle over the full 50 km, so a near target in front of a far ridge is wrongly hidden. **Fix:** store a per-azimuth horizon profile (the running maximum terrain angle at each range step), look up the required angle at the target's own range, and with no terrain data use the true geometric horizon instead of 0°.
2. **Stray test settings reaching the real database.** On 2026-12-06 `fg_home_path` pointed at a deleted test temp folder. **Fix:** `MainWindow` and the startup window take a `db_path` parameter (closing the known `DB_PATH` design gap), and every verify script must use a temporary database. At startup, if FG_HOME doesn't exist or has no `Nasal` folder, FlightCore warns and offers the default `%APPDATA%\flightgear.org`.
3. **Platform Profiles leftovers** from its final review:
   - a 9th placed emitter of one kind never takes a slot freed later;
   - the SUT platform combo doesn't go back to "Custom" when a preset is changed by hand;
   - a negative slot index isn't rejected;
   - `PlatformProfileStore.reset()` is unused;
   - `_placed_script_reports_slots` isn't initialised in `__init__`;
   - no warning when the placed-slot query fails.
4. **A full code review** of every UI file this work moves or touches, with the findings fixed, then the usual final whole-branch review.

### 10. Testing

The project convention stays: throwaway offscreen verify scripts with `assert` and an `ALL_CHECKS_PASSED` line, plus a live FlightGear check with screenshots taken by me (never mouse or keyboard input on the user's screen). Every script constructing `MainWindow` passes a temporary `db_path`. The live check covers:
- Welcome → New Scenario → workspace;
- inserting a Facility by clicking the map;
- Play, Pause and 2x speed;
- Timeline bars appearing;
- side-by-side resizing of the FlightGear tile without a "squeezed" view;
- Quick Fly;
- opening a scenario saved by the old version.

## Decisions made for the user (change any of these)

- **Marine and Ship stay separate types** ("Ship" and "Marine craft"), because FlightCore already treats them as two kinds; STK has only Ship.
- **Speed tops out at 8x**, because FlightGear's flight model isn't trustworthy beyond that.
- **The old Scenario Plan dialog (emitter counts) is removed;** Insert Object replaces it.
- **Host/port fields move into Tools → Connection Settings;** the status bar keeps Connect/Disconnect.
- **Dark theme only;** a light theme isn't planned.
- **Old scenario files keep loading.** New metadata (description, start/stop time) is added as optional fields. Older FlightCore versions opening new files isn't supported.

## Out of scope for 0a

- Several radars or sensors per platform, and scenario format v2 (Phase 0b).
- New object types: ground vehicle, missile, area or line target, shapefile import (Phase 8).
- Reports, graphs and access intervals computed ahead of time (Phase 5).
- 3D radar cones or beams in FlightGear (Phase 4).
- STK's "Search by Address" and "From City Database" insert methods (need offline gazetteer data we don't have yet).
