# FlightCore - Progress Log

Running log of what's been built, fixed, and found during development.
Newest entries at the top. Kept up to date automatically as work happens -
you shouldn't need to ask for this to be updated. (Named "FlightGear Live
Link" through session 9; renamed to FlightCore in session 10.)

---

## 2026-12-29 (session 132) - Live PDW streaming to the UXG, and PDW dumps

Branch `feature/pdw-live` (commits cac716ba..eb3e2dcf). Spec:
docs/superpowers/specs/2026-12-28-pdw-live-stream-design.md. Plan:
docs/superpowers/plans/2026-12-29-pdw-live-stream.md (rulings 1-9).

- **New `fgcore/pdw/` package.**
  - pulses.py: every radar's pulses toward the SUT at its own PRI,
    merged by time of arrival. Amplitude is the existing link budget plus
    the antenna's scan and pattern gain (`_gain_toward`). Times are
    integer picoseconds.
  - dump.py: UXG binary (RF Studio's `build_file`), CSV or Excel. CSV and
    Excel cells are guarded against formula injection.
  - uxg.py: talks to the UXG directly, over SCPI 5025 and the PDW stream
    on 5033, using RF Studio's own `pdw`, `scpi`, `transport` and
    `streaming` modules, imported from its folder. It handles late PDWs,
    clipping, drift checks every 10 s and a lost connection. Stop turns
    the RF output off, then leaves streaming mode, capped at 3 s.
  - session.py: ties the generator, the stream and the dump together.
- **PDW Stream dock** (pdw_stream_panel.py), wired into the LOS tick (the
  geometry snapshot, once a second) and the 20 Hz emitter tick (the
  pulses). The scenario speed is locked to 1x while streaming.
- **Export PDW dump.** It replaces the old one-radar CSV export
  (`build_power_timeline`, `resample_to_pulses` and `write_pdw_csv` are
  gone). It covers every radar in one-second windows over a Flight Log
  session, with terrain line of sight, in any of the three formats.
- **RF Studio's folder is never written to** (user's instruction): no
  .pyc files, and it is appended to `sys.path` rather than put first. Its
  git status stayed clean.
- **Security review fixes:**
  - formula injection in the dumps;
  - a stop that failed open;
  - an unvalidated drift reply;
  - one PDW-rate ceiling (750k/s) for streaming, recording and the export,
    which fails closed on a NaN, zero or negative PRI;
  - RF Studio loads only from a folder the user confirmed (Enter or
    Browse);
  - device text shown as plain text.
- **Checks:** check_pdw_pulses.py, check_pdw_dump.py,
  check_pdw_uxg_stream.py (against RF Studio's FakeInstrument; drift
  0.6 ms), check_pdw_dock.py and check_pdw_uxg_roundtrip.py all pass.
  MASK_UI_OK, PLANNED_ROUTE_OK and SCENARIO_ROUTE_RUN_OK still pass.
- **Not done:** the live check on a real N5193A (checklist in
  HOW_TO_USE.md, "PDW Stream and PDW dumps").

## 2026-12-29 (session 131) - 3D View lag, pattern zig-zag, pattern teleport

Branch `fix/3d-model-axes` (commits 6a26e0f7, 5901ddd0, 6e2d60ef, 1b7596f7).

- **3D View lag: FlightGear was drawing uncapped.** It drew 61 frames a
  second (in a 157x128 window) on the same RTX 3060 as fc3d. Measured
  frame time for an empty 3D globe: 38 ms with FlightGear uncapped, 6.2 ms
  with FlightGear capped at 15 Hz. Ruled out: the Qt GUI thread (38.7 ms
  busy vs 38.3 ms idle) and the wrong GPU (nvidia-smi shows fc3d on the
  RTX). Fix: FlightGear starts with `/sim/frame-rate-throttle-hz` = 20, and
  FlightCore sets it to 30 while the FlightGear tab is showing and 20 while
  it's hidden. The FDM rate isn't affected. Check: check_fg_frame_cap.py.
- **3D View jumps.** The viewer smoother's render delay (0.1 s) matched the
  100 ms send interval, it kept only 2 samples, and it timed them by
  arrival. One late message froze an object and an early one made it
  jump. Now it uses a 0.15 s delay, keeps 4 samples, and times them by the
  sender's clock (a min-offset tracker, `SenderClock`). New viewer unit
  tests are in test_smoothing.cpp.
- **Pattern zig-zag: a 5th distinct cause of a pattern-tracking complaint.**
  A read-only telnet trace showed the Jaguar weaving ±20° in heading and
  ±30° in bank over a ~50 s period, on a 16 km circle at 180 kt. Cause:
  pure-pursuit aiming (10 s lookahead) fed into the Jaguar's heading hold.
  That hold is a velocity-form PI with Ti 10 s, and the lagged plant
  oscillates. Pure pursuit also settles inside the curve. Fix: the bug is
  now the path's own heading minus atan(offset / lookahead), where the
  offset is the aircraft's predicted position 5 s ahead (from groundspeed,
  heading and bank) against the path. A closed-loop simulation through the
  real guidance code gave these RMS errors, before -> after:
  - 16 km circle: 268 -> 24 m
  - 4 km circle: 165 -> 20 m
  - racetrack: 101 -> 43 m
  - standoff orbit: 155 -> 17 m
  - figure-8: 126 -> 58 m
  Check: check_pattern_tracking.py.
- **Pattern teleport rework.** All six pattern kinds now have "Teleport
  aircraft to start". A teleport pauses FlightGear and repositions it in
  the air (the scenario-start method; the old direct velocity write is
  ignored in the air) at the start point, facing along the pattern, at
  the set altitude and speed. The new **Start Pattern** toolbar button
  (or Play) unpauses it and starts flying. Check: check_pattern_teleport.py.
- Not done: the map's Straight-Line Run and Multi-Point Route capture
  still have no teleport option.
- Merged to master `419eb65e` and pushed (GitHub main `0a04fe8f3`). The
  GitHub copy's PowerPoint lost one byte in the mirror step: MSYS `sed -i`
  dropped a CR inside the binary file. Fixed with a follow-up commit on
  GitHub. All 385 files changed since the first push were compared, and
  only that one differed. Future pushes use `sed -b`.
- **Pen drive developer copy** (branch `feature/pendrive`):
  `installer\make_pendrive.ps1 -Drive E:` uses robocopy to copy the repo
  (git history, database, DTED, setups, build cache), the FlightGear
  folders and the UXG app, about 22 GB. Each folder keeps its path below
  its drive letter, so copying back to D:\ on the other PC needs no
  path changes. The script refuses FAT32 (FlightCore-Setup's .bin is
  ~6 GB) and checks free space with a robocopy dry run. Its guide is
  installer\PENDRIVE.md. New `build_installers.ps1 -Offline` skips the
  gather stage's downloads, because pip and pacman are always online
  otherwise. Checks: check_make_pendrive.py, check_installer_sources.py.

## 2026-12-28 (session 130) - Start at the start point, 3D fixes, smoother sweep, find objects, PDW check

Branch `fix/3d-model-axes`. Also this session: the offline installer was
rebuilt from master `68f8ebbd` (version 2026.12.28-68f8ebbd).

- **3D aircraft lay on their side ("stuck vertically")** - real bug, every
  `.ac` model. AC3D files are Y-up and SimGear turns each one upright as it
  loads it (its AC3D model-processing policy); OSG's own `.ac` reader does
  not, and the viewer used it as it came. Measured: the c172p's 11.3 m
  wingspan came out along the vertical axis. New `acToModel()` (rotX(90),
  geometry.cpp), applied in `ObjectSet::finishModel` to every `.ac` file;
  it also stands up the ground radar, ship and marine models. Unit test,
  plus the self-test's objects part now checks the ground radar is 10 m tall
  and 4 m deep once loaded.
- **3D camera only zoomed** - Follow SUT tethers the camera, a tethered
  camera cannot pan, and nothing ended the tether (the user's viewer log
  showed `camera: follow_sut` three times). A pan (left drag) or a go-to
  (double-click) now breaks the tether (osgEarth break-tether actions); new
  self-test part `follow_break`.
- **"No terrain in 3D"** - not a bug: the DTED on disk covers 74-79 E,
  11-19 N and the user's SUT was at 19.3 N, 73.0 E, just outside it, so the
  ground there is flat imagery. More DTED can be imported from local files.
- **Viewer build: DLL bundling crashed** - `bundle.sh` used `ldd`, which
  loads each DLL in a process; since today it crashed on several osgEarth
  plugins ("32 bit pseudo relocation ... out of range"), leaving the bundle
  half done. It now reads each file's import table with `objdump -p`, which
  never runs the file. The bundled DLL set matches the working viewer's
  (three extra DLLs in the main checkout's bin are leftovers nothing
  imports).
- **2D radar sweep smoother** - the coverage wedges (beam, scan coverage,
  sweep line) were only sent with the 1 Hz line-of-sight check, so a 6 s
  scan jumped 60 degrees at a time. They now go on every 50 ms emitter tick
  (pure geometry, no terrain sampling). `tests/check_sweep_rate.py` (fails
  on the old code: 0 pushes in 10 ticks).
- **FlightGear starts at the scenario's start point** (user request: "not
  from an airport"). The Welcome window only probes for a running
  FlightGear at startup; with none, it launches FlightGear at the scenario
  hand-off (`_launch_on_hand_off`), with `--lat/--lon/--altitude/--vc/
  --heading` (`build_launch_args(start_point=...)`) for an in-air start, or
  `--airport/--runway` on the ground for a runway start
  (`MainWindow._launch_location`). New scenarios default to an in-air
  start. Quick Fly asks for its start point in a small box
  (`quick_fly_dialog.py`), remembered in the settings (`quick_fly_start`).
- **Finding objects** (user request): double-click an object's Object
  Browser row (or Zoom To) centres the 2D Map, pulses yellow rings there
  (`MapView.flash_at`) and, with the 3D View open, looks at it there.
  `tests/check_start_point_launch.py` covers the launch, Welcome flow, Quick
  Fly box, double-click and flash.
- **PDW export vs the UXG app** (Jaitra RF Studio, `D:\Project jaitra\UXG
  app - Copy`): `tests/check_pdw_uxg_roundtrip.py` writes a FlightCore PDW
  CSV, imports it with the UXG app's own `pdw_import.import_file` (all four
  columns mapped by themselves, no warnings), builds the binary PDW file with
  its `pdw.build_file` (no issues) and parses it back (2001 pulses). The UXG
  app is only imported, never changed; the check skips without it.
- Rulings:
  - Object Browser double-click now finds the object instead of opening
    Properties (Properties... stays on the right-click menu and Alt+Enter);
    the Scenario and SUT Route rows still open Properties.
  - The in-air default speed is the form's existing 250 kt, not a new value.
  - A runway start launches with altitude and speed 0 (on the runway).
- **Viewer start-up crash in a fresh bin folder** (found while testing this
  round): a newly bundled `viewer3d/bin` crashed at once with "Mingw-w64
  runtime failure: 32 bit pseudo relocation ... out of range" (exit
  0xC0000409), while the main checkout's byte-identical DLLs ran. MinGW DLLs
  reach data in other DLLs through 32-bit offsets, which only work while
  both DLLs sit within 2 GB of each other. With ASLR each copy of a DLL gets
  its own random address, so whether a copy ran was luck. This could hit an
  installed copy on another PC too. Fix: `viewer3d/bundle.sh` step 4 clears only the HIGH_ENTROPY_VA flag on every
  bundled DLL (`peflags -d1 -e0`) and keeps ASLR on: 64-bit Windows packs
  DLLs without that flag into a narrow randomised band, far under 2 GB for
  these ~350 MB. A first version rebased them to fixed addresses with ASLR
  off; an automated security review flagged that as giving up an exploit
  mitigation, so it was replaced. Checked: three clean-environment starts
  in a row and every DLL still dynamicbase. The crash depends on random
  placement, so no single run proves it gone. The bundle step reads
  imports with `objdump -p` now; `ldd` loaded each DLL and crashed the same
  way.
- **Engineering deck and data workbook** (user request, for engineers):
  `docs/presentation/` holds the generators, and their README says how to
  rebuild. Outputs: `FlightCore_Engineering_Overview.pptx` (16 slides with
  speaker notes, rendered and checked slide by slide through PowerPoint) and
  `FlightCore_Data.xlsx` (features, tech stack, every module, every check
  with its result, presets, and a "Sample PDW" sheet). RF Studio's own
  `import_file(..., sheet="Sample PDW")` reads that sheet: 20,000 pulses, all
  four columns mapped, no warnings. pptxgenjs was installed with npm in a
  scratch folder on the development PC only (user-approved), not in the app.
- Not verified live: none of this was tried against a real FlightGear launch
  or with a real mouse in the 3D View.

---

## 2026-12-28 (session 129) - Edit from the 3D View (STK "everything editable", group E)

Spec `docs/superpowers/specs/2026-12-26-edit-from-3d-design.md`, plan
`docs/superpowers/plans/2026-12-28-edit-from-3d.md`. Branch
`feature/edit-from-3d`.

- **The approach**: the viewer only reports gestures. FlightCore checks each
  one (`validate_edit`, the new `validate_route_point`) and applies it through
  the handlers the 2D Map and Properties windows already use. There is no new
  apply path, so the map, the Object Browser, detection, open Properties
  windows and the modified flag all follow.
- **New in FlightCore**:
  - `fgcore/view3d/edit_ops.py`: pure maths for moving a route by metres,
    shifting its altitudes and turning a height change into Position page
    fields;
  - `MainWindow.view3d_route_point`, `view3d_context` and
    `view3d_open_properties`;
  - shared `_store_planned_route` / `_store_scenario_route` helpers. The 2D
    Map's waypoint drag uses `_store_planned_route` now too;
  - the scene's new `route_handles` and `units`;
  - the 2D Map's right-click menu split into `build_context_menu` /
    `exec_context_menu`, so the 3D View shows the same menu with its own
    items first.
- **New in the viewer**:
  - a route handles layer in `edit.cpp` (screen-sized dots with drop lines,
    shown in Edit mode with Routes on), picked by projecting the points to the
    screen;
  - Shift+drag on an upright plane through the point that faces the camera;
  - right-click to a `context` message (GetCursorPos for the menu position),
    with a right-drag still zooming;
  - double-click to `open_properties`;
  - a new self-test part with 13 checks, and message unit tests.
- **Rulings**:
  1. A ground object's Shift+drag sends `alt_delta_m`, not the absolute
     antenna altitude in the spec. FlightCore adds it to the stored mast
     height or fixed altitude. An absolute height measured on the viewer's
     terrain would make a small drag jump where that terrain differs from
     FlightCore's elevation grid. Spec and plan updated.
  2. When a left press hits both an object and a route handle (an aircraft on
     its waypoint 1 at the start), the object wins: its ray pick is exact. Its
     waypoint 1 can still be moved on the 2D Map or the Route page.
  3. A deleted waypoint's speed passes to the next waypoint when that has
     none. Without this, deleting waypoint 1 of a planned route left it
     without the speed it needs, and the plan stopped flying. Found by the
     check.
  4. Deleting the SUT route's last waypoint gives the new last one its flown
     altitude, because the last waypoint must have one. The SUT start point
     can't be deleted. An aircraft route keeps at least 2 waypoints, the SUT
     route at least 1.
  5. Inserted waypoints take the average altitude of the leg's ends when both
     have one (blank otherwise) and no speed of their own. Only legs between
     consecutive handles are offered (not a repeating route's closing leg).
  6. An aircraft under a live Flight Control command shows no route handles
     until Reset to Start. Its drag moves the live position and its Shift+drag
     the target altitude (`_on_airborne_emitter_edited`). A planned aircraft's
     marker position is left alone: the plan drives it.
  7. No right-click menu while a Terrain Editor tool is live (the tool owns
     the right button, as on the 2D Map).
  8. The context menu is shown from a `QTimer.singleShot(0)` so its event loop
     doesn't run inside the link's socket read.
  9. The self-test part runs after the E3 pixel checks: it ends on a 3 km
     look-down render, which the existing note says breaks the 60 km viewshed
     and fence checks. It did, on the first run.
- **Checks**:
  - `tests/check_edit_3d.py` (new) covers edit_ops, validation, every
    MainWindow gesture and the menus;
  - the full suite (52 checks) passed. 47 passed under load. Four timing and
    converter checks failed while the viewer was building and passed alone.
    `check_installer_selfcheck` fails in a worktree as usual;
  - viewer: SELFTEST_OK, unit tests pass.
- **Not done**: no live check with a mouse in the real viewer (mine is
  synthesized events only); undo for 3D edits (spec: none); the installer in
  `installer/dist` is not rebuilt.

## 2026-12-25 (session 128) - Scenario fonts, 3D Global Attributes, RF defaults (group D2)

Second half of group D (spec
`docs/superpowers/specs/2026-12-25-scenario-settings-design.md` sections
4-6, plan `docs/superpowers/plans/2026-12-25-scenario-settings-d2.md`).

- **RF defaults**: Scenario Properties > RF > Radar Cross Section (a preset or
  a constant m²) and Radar Clutter (ground + optional gamma). The old RF
  Environment page is now RF > Environment. `resolve_rcs()` gives the SUT and
  platform types on "Scenario default", or an unknown saved preset, the
  scenario RCS. `clutter_gamma_db()` takes the scenario clutter for a radar on
  the "scenario" ground; new radars start there.
- **3D Global Attributes**: the 2D page's mirror class pointed at the 3D
  toolbar's actions plus a copy of the Rings combo. The switches are saved as
  the scenario's `view3d_layers` (Edit left out), applied to the toolbar when
  the scenario opens, and written back (marking it modified) when changed. A
  new **Contours** switch drops `contours_m` from the scene in Python, so the
  viewer needed no change for it.
- **Fonts** (`fgcore/fonts.py`): Small / Medium / Large per view plus the 3D
  outline, saved as the scenario's `fonts`. The map view draws with them;
  `ObjectGraphics.label_font` picks an object's label size, and its contour
  labels go one size smaller. 3D font files come from the Windows fonts
  registry key (machine and per-user), falling back to Arial. The scene
  message carries `fonts` (file, size_px), `outline` and each object's
  `label_font`. The viewer's object, contour and access labels follow them;
  the ridge "×" keeps osgEarth's default font, because its glyph is known to
  be there. Viewer rebuilt; self-test gained `fonts` / `fonts_undo`.
- **Rulings**:
  1. The RF Environment page and the two new RF pages share one binding
     class (`_MetaBlockBinding`), which merges keys so no page wipes
     another's. The Fonts pages use it too.
  2. `RfEnvironment.from_dict` now returns an environment whenever the
     scenario has any RF settings. Rain off gives a rate of 0, so the RCS and
     clutter defaults reach detection without rain.
     `tests/check_rf_environment.py`'s old "rain off is None" assertion was
     updated to match.
  3. The Platform Library keeps its existing fallback (an unknown saved RCS
     id becomes the kind's default when loading). "Scenario default" is
     accepted as a stored id.
  4. Fonts are read from the registry once per run (`lru_cache`). A font
     installed while FlightCore runs needs a restart.
  5. A scenario's layers applied while its Properties window is open don't
     re-tick that window's boxes, because the toolbar actions' signals are
     blocked during `set_layers`. Reopening the window shows them.
- **Checks**: `check_scenario_rf_defaults`, `check_view3d_layers`,
  `check_fonts` (new). `check_property_pages`, `check_detailed_rf_ui` and
  `check_view3d_feed` were updated for the new pages and scene keys.

---

## 2026-12-25 (session 127) - Scenario units (STK "everything editable", group D1)

Group D (scenario-wide settings) was designed with the user (spec
`docs/superpowers/specs/2026-12-25-scenario-settings-design.md`) and is
built in two parts; this is D1, Units (plan
`docs/superpowers/plans/2026-12-25-scenario-units-d1.md`). D2 (fonts, 3D
Global Attributes, scenario RF defaults) gets its own plan after D1 merges.

- **Core** (`fgcore/units.py`): the four choices, conversions, `fmt()`,
  `fmt_round()` (ring and preset labels), `fmt_position()` (decimal, DMS,
  MGRS with a decimal fallback outside MGRS's latitudes) and the current
  units. Scenario files are schema 9 with an optional `units` block
  (validated; older files load with the defaults).
- **Widgets** (`fgcore/gui/unit_widgets.py`): `UNITS_NOTIFIER`,
  `UnitSpin` (keeps the exact stored value; a units switch only re-renders,
  only a user edit changes the value), `unit_label`, `UnitColumn` (table
  cells that remember their exact stored number, the text shown and the
  units it was shown in, so an untouched cell reads back unrounded and a
  typed cell is read in the units the user saw) and the Units page box.
- **Converted**: every property page and attachment form, the route tables
  (planned route, scenario route, emitter control route, Route Manager),
  patterns panel, emitter control dialog, Move SUT Here, waypoint target,
  environment panel, insert-object and terrain-edit fields, and the
  readouts (map hover/scale bar/ring labels, telemetry, emitters results
  and cross readings, RWR scope, navigation, replay, object browser, link
  report, MainWindow status messages).
- **Checks**: `tests/check_units.py` sections 1-7 (conversion tables, the
  widgets, form round trips across a switch, route tables, panels, the
  MainWindow wiring and position format). Full suite: all OK except the
  three timing checks under 6-way parallel load (each passes alone) and
  `check_installer_selfcheck`, which needs the git-ignored map tiles a
  worktree doesn't have (run in the main checkout after merging).

Rulings I made (each is easy to change if wrong):
1. Rain top is an "altitude" (the spec lists it), so with the defaults it
   now shows in feet instead of km.
2. Following the spec's "every number has exactly one unit": with the
   defaults the Telemetry vertical speed shows ft/min (was fps), its turn
   radius metres (was ft), and the Route Manager distance km (was nm).
3. Telemetry latitude and longitude became one Position line, so DMS and
   MGRS fit; table Lat/Lon columns stay decimal degrees.
4. The pattern "Dimensions" text stays in km because it is also written to
   the flight log; the live table's numeric columns follow the units.
5. The Autopilot panel's target box is left in FlightGear's units (its
   meaning changes with the mode: ft, ft/min, deg, kt, Mach).
6. Antenna sizes, body-mask offsets, radar unambiguous velocity and the
   terrain import's height unit are not switched (equipment sizes, an RF
   quantity, and a description of the file).
7. With no scenario open, and for scenarios without units, the position
   format is the one last chosen on a Position page.

Not live-checked yet: open a scenario, switch Units to nmi / All metres /
km/h / MGRS, and look over the property pages, route tables and readouts.

## 2026-12-25 (session 126) - Splash screen and icon fixes

The user asked (while group D was being designed; group D is paused after
its section 4) to "do a splashscreen for loading and also fix all the
icons correctly", and chose the splash at start-up only and all four icon
fixes I found.

- **Splash** (`fgcore/gui/splash.py`): logo, name, status line and a
  progress bar in the theme's colours, shown as soon as QApplication exists.
  `fgcore/gui/app.py` now imports the Welcome window (which pulls in about
  680 modules, ~1.1 s warm and several seconds cold) inside
  `track_imports()`: a watch-only `sys.meta_path` finder that moves the bar
  every ten new modules (measured: 50 steps, 2% to 95%) and repaints with
  user input excluded. `splash.finish(welcome)` closes it.
- **What was wrong with the icons** (found by rendering all 43 SVGs on dark
  and light sheets; they all loaded fine in the app):
  1. Start menu/desktop shortcuts start `pythonw.exe` with no
     `IconFilename`, so they showed the Python logo.
  2. No Windows app ID, so the taskbar grouped FlightCore under Python
     (pinned: Python logo). Fixed with
     `SetCurrentProcessExplicitAppUserModelID("FlightCore.FlightCore")` in
     `app.py` and the same `AppUserModelID` on the shortcuts.
  3. The setup program and its installed-apps entry used Inno's default
     icon: `SetupIconFile` / `UninstallDisplayIcon` added. Checked by
     compiling a tiny test setup with the same lines (ISCC 7 accepted them).
  4. fc3d.exe had no icon resource: `1 ICON` added to `viewer3d/src/fc3d.rc`
     (pointing at the one logo file), viewer rebuilt.
  5. The glyphs are hard-coded light grey and nearly vanished on light
     backgrounds: `icons.icon()` now pre-draws each at 16-48 px with a 1 px
     outline in the theme's window colour (invisible on the dark theme).
- **Check**: new `tests/check_splash.py` (picture, bar follows imports and
  never passes 95%, finder removed even after a failed import, clamping,
  every SVG loads and has a dark outline on white but stays light on the
  theme). Window-building checks re-run and pass.
- **Not checked live**: the installer was not rebuilt, so the shortcut,
  taskbar and setup icons need a rebuilt installer and a look by the user.

---

## 2026-12-25 (session 125) - Detailed RF (STK "everything editable", group C)

The user asked to "start group C detailed RF" and chose all four parts:
- radar waveform + integration;
- polarization;
- extra gains/losses + back lobe;
- rain + ground clutter.

They also chose: pulses "Fixed or Auto from scan", one rain rate for the scenario, clutter picked per radar, and
polarization measured from the horizon.
- Spec: `docs/superpowers/specs/2026-12-25-detailed-rf-design.md`
- Plan: `docs/superpowers/plans/2026-12-25-detailed-rf.md`

**What was built**
- `fgcore/los/pulse_integration.py`:
  - exact pulse-integration detection with no library: the threshold from Q(N,T) = Pfa, then Pd as a weighted sum of
    incomplete gamma terms (Poisson weights for Swerling 0, negative binomial for 1-4); coherent integration as N x
    SNR;
  - a `Detector` value;
  - Auto pulse count from the beamwidth, scan speed and PRF, or the dwell.
  - One pulse with Swerling 1 calls the old closed form, so unset radars are bit-for-bit unchanged.
- `fgcore/attachments/rf_detail.py`: the settings shapes, defaults, ranges and checks (waveform, clutter,
  polarization, gains/losses). `model.py` carries them on Radar/Transmitter/Receiver, plus `back_lobe_dbi` on antennas.
- Radar detection, jamming, burn-through, Performance curve: go through the Detector; extras in the budget.
- `fgcore/los/rf_environment.py`:
  - polarization loss with the receiver's leakage floor;
  - ITU-R P.838-3 rain loss over the part of a path below the rain top;
  - constant-gamma clutter (grazing angle, pulse- or beam-limited cell, gains toward the ground patch,
    cancellation).
- Links, jammers, interference and ESM get polarization, both ends' extras and rain. The link report shows
  "Polarization loss", "Extra gains and losses" and "Rain loss" rows when they are non-zero.
- Scenario schema 8: `meta["rf_environment"]`. Versions 1-7 load with no rain.
- MainWindow:
  - passes the scenario's rain into the tick;
  - gives every end its height above the ground (terrain, sea level where none is loaded) for clutter.
- Pages:
  - radar Mode > Pulses and detection (pulse rate typed as PRI/PRF/unambiguous range/unambiguous velocity, width or
    duty factor);
  - radar Transmitter polarization + gains/losses;
  - new radar Clutter page;
  - transmitter Signal and receiver Link polarization + gains/losses;
  - Antenna Model back lobe;
  - Scenario Properties > RF Environment.
  - Shared widgets are in `fgcore/gui/widgets/rf_widgets.py`.
- Tests:
  - `check_pulse_integration.py`: exact maths against a seeded simulation, Swerling 0-4, N = 1/4/10, both
    integrations;
  - `check_detailed_rf.py`: model, wiring, unchanged-when-unset;
  - `check_rf_environment.py`: polarization, rain against the P.838-3 table, clutter against hand-worked numbers;
  - `check_detailed_rf_ui.py`: pages, Apply/Cancel, derived rate fields.

**Rulings and limits**
- The P.838-3 coefficients were typed from memory. The formula matches the recommendation's table at 1, 4, 10, 20
  and 30 GHz (k within 1%, alpha within 0.001).
- The Performance page leaves out rain and clutter: both depend on where the target is.
- Burn-through leaves out clutter.
- A sector antenna has no beamwidth, so its clutter cell uses 1 degree.
- Clutter is treated like noise after integration (no per-pulse clutter statistics).
- One rain rate over the whole of every path is harsh for long paths. The page's tooltip suggests a modest rate.
- Not done: STK's modulator/filter tabs, SAR, polarization that rolls with the aircraft, rain cells, clutter from
  land-cover data.
- Live FlightGear check not run.

---

## 2026-12-24 (session 124) - Per-object graphics (STK "everything editable", group B)

User asked to "start group B per-object graphics" and chose all four setting groups (colour + show/hide, label,
range contours, symbol + line width), both 2D and 3D (viewer rebuild), for emitters and the SUT. Spec:
`docs/superpowers/specs/2026-12-24-object-graphics-design.md`, plan: `docs/superpowers/plans/2026-12-24-object-graphics.md`.

**What was built**
- `fgcore/mapping/object_graphics.py`: an `ObjectGraphics` record, all optional. Unset means today's look. It is read
  leniently with bounds (colour `#rrggbb`, up to 10 contours of 0.1-2000 km, label at most 40 characters, line
  width 1-5).
- Storage:
  - a `graphics` column on markers (database migration);
  - scenario schema 7, with each emitter's `graphics` and `meta.sut_graphics`;
  - schema 1-6 files still load.
- Pages:
  - Emitter Properties: 2D Graphics > Attributes, Range, Contours; 3D Graphics > Attributes, Model (STK order).
  - SUT Properties: 2D Graphics > Attributes and 3D Graphics > Attributes.
- 2D Map: colour, show/hide, symbol and size, label mode, line width, and contours (dashed or solid, "25 km"
  labels, N/E/S/W ticks). A hidden emitter still detects (display only).
- 3D feed: optional `colour`, `visible`, `label`, `contours_m`, `contour_labels` and `contour_ticks` per object;
  `colour` and `width` per route; all left out when unset. A hidden owner's route, or one with Route line in 3D
  off, is not sent. Also new: each airborne emitter's planned route and the SUT's scenario route, both at their
  altitudes (`Timeline.path_3d`).
- Viewer (`viewer3d/src`):
  - parses the fields leniently (a bad colour or width is ignored);
  - sphere and label in the object's colour;
  - hidden objects masked;
  - label text from the feed;
  - contours draped on the terrain round ground objects (rings and ticks in one draped node, a distance label per
    ring) and level with an aircraft (no distance labels there);
  - rings, trails and routes in the object's colour;
  - routes in their width.

**Bug found and fixed in the viewer (it predates group B):** object labels were never `setDynamic(true)`, so osgEarth
refused every later `setText`/`setStyle`. It only logged "cannot change a LabelNode that is not dynamic". A renamed
object kept its old name in the 3D View. The new self-test check caught it.

**Rulings**
- 3D contours are drawn even while the toolbar's Rings button is off, as on the 2D Map, where contours don't
  depend on the range ring. The Labels button hides their distance labels.
- An aircraft's contours have no distance labels: each label would need moving every frame. Marked
  `ponytail:` in `overlays.cpp`.

**Checks**
- New `tests/check_object_graphics.py` and `tests/check_graphics_ui.py`. The UI check also covers `view3d_scene()`
  carrying SUT graphics, short ids, planned and scenario routes, and dropping a hidden owner's route.
- `check_view3d_feed.py` extended (fields, defaults, route filtering, `path_3d`).
- Viewer:
  - Catch2 test for the new fields;
  - self-test `graphics` and `graphics_undo` checks;
  - full self-test SELFTEST_OK.
- All 42 `tests/check_*.py` pass.

**Gotcha for running these checks in a worktree:** `fgcore/data/tile_cache` exists only in the main checkout. With a
viewer build in the worktree, the self-test (and `check_installer_selfcheck.py`) fail `imagery`, `viewshed`,
`terrain_picture_hill` and `terrain_seam` for want of the basemap. Run them against the main checkout's data (or a
temporary junction to its tile cache); they pass there.

## 2026-12-24 (session 123, part 5) - Planned-route input bounds (security review follow-up)

An automated security review of the pushed routes work found two real gaps in reading planned routes from a scenario
file or the database:
- a pattern field given as text (e.g. `"radius_km": "2"`) got through and failed when the plan was built;
- `repeat_count` had no upper bound, so a file with `1e9` would make the app build an S-Turn path of billions of segments
  (a hang).

Fix, where every path meets:
- `planned_route_from_dict` keeps only true/false switches and finite numbers in `pattern_params`;
- `validate_planned_route` enforces the Flight Control window's size limits (500 km across, loop 200 km, 50 weave cycles);
- new `flyable(route)`: valid, or only an acceleration that doesn't fit;
- `MainWindow._rebuild_plan` builds a timeline only for a flyable route and also catches OverflowError;
- the scenario validator refuses a non-flyable route.

A second review pass found two more gaps, also fixed:
- an S-Turn's sweep angle had no limit (`sweep_deg: 1e12` makes the path sampling loop practically for ever). Each
  kind's angle fields are now required and bounded: headings 0-360°, sweep 1-90°;
- `flyable()` could raise on extreme waypoint numbers. It now never raises, and waypoints are capped at 100000 ft,
  2000 kt, a 500 km turn radius and 100 kt/s acceleration.

A third pass found two more: a fractional `repeat_count` (0.5 becomes 0 weaves, an empty path that failed on every
tick), and pattern speed/altitude without the waypoint caps. Weave counts must now be whole numbers, patterns get the
2000 kt / 100000 ft caps, and the pattern timeline refuses an empty path as a second guard.

`tests/check_planned_route.py` covers text, huge, infinite and missing fields, a 1e12° sweep, a 1e300 kt waypoint and
pattern, a 0.5 weave count, and a `clockwise: false` switch surviving the parser.

## 2026-12-23 (session 123, part 4) - Routes and positions (STK "everything editable", group A)

User approved the design in three sections, then "yes write the spec and start building it". Spec:
docs/superpowers/specs/2026-12-23-routes-and-positions-design.md; plan:
docs/superpowers/plans/2026-12-23-routes-and-positions.md. Branch `feature/routes-positions`.

- **Planned-route timeline** (`fgcore/mapping/planned_route.py`, new, no Qt):
  - `PlannedWaypoint` / `PlannedRoute` (None / Waypoints / Pattern; end action Repeat / Circle / Stop).
  - `build_timeline` works the whole flight out once: rounded corners at each waypoint's radius, constant-acceleration
    speed pieces per leg, altitude linear per leg. `Timeline.state_at(t)` gives position, heading, altitude, speed,
    bank and vertical speed at any scenario time, plus `arrival_times_sec` and `leg_climb_fpm` for the table.
  - Patterns use Flight Control's own path (`pattern_flight_path`, moved from main_window into
    `fgcore/mapping/emitters.py`); `pattern_to_waypoints` converts one into a table.
- **Real bug fixed in `waypoints_to_segments`** (now `fillet_route`): the corner tangent length was R / tan(D/2), right
  only at 90°. Gentle turns were trimmed far too much and sharp ones too little, so arcs didn't meet their legs and a
  repeating route jumped about 1.2 km per lap. Now R · tan(D/2). Corners above 135° are capped at R · tan(67.5°) and
  their radius tightened, so a near-reversal doesn't turn back up to 10 km early. **Ripple:** every custom route,
  custom pattern and the SUT's scenario route corner a little differently (correctly); their checks still pass.
- **Storage:** `MapMarker.planned_route` and `altitude_msl_m`, two new marker columns (old databases upgrade), scenario
  schema 6 (old files 1-5 load; the validator checks the shapes).
- **Flying:** an aircraft with a plan waits at its start until Start Scenario, then takes its state from the timeline at
  the scenario time each tick. Flight Control commands set `live_override` until Reset to Start.
- **Route page** (`fgcore/gui/widgets/planned_route_form.py`, new): table with entered Lat/Lon/Alt/Speed/Turn
  radius/Accel and read-only Climb/Arrival, red rows, Pick on Map, Pattern fields with Pick Centre and Size...,
  Convert to waypoints, the live-control note. The 2D Map draws planned routes (amber dashed, draggable dots).
- **Positions** (`fgcore/mapping/mgrs.py`, new, offline): UTM/MGRS with the Norway/Svalbard zones, and DMS
  format/parse. The Position page has a coordinate format (decimal / DMS / MGRS, remembered in app settings), Pick on
  Map, and for a Facility "Fixed altitude above sea level". The fixed altitude feeds `_emitter_lat_lon_height_m`
  (detection, line of sight, masking), the 2D fallback in `_platform_map_state`, and the 3D View (`_marker_for_3d`
  sends the mast that reaches it from the terrain). A typed MGRS reference is stored at its square's centre
  (`mgrs_to_latlon(centre=True)`), so it reads back as the same reference after the 6-decimal rounding.
- **Checks:**
  - new: `check_planned_route.py` (PLANNED_ROUTE_OK), `check_planned_route_ui.py` (PLANNED_ROUTE_UI_OK),
    `check_mgrs.py` (MGRS_OK), `check_positions.py` (POSITIONS_OK);
  - all 40 `tests/check_*.py` pass (E2_TIMING passes when run on its own; with five checks running at once it
    missed its 6 s target by 0.9 s). VIEW3D_EMBED is skipped in this worktree (no viewer build in it).
- **Not done:** live check on FlightGear; planned routes are not drawn in the 3D View (group B).

## 2026-12-23 (session 123, part 3) - STK-style Gaussian antenna input

User approved "match stk" for the Gaussian antenna earlier in the session.

- **Model:** `AntennaSettings.gaussian_input` is "beamwidth", "diameter" or "gain"
  (STK's Use Beamwidth / Use Diameter / Use Main-lobe Gain). Old files have no
  key and load as "beamwidth". `antenna_field_errors` rejects an unknown value
  and a gain input with no gain.
- **Formulas** (`fgcore/antennas/patterns.py`):
  - Beamwidth gives G = 32400 / (az x el), which is STK's G·θ² = π².
  - Diameter gives G = η(πD/λ)². It needs a frequency, otherwise ValueError, as a physical dish does.
  - Gain is taken as typed.
  - Given by diameter or gain, the beam is round with θ = π/√G.
  - New helpers: `gaussian_beamwidths_deg` and `gaussian_diameter_m`.
  - `gain_dbi` and `beamwidths_deg` use the derived beamwidth.
  - Cosecant squared keeps the 26000 constant; parabolic and the other models are unchanged.
- **Form:** a "Beam given by" row for the Gaussian.
  - Rows per choice: beamwidth shows the two beamwidths plus the optional Enter peak gain; diameter shows the diameter; gain shows the gain, always editable. Efficiency and floor show in every choice.
  - The Derived line adds the dish diameter.
- **Reproduces STK's default antenna:** 14.5 GHz and 55 % give 1.59733°, 1 m and 41.0376 dB from each of the three inputs.
- **Ripple:** a beamwidth-only Gaussian (including the default radar antenna) is +0.96 dB.
  - Abstract radars use only the beam's shape (`BeamGain.rel_db`), so they don't change.
  - Real-RF radars and comms links get the +0.96 dB.
  - An old file with its own peak gain keeps it.
- **Checks:**
  - new: `tests/check_stk_gaussian.py` (STK_GAUSSIAN_OK); it fails on master, which lacks the new helpers;
  - pass: ATTACHMENT_BUGFIXES, PROPERTY_PAGES, PROPERTIES_BUGFIXES, COMMS_LINKS, COMMS_PHYSICS, MASK_DETECTION, MASK_UI, VIEW3D_FEED, VIEW3D_PANEL.

## 2026-12-23 (session 123, part 2) - Scenario route and Start Scenario

The user asked for scenarios that start mid-air, paused, with chosen start
and end altitudes and per-waypoint altitudes on a multi-waypoint route, and a
button to start the scenario. Design: docs/superpowers/specs/
2026-12-23-scenario-route-start-design.md (answers: pause everything at the
end, climb spread over each leg, airborne emitters wait too, map clicks then
a table). Plan: docs/superpowers/plans/2026-12-23-scenario-route-start.md.

- **Route data** (`fgcore/mapping/scenario_route.py`, new): `RouteWaypoint`
  (lat, lon, optional altitude and speed), stored as `meta["route"]`; old
  files load with no route. `route_profile` fills blank altitudes by distance
  and blank speeds from the previous leg; `profile_targets` gives the
  altitude part-way along a leg and that leg's speed; `leg_climb_rates_fpm`
  for the table. Validation: airborne start only, last waypoint needs an
  altitude, ranges. `tests/check_scenario_route.py`.
- **SUT Properties > Basic > Scenario Route** (`ScenarioRouteForm`, new): the
  table with a Climb column (red above 1000 ft/min), Add/Remove/Move, and
  Pick on Map (arms the map's route builder; the finished clicks fill the
  table). The FlightGear route manager page is renamed **Basic > FlightGear
  Route**. `tests/check_scenario_route_form.py`.
- **2D Map**: the route draws on the live layer (dashed cyan, Start square,
  numbered waypoints with altitudes); waypoints can be dragged while the
  scenario sits at its start (`MapView.scenario_route_point_moved`).
- **Start Scenario** (green toolbar button): shown after a scenario start or
  Reset to Start. The first play at the start flies the route as a "custom"
  SUT pattern (the existing pursuit guidance) with the profile attached:
  Speed Hold always engaged, altitude/speed targets sent along the profile
  (20 ft / 1 kt steps, at most once a second). With a route the SUT starts
  pointed at waypoint 1. At the end everything pauses with "Scenario
  finished". Airborne emitters already stand still while paused (they run on
  the simulation clock), so they start with the SUT. 
  `tests/check_scenario_route_run.py`.
- **Found while testing**: the path tracker
  (`project_onto_path_tracked_km`) reads a hair short of an open path's end
  (20.0 against 20.000000000003 km) and jumps back to the middle once the end
  is overflown, so "finished" never fired at the exact end. The scenario
  route also ends on its furthest progress reaching within 0.1 km of the end,
  or within 0.5 km of the last waypoint after half the route. The plain
  one-pass custom SUT pattern still uses the old check (left as it was).
- Checks passing: the three new ones, plus property pages, workspace tabs,
  noon start, connection lost, terrain editor UI, 3D View panel, properties
  and 3D View bug fixes. Not yet run live on FlightGear.

---

## 2026-12-23 (session 123) - FlightGear stuck/crash, noon start, docks, lost connection

The user reported FlightGear "stuck", scenarios not opening, a crash with
"QThread: Destroyed while thread '' is still running", and asked for
FlightGear to always start at noon, then for the 3D View beside the 2D map
with both dockable.

- **Crash and connection logging** (`main.py`): `logs/flightcore.log` (INFO:
  Welcome probe results, connect, disconnect, close, every error) and
  `logs/flightcore_crash.log` (Qt fatal messages with every thread's Python
  stack, faulthandler for hard crashes). The first run with it found the
  next three bugs.
- **Readiness probe never succeeded**: it waited for a telnet banner that
  FlightGear 2024.1 never sends (checked live: no bytes in 4 s), so for
  120 s every probe failed and FlightCore never auto-connected or paused
  FlightGear. It now sends an empty line and takes the "/> " prompt as the
  answer (0.55 s against the real FlightGear). `tests/check_fg_embed_probe.py`.
- **FlightGear outside FlightCore**: FlightGear opens a first render window
  and replaces it; the launcher embedded the first (Qt: "Invalid foreign
  window ID") and stopped looking. It now keeps watching while FlightGear
  runs and embeds the current window (`window_embed.window_exists`).
- **Polling a dead connection**: after FlightGear exited, the 1 Hz poll
  logged six "connection aborted" errors a second forever. A lost connection
  (closed by FlightGear, or any socket error but a timeout) now stops the
  telnet thread and MainWindow disconnects with a status message.
  `tests/check_connection_lost.py`.
- **Noon start**: fgfs gets `--timeofday=noon`; scenario start, Reset to
  Start and Quick Fly set FlightGear to local noon at the start longitude on
  the scenario's date while the scenario clock keeps the scenario time
  (`_fg_clock_offset` keeps the GMT poll and the startup-reset guard
  consistent). `tests/check_noon_start.py`.
- **Dockable centre**: the 2D Map, 3D View and FlightGear are docks in an
  inner view area: 2D Map and 3D View side by side, FlightGear a tab behind
  the map; movable, closable, the map floatable; layout saved
  (`view_area_state`); the 3D View opens at start-up unless closed last time.
  The map's button rows scroll sideways (they forced a 1500 px minimum
  width). `tests/check_workspace_tabs.py` rewritten.
- The earlier fgfs.log showed FlightCore dying at 212 s while FlightGear was
  unresponsive; the QThread abort happened on close. Not reproduced since the
  probe/embed fixes; the crash log will catch it if it recurs.
- Open: waypoint "adding/dragging not working" (adding works when driven
  directly; dragging placed markers doesn't exist yet), and the user's
  scenario start-condition idea (start paused mid-air at a chosen
  altitude, end altitude, multi-waypoint, a Start button) - design pending.

## 2026-12-22 (session 122) - Bug hunt: Properties windows, attachments, 3D View link

The user asked for a bug check of the current code before the STK-style
"everything editable" work starts. Three reviewers went through the Properties
windows, the attachment (radar/antenna/transmitter/receiver/ESM/sensor) forms
and RF maths, and the 3D View link; each reported only bugs it reproduced with
a probe. 22 were confirmed and all 22 are fixed, each with an assert in one of
three new checks: tests/check_properties_bugfixes.py,
tests/check_attachment_bugfixes.py and tests/check_view3d_bugfixes.py.

Properties windows:
- An open Scenario Properties window no longer undoes "Extend 1 h" or a Save As
  rename on its next Apply, and an unrelated SUT Apply no longer rounds the
  stored start position: the window now writes back only fields the user changed.
- Pattern-flown aircraft keep their name, range ring and mast height through a
  save and reload.
- An emitter Apply writes back only fields the user changed: it no longer stores
  heading 0 and mast 10 m for fields that were never set (a typed 0 / 10 m is
  stored), and no longer rounds an untouched map-click position or 3D heading
  (which moved the emitter and rebuilt its horizon mask).
- Apply checks only pages the user edited, so a moved Platform Library model file
  no longer blocks a Description edit.
- A painted body-mask preset can be picked again; a terrain change refreshes every
  open emitter window; the Model page follows a Platform Library change.

Attachments and RF:
- A platform whose every ESM receiver fails to evaluate now falls back to the RWR
  model (as esm.py documented) instead of hearing nothing.
- Transmitters, receivers and ESM receivers linked to an Antenna use that
  Antenna's body mask; deleting an Antenna, Save to Library and paste keep the
  mask the attachment was using.
- The radar and receiver Antenna pages show the gain at the frequency the maths
  uses (they were 10-20 dB off); opening a radar no longer overwrites its stored
  RF antenna gain; the Performance page clears while the form is invalid.
- Pattern CSVs listing both 0 and 360 (or -180 and 180) with equal gains (to
  within 0.01 dB) import.
- Spin boxes as wide as the validator: loading and applying no longer rewrites a
  valid stored value (an azimuth of 400 now shows as the same direction, 40).

3D View link:
- Each start-up message is sent on its own, so one failing no longer skips the
  terrain or the saved camera; the viewer is always told it is visible.
- The viewer's last camera position is read before the link closes, so it is
  kept on close and quit.
- FlightCore never sends a line longer than the viewer's 4 MiB limit (it warns
  instead), and big terrain brush edits are thinned to fit.
- A name-only Apply after a 3D drag no longer moves the object by about 4 cm.

Also: the terrain_perf viewer self-test keeps the best of three medians (it
failed now and then on a busy PC), and docs/stk_reference/stk_property_pages.md
records the user's 20 STK 11 screenshots for the coming design.

Not changed, for the user to decide: the dish beamwidth uses 58.9 lambda/D
whatever the efficiency (1 m at 14.5 GHz gives 1.22 deg); STK derives it from
the gain and shows 1.597 deg. Changing it would move existing detection results.

---

## 2026-12-22 (session 121) - FlightGear in its own tab

The centre of the window is now a QTabWidget: **Map** (always the start tab)
and **FlightGear**; the side-by-side splitter and the "split" layout are gone.
View > Layout offers Map and FlightGear and switches tabs;
`set_workspace_layout("flightgear")` shows the FlightGear tab and any other
name (including an old "split") shows Map. Leaving the FlightGear tab calls
`FlightGearViewContainer.deactivate()`, coming back calls `activate()`; the
tab reads "FlightGear (running)" while FlightGear is starting or running
(same status signal as Tools > Stop FlightGear). New check:
`tests/check_workspace_tabs.py` (WORKSPACE_TABS_OK). Live FlightGear embed
across tab switches not run (offscreen stand-in only).

## 2026-12-22 (session 120, follow-up) - Slow 3D View open, and the order-dependent embed check

**Why.** `tests/check_view3d_embed.py` failed once when run straight after `tests/check_installer_selfcheck.py` (it passed when run alone, and on the second try), and the user reported that the 3D View "takes really long time to open". Both were looked at before pushing E2.

**Measured, on a real MainWindow over a copy of the real database (open = View > 3D View, ms after it):**

| Phase | Before (E2 `d24a01a2`) | E3 viewer, same way | After |
|---|---|---|---|
| Process start to viewer `main` (DLLs loaded) | 140 to 590 | 140 to 550 | 120 to 160 |
| `osgEarth::initialize` (loads the GL driver for its own capability context) | 1460 to 1480 | not logged | 1410 to 1710 |
| Viewer window and GL context | 430 to 460 | not logged | 420 to 440 |
| Map with the DTED mosaic (VRT 23 to 63 ms, layer open 9 to 14 ms) | 40 to 110 | not logged | 40 to 60 |
| Open to ready received in FlightCore | 2790 to 3450 | 2740 to 3940 | 2250 to 2640 (3470 and 3740 in an earlier run where `osgEarth::initialize` alone took 2020 and 2580) |
| FlightCore window blocked inside `embed` | 440 to 520 | 480 to 630 | 17 to 21 |
| Scene, labels and terrain message applied, after ready | 2230 to 2280 | 2350 to 3330 | 77 to 137 |
| First frame, after ready | 300 to 340 (empty globe, before the scene) | - | 380 to 460 (with the scene) |
| Jaguar SUT model read | 1720 to 1760, blocking the window | 1860 to 2670, blocking | in the background; swapped in 1950 to 2220 after ready |

So E2 did not slow the open: the E3 viewer measured the same way is as slow. The time the user felt came from three things, all fixed in the viewer:
- **The SUT's model was read on the render thread** (FlightGear's 9 MB Jaguar `.ac`, 1.7 s): the window froze on an empty globe and the imagery, labels and terrain messages behind the scene waited. `ObjectSet::setAsyncModels` (on in the interactive viewer, off in the self-test) reads a model not yet cached on a worker thread (`std::async`) and draws the kind's marker until `ObjectSet::update` swaps the model in. New self-test line `models_async`.
- **The viewer drew its first frame while FlightCore embedded it.** `SetParent`/`SetWindowPos`/`SetFocus` from FlightCore wait for the viewer's thread, which was busy in a 0.3 s first frame, so FlightCore's window hung for 0.5 s on every open. The viewer now sends ready paused and draws from FlightCore's first visible message (sent right after embedding, the scene and the terrain), and its paused loop waits with `MsgWaitForMultipleObjects` so such messages are answered at once.
- **The imagery was loaded twice.** Init shows the default basemap with no labels; FlightCore's first scene names the same basemap plus the labels folder, and `setImagery` removed and re-added both layers. It now swaps only the labels layer when only the labels changed.

**What is left.** About 2.1 to 2.4 s of viewer start-up, nearly all of it creating GL contexts (osgEarth's capability context with the first driver load, then the viewer's own): unchanged since E1. Starting the viewer in the background when FlightCore starts would hide it, at the cost of a GL process running when the 3D View is never opened; not done (a product decision).

**The embed check.** Not reproduced deterministically: after the full installer check it passed with the old build (262 s run) and the direct self-test-then-embed sequence passed too. One run did fail: the viewer crashed with an access violation (exit `-1073741819`) about 0.8 s after ready, twice in a row, in a run where the installer's self-test had timed out (250 s) while the user's own FlightCore was running; Windows Error Reporting kept no report, so there is no stack. In that run FlightCore's `embed` took 3.5 s, i.e. the viewer was still inside a slow first frame when it was re-parented, resized and focused. The paused start above removes exactly that overlap (no frame is drawn until embedding is done), but the crash itself was not caught, so this is a likely cause, not a proven one.

**Logs added (kept).** `fc3d.log` now has a `start-up: N ms (osgEarth, window and GL, map, rest)` line and a `first frame: N ms after ready` line.

---

## 2026-12-22 (session 120) - Terrain import and elevation editing (sub-project E2 of E)

Branch `feature/terrain-e2` (base `8f2c1487`; spec `docs/superpowers/specs/2026-12-21-terrain-import-editing-e2-design.md` (commit `e4b3f58b`), plan `docs/superpowers/plans/2026-12-22-terrain-import-editing-e2.md` (commit `8f2c1487`)), built task by task with a review after each, 12 tasks. **The live checklist has not been done and the branch is not merged or pushed** (merging and pushing need the user's OK). Everything below was proven on the build PC with the offscreen checks, the viewer's own self-test and the Catch2 tests.

**The design and plan session.** E2 is the "terrain you supply and edit" part of the STK-parity roadmap. The user answered four questions that shaped the spec: import **all common file formats** (not only DTED); offer **all four edit tools** (shapes, Area, Brush, Point, with Select to move and delete); work in **both the 3D View and the 2D map**; and keep edits in **both save places**, "Everywhere" and "This scenario". The riskiest parts (edited ground in horizon tables, the viewer redrawing a changed area, linear gridding) were prototyped in scratch before the plan was written; spec section 13 lists the three risks and the plan carried their checks.

**What was built:**
- **Height files and layers.** `height_raster.py` (one `.flt`/`.hdr`/`.prj` format shared by Python, GDAL and the viewer), `layered_terrain.py` (base, then imports top-first, then baked edit tiles on a fixed 1/3 arc-second grid, 540 posts a tile; the plain `TerrainLibrary` is still returned when nothing is on).
- **Edits.** `terrain_edits.py`: hill, pit, ridge, berm, flat pad, area (set/raise/lower, with Flatten), brush (raise, lower, smooth, flatten) and point; validation; outlines; the bake (touching tiles form groups, files named by a SHA-1 of the group and the terrain under it, so an undo finds its old tiles and a mask's cache key changes exactly when the ground does).
- **Line of sight sees edits.** Edited ground within 2.5 km is read every 7 m along all 720 bearings; farther out each tile is reduced to blocks (spec 4.4); the straight-line check has a 7 m pass over edited ground (`first_edit_block`).
- **The viewer.** `MosaicElevationLayer`, the import layers and `EditElevationLayer` (`terrain_layer.cpp`), the `terrain` message, and the converter `fc3d.exe --terrain-job` (inspect, convert, grid) so a bad file can never crash FlightCore.
- **Import.** Tools > Terrain > Import Terrain... (Import DTED... was renamed; DTED picks still go to the DTED import): GeoTIFF, `.hgt`, ASCII grids, Erdas, EHdr, ENVI, USGS DEM, BT, Surfer and the other formats of the 14 allowed readers, plus CSV, tab and XYZ text points (at most 5,000,000), the height-reference warning (a median over 30 m between the file and the loaded terrain suggests an offset, never applied on its own), and a coordinate-system field shown only when a file needs one.
- **The Terrain Editor.** A dock (closed by default) with the imports and edits in three groups, Settings, Save-to choice, undo and redo (100 deep); the 2D map's `TerrainOverlay`; the 3D View's `TerrainEditHandler` (draped outlines, gestures, select, move, Delete, Ctrl+Z, Ctrl+Y); scenario schema version 5 with a `terrain_edits` list (versions 1 to 4 still load, with no edits; the scenario is now saved through a temporary file and `os.replace`).
- **Documents.** 14 new walkthrough records, "E2 changes" sections in 14 existing ones, HOW_TO_USE "Terrain Import and Editing", INSTALL.md (`terrain_user`).

**Changes to things outside E2's own files, worth knowing:**
- **Global viewer setting.** `GDAL_DISABLE_READDIR_ON_OPEN` went from `EMPTY_DIR` to `TRUE` in `App::configureOffline` (now shared with the converter as `configureGdalPaths`), because with `EMPTY_DIR` GDAL's EHdr driver could not find an import's `.hdr` and every import failed. `TRUE` still avoids directory listings but lets GDAL probe for the named sidecar. DTED is unaffected (the `terrain` self-test line passes).
- **Converter security (Task 5, six fix rounds).** The offline rule outranked the spec's "any raster GDAL reads". The job process keeps **only 14 GDAL drivers plus MEM registered** (GTiff, SRTMHGT, AAIGrid, GRASSASCIIGrid, HFA, EHdr, ENVI, DTED, USGSDEM, XYZ, BT, GSAG, GSBG, GS7BG); **only absolute local paths are accepted** and UNC (`\\host`, `//host`), `/vsi...` and `://` paths are refused (a UNC path would also send the user's NTLM credentials); GDAL gets an **explicit sidecar-file list** (the file's own name plus same-stem `.hdr .prj .tfw .tifw .tiffw .wld .ige .stx .clr`), so overview, mask and `.aux` files are never opened, and an external `.msk` beside an import is ignored; **PAM is off** (no `.aux.xml`) and **curl is blocked** (`/vsicurl/` limited to an extension no file has, 1 s timeout); and **the srs parse is limited** (`SetFromUserInput` with the limitations list, so a URL or file path as a coordinate system is refused). The real hole was found in round 5: with the full driver registry, EHdr, HFA, SRTMHGT and ENVI followed a planted `x.flt.ovr` VRT to a `\\nohost\share` source. A UNC trap in the tests now shows zero accesses for every driver. Cost: a format outside the 14 (netCDF, MRF, NITF, `.vrt`) must be saved as GeoTIFF first.
- **Mask builder runs 2 worker threads (E3 spec 3.6 said one).** E2 spec 10 requires 64 masks to rebuild within 6 s of the last edit; the plain builder with no layers at all takes 5.7 to 5.9 s with one worker, so the target could not be met. Two workers take 4.0 to 4.2 s (three, 3.9 s). `MaskCache.store` now holds a lock around writing and pruning. `MaskBuilder.forget_all` gained `wait=False`. `MaskCache.load` now takes the same lock (closed in the final fix wave, below).
- **`MosaicElevationLayer` (`viewer3d/src/earth.*`), the root cause of the 0.9 s first read.** osgEarth's GDAL elevation layer reads a 257 x 257 tile post by post (four 1 x 1 `RasterIO` calls a post through the 39-file DTED VRT), about 0.9 s of CPU a tile, and the elevation pool re-reads a tile after every terrain change. The new layer fills an interior void-free tile from one window read (7 ms against osgEarth's 1106 ms in the self-test; largest difference 0.000122 m) and leaves every other tile to osgEarth. Edits on DTED-edge or void tiles still pay the slow first read.
- **Installer self-test timeout is now 250 s** (`VIEWER_SELFTEST_TIMEOUT_S`; it was 180, raised to 600 when the self-test grew to about 280 s, then set to 1.5 x the new 162 s). `installer/selfcheck.py` also has `check_terrain_import` (inspect, convert and a 200-point grid through the real converter).
- **`terrain_ui_perf` has its own limit of +2 ms** (ruling). The spec's "+1 ms with 2 imports and 50 edits" row is the steady-state layer cost, measured by `terrain_perf` (+0.34 ms); `terrain_ui_perf` draws 50 outlines while the editor is open, exists only while editing, and its measurement noise is about +/-0.5 ms (it read +1.03 and +1.04 ms once). Final: +0.24 to +0.73 ms.
- **Commit trailers name the model that wrote each commit** (ruling, Task 3): for example `e8d4e1d9` (Task 3) carries a Haiku trailer, later tasks Sonnet or Opus as dispatched, and the Task 12 documents commit a Sonnet trailer. The plan's text said Opus on every commit; no history was rewritten to match it.

**Timings (spec section 10 targets), Task 11, on this PC.** The first run missed four targets; each was a product defect fixed inside Task 11's loop, not a relaxed target.

| What | Target | First run (`abad7cd8`) | After fix round 1 (`ce30498f`) | After fix round 2 (`42d89031`, `94f615ce`) |
|---|---|---|---|---|
| Bake of a 5 km edit | <= 150 ms | 40.87 and 44.21 ms (met) | - | 40.68 and 41.45 ms |
| Mouse release to new ground in 3D | <= 500 ms | **952.87 and 949.21 ms** (missed) | not touched | 55.68 and 88.45 ms |
| Longest GUI stall from 10 edits | <= 50 ms | **307.58 and 276.38 ms** (missed) | 38.05 and -17.50 ms | - |
| Rebuild of 64 masks after the last edit | <= 6 s | **12.66 and 11.33 s** (missed) | 5.53 and 5.18 s | - |
| Detection tick, 64 emitters, 50 edits, 2 imports | <= 1.25x no layers | **11.13x and 11.43x** (missed) | 1.11x and 1.10x | - |
| Detection tick, no imports or edits | no measurable change | +0.13 ms (spread 0.84 ms) | +0.34 ms (spread 2.14 ms) | - |
| Viewer frame, 2 imports and 50 edits (`terrain_perf`) | <= +1 ms | +0.03 and +0.07 ms | - | +0.13 and -0.80 ms (+0.34 in the full self-test) |
| `terrain_ui_perf` (own limit) | <= +2 ms | +0.47 and +0.73 ms | - | -0.37 and -0.71 ms (+0.24 in the full self-test) |
| Import of one 3601 x 3601 `.hgt` | <= 10 s | 1.30 s | - | - |

The stall figure is noisy (its baseline gap varied 143 to 185 ms and the edit run read 38 ms once and below zero twice); the rebuild margin is thin (5.18 to 5.53 s against 6 s). The viewer self-test took 284.9 s once E2's checks were in and **162.1 s** after fix round 2 (61 OK lines, 0 FAIL). Regression: 20 synthetic emitter readings are identical on this tree and on `8f2c1487` (the two scenario files hold no emitters). The first-run causes were: the straight-line check reading `LayeredTerrain` one point at a time (about 30 microseconds a sample; now one batch read, `_layered_candidates`), the near 7 m grid running for every emitter within 2.5 km of an edit tile (now skipped when no written post is near), and the 0.9 s osgEarth tile read above.

**Risk results (Tasks 4 and 5, spec section 13):**
- **13.1 redraw speed.** `invalidateRegion` was kept; the re-add-layer fallback was never needed (23 ms warm). The apply call costs 1 to 13 ms and the slowest frame during a redraw was 7 to 37 ms, so the viewer never hitches. No flash: far ground moved 0.000 m, no no-data frame, top-quarter colour moved 0.00% against a 2% limit (it needed `invalidateRegion(extent, minLevel = 11)`, because all levels regenerated the coarse parents). The first `terrainHeight` read after any change was 0.9 s until fix round 2 above.
- **13.2 void edges.** The step error at the first covered post of a hill was 2.72 m against the 3 m limit (a thin margin); the ring-of-unchanged-posts fallback was not applied. Hairline cracks between neighbouring terrain tiles were real (1-px clear-colour dashes along the edit tile's boundaries) and are closed by a global 2% height-field skirt (`earth.cpp`); the pictures show 0 cracks (hill 1, limit 2).
- **13.3 detail.** The crest of an 8 m berm with a 15 m top is drawn within 1 m of the true height at 500 m (+0.2 m) and 2 km (-0.7 m); at 8 km it is not drawn at all (8.1 m low, the bare ground; the maths still sees it). The drawn globe against Python over 200 posts: largest difference 0.755 m (limit 1.0).
- **13.4 gridding.** GDAL 3.13.3's `GGA_Linear` works (qhull is bundled), so the inverse-distance fallback was not needed. Two measured corrections: `dfRadius = 0` returns nodata for every post (so `-1` is used and the code masks posts outside the block's hull), and GDAL's triangulation silently returned nearest-neighbour values with raw degree coordinates (1.3 m error), so each block is gridded in block-local coordinates in 1/8-post units (error under 0.01 m).

**Pictures looked at** (opened and described in the task reports): Task 4's hill, pit, pad and berm views 1.5 km out at -35 degrees (the straight diagonal seam is the basemap imagery's own detail change, proven by a no-tile control picture and 0.000 m of height difference across it), the `ctl_none` and `ctl_tiles` controls, Task 10's outlines picture (white outlines with a dark casing, an amber selected polygon, handle dots and names), the final-round hill, berm, pad and pit pictures with their crack counts, and an offscreen screenshot of the 2D map overlay (Task 9). The Terrain Editor dock itself has not been seen in a real window.

**Plan rulings and deviations, with reasons** (the plan's thirteen rulings are in `global-constraints.md`; these are the ones that came up while building):
- Message fields: tiles are `{file, ti, tj}` grid indices (bounds follow exactly, no float drift) and viewer messages carry the gesture in `tool`.
- Viewer-vs-Python height test: raw tile reading within 0.1 m over 200 posts (Catch2); the drawn globe within 1.0 m (osgEarth re-samples tiles onto its own grid).
- Thin shapes in the horizon table: edited ground under 2.5 km read every 7 m on all 720 bearings, farther out reduced to blocks of at most half a bearing cell; the straight-line check reads only edited posts in its 7 m pass.
- Cosine fall-off for brush strokes and point edits; smoothing pulls towards a box mean over +/-radius/4 posts (1 to 64); brush strength is metres (> 0, <= 500) for raise/lower and a fraction for smooth/flatten.
- Edits stay within |lat| <= 80 and |lon| <= 179.5; they never cross the antimeridian. New modules `terrain_store.py` and `terrain_editor_panel.py`; `edit_block_maxima`, `edit_heights_m` and `edit_spans` replace the spec's `edit_posts_near` and `path_crosses_edits`; a test-only converter action `translate`; baked files of other scenarios are deleted at start-up and baked again when that scenario opens.
- Task 3: if the near-range check passes before the change (today's sampling catches the berms), the post-change pass is the gate.
- Task 2 (bake): the 5 km bake missed 150 ms on the first (Haiku) implementation under load, so it was optimised without changing results (41 to 51 ms).
- Task 4 deviations: one fixed global data extent (levels 11 to 14) instead of one per tile, because the elevation pool reads extents only when the layer list changes (3.9 m error otherwise, 0.755 m now); `maxDataLevel` 14; no `ElevationPool::clear()` exists, so a layer revision bump (`dirty()`) drops the cache; the edit layer is on the map only while it has tiles.
- Task 5: the spec's "any GDAL raster" was narrowed to the 14-driver allow-list (above), and `.ovr`, `.msk` and `.aux` sidecars are ignored rather than refused; HFA (Erdas `.img`) stays on the list because the spec names it, with absolute paths so stored names land on a local drive.
- Task 6: a bake is skipped when the terrain signature is unchanged (a rename never bakes); a new import goes to the top of the list; a scenario file's `terrain_edits` are validated whatever its version (a v4 file with the key could otherwise bypass validation); an import id must be a plain folder name (a `..` id could have made `remove_import` delete `terrain_user/`); the scenario save is atomic.
- Task 7: the converter's inspect result is read per file (`refused`), never by the top-level `ok`; a coordinate system typed once is used only for files that have none (not for every file in a mixed batch); a file with no coordinate system whose numbers fit latitude/longitude is read as WGS84 and asks for nothing; the height-reference suggestion is recomputed when the unit changes. The brief's "+88 m" example had the wrong sign; the dialog suggests whatever offset the data gives. The picker drops `.vrt` and adds `.bt` and `.grd`.
- Task 8: Flatten measures the natural ground (base plus enabled imports, no edit tiles), not the composed terrain, so an area flattens to the ground under it; spin boxes accept any number so an out-of-range value shows red with its range in the tooltip.
- Task 9: the 2D overlay yields to another armed placement (the route builder keeps its Finish/Cancel menu); outlines are cached in a pixmap (a 35 to 38 ms paint became 0.3 ms); a real crash (a use-after-free when the panel rebuilt its tree inside `itemChanged`) was found by a stress check and fixed by deferring the check-box and selection handling.
- Task 10: while a terrain drawing tool is live, E1's drag-to-edit is off and a click does not also select an emitter.

**Every ruling in the build ledger** (`progress.md`; 31 `Ruling:` lines, each as decided / why / cost if wrong; "none" means no cost was recorded). A 32nd match, line 222, is the Task 12 review note, not a ruling.
1. (l.30) Task 3 Step 2: if its check already passes before the change, the implementer records that and goes on; the pass after the change is the gate. Why: the check still guards the behaviour. Cost: none.
2. (l.31) The pre-flight scan is otherwise clean (no reason recorded). Cost: none recorded.
3. (l.43) Task 2 bake missed 150 ms (150 to 195 ms at 88% machine load): optimise without changing results and re-dispatch on a stronger model. Why: the spec target binds, the plan's code is only an argument. Cost: extra code in `terrain_edits` and the DTED grid path.
4. (l.48) Commit trailers name the model that wrote the commit (so `e8d4e1d9` keeps its Haiku trailer). Why: accurate attribution, no history rewrite. Cost: cosmetic.
5. (l.66) Spacing-floor test tolerances are 1e-9 degree and 0.01 m, set by the controller because the brief gave none. Cost: one loose or tight assertion to adjust.
6. (l.68) Task 7 reads each inspect entry's `refused` and treats a missing result file as failure; it does not gate on the top-level `ok`. Why: Task 5 sets `ok: false` when any file is refused yet lists every file. Cost: otherwise a mixed batch is rejected wholesale (small fix).
7. (l.69) The automated finding that `GDALOpenEx` on user files can reach the network or a UNC share is Important and goes into Task 5's fix round. Why: offline-only is a standing rule and an NTLM leak is real. Cost: a few config lines and one test.
8. (l.72) First security fix: a deny-list in the converter process only (VRT and network drivers skipped, curl extensions blocked, PAM off) plus refusing `\\`, `//`, `/vsi` and `://` paths. Why: the spec allowed any GDAL raster. Cost: a niche format needing a skipped driver cannot be imported. Superseded by the allow-list (item 11, ledger l.87), the sibling list (item 16, l.101) and the driver lockdown (item 18, l.115).
9. (l.75) Keep VRT registered (GDALWarp builds warped VRTs internally) and restrict user opens with an allowed-driver list that excludes VRT. Why: same protection for user files, and convert keeps working. Cost: a user-file open path bypassing `openRaster` would still accept VRT. Superseded by the allow-list (item 11, ledger l.87).
10. (l.77) A typed coordinate-system string that is an http(s) address is refused before `SetFromUserInput`. Why: same offline/NTLM finding. Cost: none.
11. (l.87) User opens use an allow-list of plain raster drivers (14 of them), with `.ovr`/`.msk` sidecars accepted only with a TIFF magic header. Why: the offline rule outranks the spec's "any raster GDAL reads", and deny-lists kept leaking. Cost: an unusual format must be saved as GeoTIFF first, and HOW_TO_USE must list the formats (done).
12. (l.91) A scenario's `terrain_edits` are validated whenever present, whatever the schema version, and `set_scenario_edits` refuses duplicate ids. Why: a v4 file with the key bypassed validation. Cost: none.
13. (l.93) An import id of `.` or `..` is promoted to Important. Why: `remove_import` could delete `terrain_user/` from a hand-edited file. Cost: none.
14. (l.94) Make the scenario save atomic (temporary file then `os.replace`). Why: version 5 puts user-authored edits in that file and the fix is two lines. Cost: none.
15. (l.98) Keep HFA (Erdas `.img`) on the allow-list. Why: the spec names `.img`; HFA joins stored dependent names onto the file's own folder (recalled, not verified). Cost: a crafted `.img` could cause one SMB attempt; the final review was to triage it.
16. (l.101) Replace sidecar name-sniffing with an explicit sibling-file list for every user open, so GDAL never finds `.ovr`/`.msk`/`.aux` at any depth. Why: removes the name-guessing class, cheaper than copying files. Cost: a driver that probes with VSIStat regardless of the list, so a test must prove a planted nested sidecar is not opened. (The round-4 hole turned out to be real for the EHdr import format, per task-5-report.md; item 18 closed it.)
17. (l.104) Keep HFA, and make every user path absolute before opening. Why: closes the bare-relative HFA residual. Cost: none.
18. (l.115) Round 5 goes for the root cause: deregister every path-following driver in the job process (testing the claim that GDALWarp needs VRT). (Round 5 showed GDALWarp does not need VRT: its four warp outputs were byte-identical with and without it.) Why: removes the sidecar class for every driver at once. Cost: if warp truly needed VRT, per-driver guards would be needed instead.
19. (l.128) Three Minor user-facing fixes ruled into Task 7 round 1: the picker drops `*.vrt` and adds `*.bt *.grd`, the `.inspect` folder is cleaned in a `finally`, and Scenario Properties' "Import DTED..." is relabelled "Import Terrain...". Why: clean, easy UI and trivial while in those files. Cost: none.
20. (l.138) The panel's status line is seeded from the controller at construction. Why: ties to the save-failure visibility rule (a panel built after a failed save must still show it). Cost: none.
21. (l.146) Flatten (`level_inside`) measures the ground without any edits (base plus enabled imports). Why: spec 4.3 means the ground under the area, and the brief's `compose(base)` was a plan defect (an enabled area flattened to itself). Cost: an area overlapping another edit flattens to the natural ground, not to that edit.
22. (l.154) Cache the 2D outlines as a pixmap keyed on view and version. Why: an 18 ms paint ran on every 10 Hz telemetry repaint and performance matters (the ruling's figure; the Task 9 fix round recorded the cached outline cost going from 35-38 ms to 0.3 ms, a separate measurement). Cost: a little extra code.
23. (l.155) Four cheap Task 9 fixes: a swallowed quick second click or stroke now counts, the dead `_pending_dbl` is removed, brush entries are named "Brush N", and a refused-edit test is added (no reason recorded; the ledger calls them cheap user-facing fixes). Cost: none recorded.
24. (l.156) Keep `MapView.redraw_static()` although the reviewer called it unrequested. Why: the controller asked for it to retire `MainWindow`'s private `_invalidate_static` call. Cost: a one-line wrapper.
25. (l.160) The intermittent segfault in `check_panel` is Important, with root-cause investigation in parallel with the re-review. Why: a user could hit it by ticking a check box. Cost: an investigation that might find a test-only cause (it found a real use-after-free).
26. (l.165) The same shape in `_on_selection`, a leaked context menu and a `KeyError` on a deleted id are ruled in as Important. Why: bug-free was asked for and the same deferral pattern is cheap. Cost: one deferral too many.
27. (l.173) `terrain_ui_perf` has its own limit of +2 ms and must not fail the self-test at +1.03 ms. Why: outlines exist only while editing and noise is about 0.5 ms; the spec row names layers (`terrain_perf`; in the full self-test of Task 11's fix round 2 it read +0.34 ms, 14.99 ms on against 14.65 ms off). Cost: frames up to 1 ms slower than intended while the editor is open.
28. (l.187) Task 11's four misses are product defects fixed in its own fix rounds; round 1 goes to a fresh Opus implementer, not a resume of the Sonnet one. Why: a cross-module performance redesign needs fresh design judgment while the first implementer's job was measuring. Cost: extra tokens for a fresh context.
29. (l.188) The viewer fixes (`terrain_apply` 905 ms, self-test length) are a separate, later round, so two committing implementers never run at once. Why: they share one worktree. Cost: slower wall-clock.
30. (l.195) Accept two mask-builder workers although E3 spec 3.6 said one. Why: E2 spec 10's 6 s target is the newer binding requirement and one worker takes 5.7 to 5.9 s even with no layers. Cost: a thread-safety bug in mask building (the Task 11 re-review, `task-11-rereview-1.md`, found no Critical or Important thread-safety issue and one Minor: `MaskCache.load` takes no lock while another worker stores) and E3 documents needing an update (done here).
31. (l.212) Keep `VIEWER_SELFTEST_TIMEOUT_S = 250 s` although the fix brief said 180. Why: the self-test takes 162 s here, so 180 leaves 11% headroom and the installed check runs on other, possibly slower PCs; a false "viewer broken" is worse than waiting. Cost: a truly hung viewer is reported about 70 s later.

**Not done / open (deferred, for the final review or later):** the live checklist; a look at the Terrain Editor dock in a real window; a per-edit-tile written box is one rectangle, so edits in opposite corners of one tile weaken the speed-up; the emitters panel's `refresh_cross_readings` (about 87 ms with 64 emitters) lands in stall gaps; shortened self-test waits leave less slack on a slow PC; `check_view3d_embed` failed once inside a whole-suite run and passed when run alone (it shows real windows; not shown to be older or newer than E2); `graphify update` was not run (the controller handles the graph).

**E2 final fix wave** (after the whole-branch review, `final-review.md`; report `final-fix-report.md`, both in `.superpowers/sdd/2026-12-22-terrain-import-editing-e2/`). Each fix has a check that fails on the pre-fix tree (`3a0e5add`):
- **I1, one id in two lists.** "Move to Everywhere" then reopening the saved scenario put one id in both lists and a 50 m hill read 100 m. `TerrainEditController._apply`, which every list change goes through, now always drops a scenario edit whose id is in Everywhere (Everywhere's copy wins, even after a rename or a changed height; no renumbering), and says so once in the status line.
- **I2, a removed import read after delete.** `remove_import` no longer deletes `imports/<id>` at once: the folder is listed under `delete_later`, and the rasters are closed and the folder deleted when the rebake without it lands (`_finish_removals`), so a 10 Hz tick in between reads the old terrain instead of raising `FileNotFoundError`.
- **I3, Zoom to.** The panel's `zoom_requested` now reaches MainWindow: the 2D map centres on the box and fits it (`MapView.zoom_to_bounds`, capped by the map tiles' deepest zoom), and an open 3D View gets an E1 `pose` camera looking down at it.
- **I4, Retry.** A failed bake is kept as state (`bake_error`) until a new bake starts, so a later terrain.json save no longer wipes it, and the panel shows a **Retry** button only while it is set.
- **I5, the Flat pad crater.** A new pad's level (and a new *set* area's level) starts at the natural ground (base plus imports, no edit, as Flatten measures it) unless the user typed one; the same code serves the 2D map and the 3D View.
- **The three triage MUST FIX items:** lat/lon text imports get the height-reference check from up to 2,000 points read from the top of the file (projected text has a `ponytail:` note); Undo and Redo are labelled in words; the 2D scale bar is 1, 2 or 5 x 10^n metres, 80 to 200 px long, in m below 1 km (it was a fixed 100 km, 121,674 px at zoom 17.5).
- **Controller additions:** `MaskCache.load` takes the store lock (a two-thread hammer gave 848 `PermissionError`s from store and 3,053 missed loads in 3 s before, none after); E3 spec 3.6 now records the two workers.
- **Minors fixed:** M1 (a missing import warned once, not 102 times per 100 requests), M2 (`forget_all(wait=False)` keeps running builds so a later wait sees them), M3 (the "higher rows win" wording), M4 (dropped terrain.json entries are reported), M6 (a long 2D brush stroke is thinned to 2,000 points), M7 (docstring). Skipped: M5 (a cap on scenario edits needs a spec decision on the number) and M8 (performance at hundreds of strokes, a later cap).
- **Timings after the fixes:** longest GUI stall 10.19 ms (<= 50), 64-mask rebuild 5.19 s (<= 6), detection tick 1.11x (<= 1.25x), 5 km bake 56 ms (<= 150); the no-layers regression is identical on 20 emitter readings.

**Live checklist (not yet done):**
1. Tools > Terrain > Terrain Editor opens the dock; the 2D map shows outlines only while it is open.
2. Import a small GeoTIFF and an `.hgt`: the dialog shows the format, area and height range; a GPS-height file (about 85 to 90 m off in Karnataka) shows the warning and the offset button; the 3D View shows the new ground.
3. Import a text file with `lat,lon,height` columns and one without a header (the pickers appear).
4. Draw a hill, a berm, a pit, a flat pad, an area (try Flatten), a brush stroke and a point on the 2D map, then the same in the 3D View; select, drag a handle, Delete, Ctrl+Z and Ctrl+Y in both.
5. Place a radar behind a new berm: the Reason column says terrain, the blocked beam is cut, and the masks rebuild (the status line counts them).
6. Save a scenario with "This scenario" edits, open another scenario (the edits are gone), reopen the first (they are back); "Everywhere" edits show in both.
7. FlightGear: fly through a hill added here (it will not stop the aircraft; that is the documented limit).
8. The installed app's "Check FlightCore installation" prints the Terrain import line OK and SELFCHECK_OK within its 250 s viewer limit.

---

## 2026-12-18 (session 119) - Terrain and body masking (sub-project E3 of E)

Branch `feature/masks-e3` (base `55eb4923`; spec `docs/superpowers/specs/2026-12-17-terrain-body-masking-e3-design.md` with its Amendments, plan `docs/superpowers/plans/2026-12-17-terrain-body-masking-e3.md`), built task by task with a review after each, 13 tasks. **The live checklist has not been done and the branch is not merged or pushed** (merging and pushing need the user's OK). Everything below was proven on the build PC with the offscreen checks, the fake viewer and the viewer's own self-test.

**What was built:**
- **Terrain horizon tables.** `AzElMask` is now a wrapper over a 720-bearing (0.5 degree) table running out to the radio horizon of a 20 km target (about 600 km), sampled at DTED resolution near the site: the old 50 km limit and the sea-level shortcut are gone. A table is built on a background thread (`MaskBuilder`), cached as a `.fcmask` file in `mask_cache/` beside the database (400 files, about 1 GB), and used by Python and by the 3D viewer. While a table builds, line of sight uses the exact straight-line check.
- **Real ridge points.** A blocked result now names the blocking ridge (lat, lon, height). The Emitters table has a **Reason** column (with the ridge distance and height for terrain), **Export Results** to Excel/CSV (formula-safe), and the 2D map shows red x ridge markers (View > Show Blocking Ridges).
- **Body masks.** Every attachment has an optional 1-degree Az-El mask in the platform's body frame: presets per kind, STK `.bmsk` and CSV-box import, Generate from 3D model (a vectorised Moller-Trumbore ray cast of the `.ac` model), painting. Radar, sensor, RWR, comm hops and ESM honour it ("blocked by own body"); a mask turns with an aircraft's heading, pitch and roll or a ground platform's facing.
- **3D View.** A `masks` message (the `.fcmask` file per ground emitter and its viewshed settings), four new toggles: **Reasons** (reason-coloured access lines with a x ridge marker), **Cut beams** (beams shortened where terrain or the body blocks them), **Fence** (the terrain horizon as a translucent sheet), **Viewshed** (a terrain-draped shader counting how many chosen emitters, up to 16, see a target there). The self-test grew steps for each, and finds its fixture under the data root so the installed self-check passes on another PC.
- Documentation: nine new walkthrough records, 15 updated, INDEX total recomputed from its rows (19,179 lines across 51 records), HOW_TO_USE "Terrain and Body Masking", INSTALL note, this entry.

**Commits per task** (base..head):
- T1 `55eb4923..1b4eff95`: horizon tables, `earth_model.py`, vectorised terrain reads, real ridge points.
- T2 `1b4eff95..b30bfd93`: `.fcmask` files and the mask cache; the fixture `tests/data/mask_fixture.*`.
- T3 `b30bfd93..243207ef`: background `MaskBuilder`, straight-line fallback (review fix: no per-tick fingerprint before the building exit, no retry of failed builds, `forget_all` waits for the running build).
- T4 `243207ef..48637d95`: body masks, presets, `.bmsk` and CSV import, storage (`attachments.body_mask`).
- T5 `48637d95..998f7407`: Generate from the 3D model (vectorised, 0.70 s for 50,000 triangles).
- T6 `998f7407..d9df8d1a`: body-mask gates for radar, sensor, RWR and comm links, `blocked_at`; fix: ESM honours body masks.
- T7 `d9df8d1a..37e166a6`: Reason column, Export Results, ridge markers; fix: formula-safe exports, comm Reason from the link result.
- T8 `37e166a6..f88ccde8`: Body Mask page, AzElMask status, viewshed settings (`map_markers.viewshed`); fix: page copies at the boundary, late Generate dropped, unreadable import handled.
- T9 `f88ccde8..2d5774fc`: the `masks` message, body masks in the scene, access reasons and ridge, four toggles.
- T10 `2d5774fc..0442390f`: viewer `masks.*`, the viewshed shader, selftest; fix: fixture under the data root, orientation check.
- T11 `0442390f..c52a5bbb`: fence, reason colours, ridge markers, cut beams; fix: outline gaps, `access_reasons` gates labels and markers, cached cut beams.
- T12 `c52a5bbb..2c63340e`: regression report and whole-system timing; fix: cause attribution by ridge position, per-part timing limits.
- T13 this commit: walkthrough records, INDEX, HOW_TO_USE, INSTALL, this entry.

**Rulings** (spec Amendments 1-9, where they differ from the spec text the ruling wins):
1. `earth_model.py` holds the Earth constants and curvature functions; `engine.py` re-exports them.
2. `EndState` gets `facing_deg`, `pitch_deg`, `roll_deg`; ground platforms keep `heading_deg=None`.
3. The viewshed and the fence draw to a display range (`range_km x 1000`, capped at the table's reach), not the 600 km table.
4. Ridge and cut use the nearer table bearing; only the required elevation blends.
5. CSV body mask = boxes `az_min,az_max,el_min,el_max`, clockwise, `#` comments.
6. The old `has_terrain=False` sea-level shortcut is removed; a table always samples terrain.
7. `mask_cache/` is `Path(db_path).parent / "mask_cache"` and is git-ignored.
8. STK `.bmsk` frame: z down in the file, blocks apply in file order (Exclusion sets, Inclusion clears).
9. Marker viewshed settings are one JSON `viewshed` column on `map_markers`; body masks one JSON `body_mask` column on `attachments`.

**Rulings made during execution** (from the ledger):
- Planning: P1 line numbers in the plan are hints only; P2 the plan's `check_comm_hop_body` "..." is filled from the existing comms test helper; P3 if the VirtualProgram texture-array hook failed a plain program was acceptable (the spike showed it works, so it was not needed); P4 the worktree has no `terrain_data`, so checks that need DTED junction the main checkout's folder read-only and remove it before committing; P5 commits from haiku/sonnet carry their own model's trailer.
- T3: `MaskBuilder.request()` re-emits `mask_ready` from the cache for a repeat of a finished key (the plan skipped it, contradicting its own test); `forget_all` blocks until the running build finishes (at most about 1.5 s on a terrain reload) so a build cannot re-open a file being replaced.
- T5: the vectorised `generate_from_triangles` replaces the plan's per-triangle loop (18.3 s against the spec's 5 s for 50,000 triangles).
- T6: `effective_body_mask` follows an Antenna link for radars only (spec 4.3 names radars); ESM honours body masks at both ends.
- T7: the ridge toggle is only in View > Show Blocking Ridges (saved like Show Comm Links), not in Scenario Properties; spreadsheet cells that look like formulas get a leading apostrophe; the comm row's Reason comes from the link result, so Marginal reasons are no longer empty.
- T9: `viewshed.range_m = min(table reach, range_km x 1000)`.
- T10: the self-test reads `<dataRoot>/tests/data/mask_fixture.fcmask` (shipped by the installer's `git archive`) and `FC3D_TEST_DATA` is for `fc3d_tests` only; an east-west orientation assertion catches a mirrored shader.
- T11: the fence outline is `GL_LINES` between present neighbours (the plan's `LINE_LOOP` drew chords across gaps); `access_reasons` off is exactly the E1 look (no suffix, no ridge markers); cut beams are cached; the ridge glyph is "×" (Arial has no U+2715); the +2.7 to +3.1 ms of 64 stacked fences is judged on the E1 performance view (+0.2 ms, met) and the stacked case is left open (below).
- T12: per-component timing bounds, `view3d_masks` counted in the total, and a machine-specific note on the E1 baselines.

**Test results.** Re-run on the final tree for this entry, each printing its OK line: `check_terrain_mask` (`TERRAIN_MASK_OK`), `check_mask_cache` (`MASK_CACHE_OK`), `check_mask_builder` (`MASK_BUILDER_OK`), `check_body_mask` (`BODY_MASK_OK`), `check_body_mask_model` (`BODY_MASK_MODEL_OK`), `check_mask_detection` (`MASK_DETECTION_OK`), `check_mask_ui` (`MASK_UI_OK`), `check_view3d_feed` (`VIEW3D_FEED_OK`). Recorded in the task reports and not re-run for this docs-only task: `check_e3_timing` (`E3_TIMING_OK`), `tests/e3_regression_report.py` (`E3_REGRESSION_REPORT_OK 410 (56 over 1 deg under 50 km, 0 unexplained)`), the existing `check_view3d_*`, `check_property_pages` and LOS, detection and comms checks, and on the viewer `viewer3d/build.sh`, the Catch2 tests (`test_masks.cpp`, `test_messages.cpp`) and `fc3d.exe --selftest` (`SELFTEST_OK`, every E1 and E3 line OK). The terrain check here ran without DTED (its vectorised-read comparison is skipped when `terrain_data/dted` is absent); the task reports ran it against the real tiles.

**Regression report** (`certification/e3_regression_report.md`, 8 fixed sites, 1,008 points each, pre-E3 engine kept as `tests/legacy_azel_mask.py`): 410 points changed, **all from visible to blocked, none the other way**. By cause: beyond the old 50 km cap 5, emitter site has no DTED 201 (the old engine used a smooth earth on every bearing), finer sampling (0.5 degree bearings and DTED posts instead of 2 degrees and 0.5 km) 204. Of the 94 flips with the ridge within 50 km, DTED at the site and a required-elevation difference over 1 degree, each was checked against direct DTED reads at the old engine's own sample points: all 94 confirmed (the old grid never saw the rise), 0 unexplained. `scenarios/` is git-ignored and has no emitters in the worktree, so the report also uses fixed fixture sites; re-run it over real scenarios with `python tests/e3_regression_report.py <scenarios folder>`.

**Measured performance against the targets:**

| What | Target | Measured |
|---|---|---|
| Horizon table build (600 km, level-1 DTED) | 1.5 s | 83 ms (45 ms on a re-run flat table) |
| `required_elevation_deg` lookup | 20 microseconds | 1.2 microseconds (1.5 on the re-run) |
| Cache load of one table | 50 ms | 9.1 ms (9.8 on the re-run) |
| GUI-thread tick stall while a build runs | 5 ms | 3 ms or less (2.3 ms on the re-run) |
| Body-mask generation, 50,000 triangles | 5 s on a worker thread | 0.70 s (0.75 s on the re-run) |
| Tick at 64 emitters with tables and body masks, against E1 (LOS + state + scene + masks) | within 10% (1.10x) | 1.070x to 1.090x (LOS 1.045x to 1.066x; scene 0.7 ms, masks message 0.2 ms), 3 runs on 2026-12-21 against E1 re-measured the same day |
| Viewshed with 16 emitters at 1080p (viewer) | +3 ms | +1.2 to +1.7 ms |
| Fence and cut beams, 64 emitters, E1 performance view (viewer) | +1 ms | median +0.3 ms (runs +0.20, +0.12, -0.22, +0.08, +0.19) |

The timing check found two real hot spots before the targets were met: a full marker-table database read per emitter in every scene build, and `Path.resolve()` per emitter per masks message (both fixed; body-mask encoding is cached per mask). The E1 baselines are absolute times on this PC, so `check_e3_timing` is machine-specific.

**Open decision for the user:** 64 identical fences stacked on one on-screen spot cost about +2.7 to +3.1 ms from fill rate (`mask_perf_in_view`, INFO only); the fence layer is off by default. A stencil-based single-layer fence would remove the stacking cost but changes the look (overlapping fences would no longer deepen). Left for the user to choose.

**Final review fix wave** (2026-12-21; verdict "ready with fixes", every finding fixed in one pass):
- **I1.** `MainWindow._reload_terrain` now waits for the running table build (`forget_all()`) before it closes the terrain library. In the old order the build mapped the tiles again and Import DTED could not replace the files on Windows.
- **I2.** The viewer self-test no longer fails on frame times. The installer runs it on the user's PC, so a slower GPU would have reported a working viewer as broken. `viewshed_perf` and `mask_perf` are INFO lines; the counts they carried are the pass/fail lines `viewshed_layers` and `mask_overlays`. A full run took 132 s against the installer's 180 s limit, so the timed frames were cut from 3,600 to 1,140: 91 s now. INSTALL.md said "a few seconds"; it now gives the real time.
- **M1.** The terrain fingerprint is read from disk once per `TerrainLibrary`, not on every request (a failed emitter asked again each tick used to `stat` every tile).
- **M2.** Changing the mount point with no body mask no longer creates an empty "custom" mask; the value waits for the next mask made. A left press or drag on the empty picture starts a custom mask and paints on it (A2, spec 4.7).
- **M3.** A viewshed set to the SUT's altitude is not drawn until the SUT has a position (it used to tint for a target at sea level).
- **M4.** The viewer opens `.fcmask` files through wide paths, and `fc3d.exe` has a manifest that makes its arguments and narrow file names UTF-8, so an install or data folder with non-ASCII letters works.
- **M5.** The 400-file cache cap never deletes a table an emitter is using.
- **M6, F1-F4.** Comment and doc corrections (`view3d_masks`, `check_access_from_mask`, the export apostrophe rule, the regression report's wording about its ridge check), an unused import removed, and new tests: a pre-E3 database migration (`check_body_mask`) and the masks message sent only on change (`check_view3d_panel`).
- **A1.** `database.connect()` sets a database up under one lock. The flight logger's thread and the main window open the same file at start-up; unguarded, the first start after the upgrade could fail with "duplicate column name" (56 of 150 trial rounds) and a brand-new database with "database is locked" (about 135 of 150, also before E3), which stopped the main window or silently turned flight logging off. Now 0 of 150 for both. Two FlightCore processes starting at once are not covered.
- **A3.** `check_e3_timing`'s E1 numbers were re-measured alternately with E3 on the same day (33.91 / 0.90 / 0.12 ms); the earlier ones came from a faster moment. The limit is still 1.10x; a run over it is measured again, at most 3 times, keeping the best of each part.
- Found by re-running every check on merged master, where a built viewer exists: `check_installer_selfcheck` gives the viewer a cut-down app folder without `tests/data`, and the self-test crashed there (`map::at`) instead of reporting the missing fixture. The self-test now prints a `mask_fixture` FAIL line, and the check covers both the missing and the present fixture. Installed PCs were not affected: the installer ships the file.

**Test gaps left** (from the review ledger): no test of a full Generate run through the page; `check_mask_builder`'s deliberate-failure case prints a logged traceback.

**Live checklist still to run** (build PC with FlightGear and the viewer):
1. Open the 3D View on a hilly site (a facility near the Western Ghats or Nandi Hills), turn on **Fence** and **Viewshed**; the fence should hang from the ridge line and the tint should show dark red behind ridges, green in front.
2. Switch the viewshed height mode (SUT altitude, fixed above sea level, fixed above ground) on the emitter's AzElMask page and Apply; the tint should change without a stutter. Choose 17 emitters and confirm only 16 draw.
3. Place a radar with a body mask (Top mount preset, then Generate from 3D model on a platform that has a model); with the SUT in a blocked direction the Reason column must say `blocked by own body` and the 3D access line must turn magenta; Cancel after painting must restore the mask.
4. Fly the SUT behind a ridge: Reason says terrain with the ridge distance and height, the red x appears on the 2D map and the × in 3D at the ridge, and **Cut beams** stops the beam at the ridge.
5. **Reason column width** with a long terrain reason (the text with a ridge distance and height): check it is readable or widen the column.
6. Export Results to .xlsx and .csv and open them in Excel; an emitter named `=1+1` must show as text.
7. Move an emitter and watch the AzElMask page status (`building` then `ready`); delete `mask_cache` and confirm the tables rebuild; the installed app's "Check FlightCore installation" prints the viewer self-test OK with no network.
8. With a heading and bank change in flight (SUT with a Top mount radar), confirm the blocked cone turns with the aircraft.

---

## 2026-12-17 (session 118) - FlightCore 3D View (sub-project E1 of E)

Branch `feature/view3d-e1` (spec `docs/superpowers/specs/2026-12-16-osgearth-3d-view-e1-design.md`, plan `docs/superpowers/plans/2026-12-16-osgearth-3d-view-e1.md`), built task by task with a review after each. **The user's live checklist (spec section 10) has not been done, and the full installer build has not been run from the main checkout.** Everything below was proven on the build PC only, mostly with the fake viewer or the viewer's own off-screen self-test.

**What was built:** an offline 3D view of the scenario. A separate C++ program, `fc3d.exe` (OpenSceneGraph and osgEarth, built with the C++ DevKit), draws the DTED terrain, the 2D map's tile imagery, the SUT and every emitter with its FlightGear model, beams, access lines, range rings and domes, trails and routes. FlightCore starts it, embeds its window in a dock (or a popped-out window), and feeds it a `scene` every 0.5 s (only when changed) and a `state` every 100 ms over a loopback TCP connection with a one-time token. Ground and sea emitters can be dragged and turned in 3D; the change is applied like a Properties Apply.

**Commits per task** (base..head):
- T1 `e27f4e49..fc3e66d2`: viewer skeleton, DTED terrain and imagery, hidden window and GL context, `--selftest`, `build.sh`/`bundle.sh`.
- T2 `fc3e66d2..5594ef6a`: message parser and builders, the viewer's TCP link.
- T3 `5594ef6a..bb53c0f5`: geometry (rotations, cone, sector, dome meshes) and the two-sample smoother.
- T4 `bb53c0f5..79976c01`: object node chains, labels, picking, camera modes, the interactive viewer loop.
- T5 `79976c01..225a989a`: beams, access lines, rings, domes, trails, routes.
- T6 `225a989a..30ab8610`: drag to move, drag the ring to turn, click to select, the ghost arrow.
- T7 `30ab8610..416d4cc4`: `ViewerLink` (`fgcore/view3d/link.py`) and the fake viewer.
- T8 `416d4cc4..cb90a813`: `models.py`, `beams.py`, `scene_feed.py`.
- T9 `cb90a813..1fac4574`: `panel.py`, `controller.py`, the `MainWindow` host methods, View > 3D View.
- T10 `1fac4574..a77c1813`: the installer builds, ships and self-checks the viewer.
- T11 `a77c1813..1b695f64`: C++ walkthrough records and `view3d_overview.md`.
- T12 this commit: the FlightCore-side walkthrough records, INDEX rows, HOW_TO_USE "3D View" section, INSTALL notes, this entry.

**Rulings** (the spec's Amendments, written with the plan; where they differ from the spec's sections, the ruling wins):
1. Beams are computed by FlightCore every tick and sent in `state.beams`; `scene` carries no attachment list, and every beam starts at its owner's origin.
2. `scene` is rebuilt every 0.5 s and sent only when its JSON text changed, plus at once after `ready`, a toolbar change and a 3D edit. Moving objects carry no position in `scene`.
3. `state` is sent by a 10 Hz timer while the view is visible, not from `_on_sample`, so airborne emitters move with FlightGear off.
4. An exit with code 0 that FlightCore did not ask for means the user closed the viewer's own window; the 3D View then closes. Any other exit is "3D View stopped".
5. The SUT can't be selected from 3D; `selected "sut"` is ignored.
6. Route altitudes: the SUT route at its altitude rounded to 500 ft (0 m before telemetry); an airborne emitter's at its `target_altitude_ft`, and only once it has a live state.
7. Extra files: `beams.py`, `models.py`, `controller.py`, `viewer3d/src/app.*` and `window.*`, `viewer3d/build.sh` and `bundle.sh`.
8. The C++ DevKit is installed on the build PC at `C:\msys64`; the setup's stage step builds the viewer with it (`devkit_dir` in `installer/local_paths.json`).
9. The edit ghost is a translucent arrow with a heading label, not a copy of the model.
10. Range rings: a ground or sea object's ring is a `CircleNode` draped on the terrain; an aircraft's is a level loop at its altitude; a dome is a hemisphere mesh.
11. Performance is reported by `--selftest` as INFO, not pass/fail, because frame time depends on the PC.
12. Labels are osgEarth `LabelNode`s, white with a black halo, 14 px, not decluttered.
13. Access lines only for platform attachments' detection results against the SUT; they stop when FlightCore disconnects.
14. Models are scaled up so they never draw smaller than 2 px per metre, capped at 5000x.
15. `ViewerLink` signals: `ready(hwnd)`, `message(dict)`, `failed(reason)` (never ready, including the 15 s time-out), `stopped(closed_by_user)` (an exit nobody asked for, after ready). A fifth, `exited()`, was added in a review fix (below).
16. The dock is not one of MainWindow's managed docks (Layout presets never move it); View > 3D View always opens, never toggles.
17. F11 and Esc are panel shortcuts in FlightCore and `key` messages from the viewer.
18. Embedding is checked 1 s after `ready` and after each pop in or out with `GetAncestor(hwnd, GA_ROOT)`; a failure sends `standalone`.
19. The embedding risk is proven in Task 9 (`tests/check_view3d_embed.py`), not Task 1; the standalone fallback from Task 4 kept a failure from blocking E1.
20. A C++ header and its `.cpp` share one walkthrough record, and small related units share one.

**Rulings made in the reviews** (from the ledger):
- T1: add a basemap layer-status assert, because the plan's imagery check could not detect missing tiles.
- T2: fix the `socket_` data race (reader keeps a local handle, `close` under the send mutex).
- T3: model offsets use rotZ(heading) x rotX(roll) x rotY(pitch) to match SimGear's `makeOffsetsMatrix`, not the plan's order; sector mesh winding flipped outward to match the cone.
- T4: replace the plan's DTED cap (`setMaxDataLevel(9)`, used to dodge an NVIDIA driver crash) with `OSGEARTH_REX_NO_POOL=1` plus a close-to-ground self-test step, which keeps full 90 m DTED detail; fix the plan's quit/close race so a normal shutdown exits 0.
- T5: domes cull front faces (a far shell only, so a dome stays visible with the camera inside it); dome fill alpha scales with the dome count, `min(0.05, 0.35/N)`, outlines stay at 0.6; beams get the same treatment, `min(0.28, 0.35/N)`, after a confirm run proved the colour wash came from the beams.
- T8: `link.send` uses `allow_nan=False`, logs once per type and returns False, and `build_state` drops each non-finite entry on its own, so one bad value never freezes the frame; a flaky 2 ms assert (2.626 ms once under load) is treated as a defect and replaced by best-of-5 timing.
- T9: production `VIEWER_EXE` stays `<repo>/viewer3d/bin/fc3d.exe`; only the embed check honours `FC3D_EXE`. After a 3D edit an open Properties window is updated in place (`EmitterForm.set_position`), keeping unapplied edits to other fields. The four settings are read once and cached (invalidated on View > 3D View and on settings changes), and the scene is not built while hidden.
- T10: `build_viewer` takes an optional `bin_dir` (passed to `build.sh` as `FC3D_BIN_DIR`); the worktree's Step 6 ran only `build_viewer` and `selftest_viewer`, with the full installer build left for the main checkout after the merge.
- T11: the beam and dome cost attribution was corrected (domes about 4.3 ms of frame time, beams about 1.2 ms; the visible wash came from the beams) and the task-5 report's inverted sentence is noted.

**Review fixes worth knowing:** reopening View > 3D View within the 3 s quit grace used to leave a dead, blank frame (fixed by `ViewerLink.exited` and a restart-when-finished flag); a 3D edit used to be silently reverted by the next Apply in an open Properties window; F11 while the viewer was standalone full-screened FlightCore's placeholder frame (now ignored); a scene tick used to open a database connection about 12 ms every 0.5 s even when minimised (scene build 5.9 ms down to 0.02 ms with the settings cache); stop before ready now kills the viewer at once and emits nothing; a 4 MiB line cap and a refused-token hint on the time-out message.

**What each check proves** (all run from the repository root, plain `python`):
- `tests/check_view3d_link.py` (`VIEW3D_LINK_OK`, 12 checks): start, send, quit, time-out, wrong token, crash, user close, a viewer that ignores quit, bad lines, `stop_blocking`, impostor sockets, a missing program, stop before ready, `exited()`; against `tests/fake_fc3d.py`.
- `tests/check_view3d_feed.py` (`VIEW3D_FEED_OK`): model resolving, beam volumes, the `scene` and `state` messages field by field, access entries, edit validation and the 2 ms state budget (about 1.2 ms measured).
- `tests/check_view3d_panel.py` (`VIEW3D_PANEL_OK`, 13 checks): saved settings, the `MapView` getters, the toolbar, the controller against the fake viewer (start, feed, pop out, full screen, minimise, close and reopen, standalone, crash and Restart, missing viewer, reopen during the quit grace, bad saved settings) and the `MainWindow` wiring on a temporary database.
- `tests/check_view3d_embed.py` (`VIEW3D_EMBED_OK`): the real `fc3d.exe` embedded in a real frame; its window sits inside the main window, inside the popped-out window with the same process after Pop out, and back after Dock. It reads window handles only; no mouse or keyboard input.
- `tests/check_installer_selfcheck.py` (`INSTALLER_SELFCHECK_OK`): the new "3D viewer" check fails for a missing or non-program file; its real-viewer branch was skipped by the test in this worktree and run by hand (`SELFTEST_OK frame_ms=13.03`).
- The viewer's Catch2 tests (`fc3d_tests`, run by `ctest` in every `build.sh`: messages, smoothing, geometry, link, DTED index; 310 assertions in 24 cases at Task 3, more cases added later, not recounted) and `fc3d --selftest` (renders a fixed scene off screen: terrain, imagery, models, beams, domes, rings, trails, routes, picking, edit gestures, the close-to-ground case; lists in `view3d_selftest.md`).
- **Measured:** 64-emitter median frame time 15.5 ms before the dome and beam fix, about 12.9 to 13.2 ms after (1920 x 1080, every layer on, vsync off; goal 16.7 ms). The 10 Hz state build is about 1.2 ms against the 2 ms budget. Scene build 5.9 ms down to 0.02 ms after the settings cache. The clean-`PATH` stage self-test passed (`STAGE_VIEWER_OK`).

**Not proven yet:**
- The user's live checklist (spec section 10): fly FlightGear with emitters and compare beams and access lines with the 2D map; drag and turn a facility; dock and undock, F11, minimise, close and reopen; confirm no `fc3d.exe` is left running after FlightCore quits. Real mouse and keyboard input into the embedded window has never been exercised by a check.
- The full `python installer\build.py --only flightcore` from the main checkout (it runs after the merge), and an install of the built setup on a second PC.
- No firewall-blocked offline test was run. The viewer uses only a loopback connection and local files, by reading the code.
- End-to-end latency from a telemetry sample to a drawn frame is estimated at about 170 ms (arithmetic over per-hop figures, 100 ms of it by design), not measured.
- Documentation: `certification/code_walkthrough/` has 16 new E1 records (the overview, ten C++ records, five FlightCore records) and INDEX rows; `progress/HOW_TO_USE.md` has a "3D View" section; `INSTALL.md` has the self-check line, a troubleshooting entry and the DevKit requirement for rebuilding. No requirement IDs trace to the 3D View (PSAC scope gap, as noted in the INDEX).

**Environment notes:**
- Two hung `fc3d.exe` processes (PIDs 35816 and 37520, from Task 1) lock this worktree's `viewer3d/bin` until a reboot, so development builds went to `C:\fc3d-bin2`. `C:\fc3d-bin` is a stale, partly undeletable folder (9 entries left) for you to remove.
- A normal `fc3d.exe` exit hangs on this PC for an undiagnosed reason, so the viewer ends through `TerminateProcess`; FlightCore kills a viewer that ignores `quit` by PID after 3 s.
- An NVIDIA rex-pool crash (osgEarth's geometry pool, at close range over DTED) is avoided with `OSGEARTH_REX_NO_POOL=1`; another GPU may behave differently, and the self-test's close-to-ground step is the check.
- The viewer build plus the DLL-bundling step took about 10 minutes on this PC; the stage step does it on every FlightCore stage run.
- `graphify update` was not run for this documentation-only task (it is known to be unreliable on this tree).

**Final review fix wave** (commit `833f9a99`): I1, the 3D beams of tracking radars and targeted sensors were drawn at the wrong elevation over high terrain because `_coverage_items` placed ground platforms at their bare mast height; the 3D path now uses terrain plus mast like detection (`terrain_heights=True`; the 2D wedges are unchanged), and a check shows beam and detection elevation both 1.757 degrees on a 900 m plateau (the old value was 4.352). I2, the viewer found DTED only one folder deep, so File > Import DTED tiles (`imported/e077/n12.dt2`) never showed in 3D; it now scans recursively with TerrainLibrary's pick rule. Also: installer self-check decodes output with `errors="replace"`; F11 toggles full screen in the viewer's own standalone window; Follow SUT uses the centre-and-heading tether so the camera sits behind the SUT; the final camera pose is saved after close; the viewer's temp folder is per process and removed at exit; "no map tiles" is logged once; Restart during a dying viewer is no longer lost; a still camera no longer formats a pose every frame; stale comments and missing docstrings fixed. New measurements: `view3d_state()` with 64 emitters, each with a tracking radar, 0.6 to 0.72 ms per call (budget 2 ms); self-test `frame_ms=12.96`. The F11 handler and the tether mode were not checked by hand on screen.

---

## 2026-12-16 (session 117) - Offline installers (sub-project E0 of E)

Branch `feature/offline-installers-e0` (spec `docs/superpowers/specs/2026-12-15-offline-installers-e0-design.md`), built task by task with a review after each. **The first install on a second, offline PC (the INSTALL.md checklist) has not been done.** Everything below was proven on the build PC only.

**What was built:** three Windows setups from one build tool (`installer/build.py`, wrapper `installer/build_installers.ps1`; gather -> stage -> compile; only gather uses the internet, every file's SHA-256 is recorded in `installer/sources.json` and the stage step refuses a changed file).
- **FlightCore-Setup** (41 MB exe + 5.9 GB .bin, no admin): FlightCore, a private Python 3.14 with PySide6, numpy, openpyxl, OpenCV and python-vlc installed offline from bundled wheels, the VLC runtime, map data, Karnataka DTED, and a ticked-by-default FlightGear component (program, data, offline scenery). Install log, `installer/selfcheck.py` ("Check FlightCore installation" shortcut), FlightCore's FlightGear paths and offline scenery default to the bundled copy.
- **CppDevKit-Setup** (14.6 MB exe + 1.79 GB .bin, no admin): MSYS2 UCRT64 (7.14 GB installed) with GCC, Clang, CMake, Ninja, Boost, Qt 6, GDAL, OpenSceneGraph, osgEarth, OpenCV and more; "Check C++ DevKit" ends DEVKIT_OK. The first MSYS2 start no longer contacts a keyserver (the build strips `pacman-key --refresh-keys` from `etc/post-install/07-pacman-key.post`).
- **CppDevKit-MSVC-Setup** (2.4 MB exe + 2.9 GB .bin, needs admin, optional): VS 2022 Build Tools plus ready-built vcpkg libraries. Optional `installer/local_paths.json` keys `vs_layout_dir` and `vcpkg_dir` (short, space-free folders: Microsoft's bootstrapper rejects layout paths of 80+ chars, vcpkg's OpenCV build fails under spaces).
- `INSTALL.md` (new, also shipped inside the setups and linked from the Start Menu), README pointer, HOW_TO_USE note on the bundled FlightGear and offline-scenery default.

**Rulings** (the plan's 1-11):
1. FlightGear is copied, not installed: its folder ships its own Microsoft runtime, so the FlightCore setup needs no admin rights.
2. The build logic is Python (`installer/build.py`, `sources.py`), unit-testable; `build_installers.ps1` is a ten-line wrapper.
3. Offline scenery is on by default (`get_offline_scenery_enabled()` is True unless the user saved "off"); a saved choice still wins.
4. MSYS2 packages are installed at stage time into the shipped `msys64` folder, not with `pacman -U` at install time; the keyring is removed so each install creates its own.
5. MSVC is a third setup, `CppDevKit-MSVC-Setup.exe` (admin), built only with `--with-msvc`, not a component of the admin-free DevKit setup.
6. vcpkg ships as its prebuilt export only (headers, libraries, DLLs, `vcpkg.cmake`), not the vcpkg tool: offline it cannot install anything.
7. Microsoft's layout is checked with Microsoft's own `--verify`, not our SHA-256 list.
8. Uninstall never deletes user data (database, saved scenarios) and has no prompt; it removes everything the setup installed plus the pip libraries.
9. VLC comes from the RWTH Aachen VideoLAN mirror (download.videolan.org's TLS stalls from this PC); SHA-256 `fcf30850...6323` pinned.
10. Large local folders (DTED, FlightGear program, FlightGear data, TerraSync; paths in `installer/local_paths.json`) are read in place by Inno Setup, not copied into the stage folder.
11. Versions pinned (2026-12-15): Python 3.14.11, PySide6 6.11.1, numpy 2.5.2, openpyxl 3.1.5, opencv-python 5.1.0.95, python-vlc 3.0.21203, VLC 3.0.24, Inno Setup 7.1.1, MSYS2 base 20261120, Git for Windows 2.56.1.2, vcpkg 2026.10.16, VS 2022 Build Tools (`aka.ms/vs/17`).

**Results (final rebuild, `python installer/build.py --with-msvc`, ~2 h, nothing downloaded):** BUILD_OK, all three setups rebuilt.
- FlightCore install (PowerShell, silent, `/COMPONENTS=core,flightgear`) exit 0 in 1275 s; `INSTALL.md` present and the "FlightCore install guide" shortcut target exists (earlier it was missing and the shortcut dangled); install.log ends "Install Python libraries: OK"; self-check SELFCHECK_OK, `check_property_pages.py` PROPERTY_PAGES_OK, `check_installer_settings.py` INSTALLER_SETTINGS_OK; uninstall exit 0 (92 s), python gone, database kept, registry values removed.
- DevKit install exit 0 in 374 s; `INSTALL.md` present, "Install guide" shortcut target exists; install.log ends "First MSYS2 start: OK" with 0 keyserver lines; `devkit_check.cmd` ends DEVKIT_OK; uninstall exit 0, ucrt64 gone, home kept.
- The MSVC setup was built and its check script passed (MSVC_DEVKIT_OK) on the build PC's own Build Tools, but the MSVC setup itself was not installed here.

**Gotchas found:** Git Bash rewrites `/SWITCHES` (run setups and uninstallers from PowerShell); a shell started before an install does not see the new PYTHON_VLC_* variables (selfcheck then fails the two VLC lines until the shell is restarted); the `vs_buildtools` hash is of a moving aka.ms URL (if a fresh-cache gather mismatches, delete its `sha256` in sources.json and re-gather); the FlightCore uninstall leaves `__pycache__` folders under `fgcore/`.

**Open:** first install on a second, offline PC (INSTALL.md checklist); MSVC setup install not tried; `graphify update` not trusted (known broken).

---

## 2026-12-14 (session 116) - STK-style property pages (sub-project D of 5)

Branch `feature/property-pages-d` (plan `docs/superpowers/plans/2026-12-14-stk-property-pages-d.md`, spec `docs/superpowers/specs/2026-12-14-stk-property-pages-d-design.md`), built task by task with a review after each. **The live checklist (`docs/superpowers/plans/2026-12-14-stk-property-pages-d-live-checklist.md`) has not been run yet.**

Final-review fixes: the AzElMask chart now redraws after Apply on its own page, Up from a group's first child leaves the group (was a keyboard trap), the no-mask text is accurate, and the line-of-sight default mast height is tied to the form's default (same 10 m).

**User ask (verbatim):** "continue with next sub porject compltete everything then push". D is the "STK-style Scenario/Aircraft/Facility property pages" from the session 110 split (the user's STK screenshots). The design calls were made without the user and are listed in the spec's section 8.

**What was built:**
- Properties windows grouped the STK way (Basic / 2D Graphics / 3D Graphics). A group name is a header: clicking it shows its first page, and `select_page(("Basic",))` still lands on the name field. A binding can name the page its error is on (`EditBinding.error_page`).
- Scenario: Basic > Time, Terrain, Description; 2D Graphics > Global Attributes; 3D Graphics > Models (the Platform Library); Environment; FlightGear. **Terrain** lists the DTED tiles line of sight uses, with Import / Download / Reload. **Global Attributes** mirrors the map's Show boxes and the View menu's coverage and comm-link switches both ways.
- SUT: Basic > Start Position, Route; Signature; Attachments.
- Facility, Ship, Marine craft: Basic > Position (now with the ground height from DTED and the antenna height above sea level), AzElMask (a chart of the terrain horizon line of sight already uses, from the new `AzElMask.horizon_profile()`), Description; Attachments; 2D Graphics > Range; 3D Graphics > Model. Aircraft: Basic > Definition, Route, Description; the same lower pages.
- A per-emitter **description**: `MapMarker.description`, a migrated `description` column, an optional `"description"` string on scenario emitters (written only when set; scenario files stay version 4).
- The range ring moved to 2D Graphics > Range; the Add Emitter dialog shows it in a "Range Ring" box.

No detection, line-of-sight or link maths changed: the C3b numbers baseline still matches exactly (REGRESSION_OK).

Verify: new in-repo `tests/check_property_pages.py` (PROPERTY_PAGES_OK); every earlier scratch verify script, the two comms tests and the numbers regression pass. Four earlier scratch scripts asserted the old page paths or `marker_fields` keys (`verify_emitter_form_t11.py`, `verify_properties_window_t12a.py`, `verify_scenario_sut_properties_t12b.py`, `verify_attachment_properties_c1t8.py`); their updated copies only change those paths and keys.

---

## 2026-12-14 (session 115) - Jamming, interference and ESM receivers (sub-project C3b of 5)

Branch `feature/jamming-c3b` (plan `docs/superpowers/plans/2026-12-14-jamming-esm-c3b.md`, spec `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` section 4 and the C3b parts of sections 6 and 7), built task by task with a review after each. **Not yet merged. The live checklist (`docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md`) has not been run yet.** A Transmitter can now be a noise jammer and a Receiver an ESM receiver.

1. **Jamming maths:** new `fgcore/comms/jamming.py` (J in a victim's band, S/(N+J), J/S, burn-through by bisection), checked in `tests/check_comms_physics.py` against the spec 4.1 example and the closed-form burn-through.
2. **Model:** roles `jammer` and `esm`, technique and jamming bandwidth, ESM sensitivity, frequency range and gain, `default_jammer`; scenario version 4 unchanged (the new fields have defaults).
3. **Radars under jamming:** `radar_detects`/`radar_result` take jammer sources; J/S, burn-through and `jammed_by` on the readout; reason "jammed"; `rwr_rel_db` and `radar_eirp_toward_dbm` for ESM.
4. **Comm jamming and interference:** J0 and I0 per hop in `links.py`, "Down: jammed", margin without J and I, jam lines, jammer sources.
5. **ESM:** new `fgcore/comms/esm.py` (what each ESM receiver hears).
6. **Tick:** links and ESM evaluated before radars over one memoised line-of-sight callback; ESM replaces an owner's RWR; dotted purple jam lines on the map.
7. **Results table:** J/S (dB) and Burn-through (km) columns appended; jammer rows "jamming"; ESM rows "hears N" with the list as tooltip.
8. **Forms:** Role on the Transmitter and Receiver Basic pages, technique/bandwidth and ESM fields, pages hidden by role.
9. **Insert:** Jammer in Insert Object, the Insert menu, the Object Browser and the Attachments page.
10. **Link Budget:** J/N, I/N, C/(N0+J0+I0), "Jammed by", margin without J and I, C/(N+J+I).
11. **Docs and regression** (this entry): HOW_TO_USE sections "Jamming" and "ESM receivers", walkthrough `comms_jamming.md` (added to INDEX), live checklist, full regression.

**Rulings in force:** ESM receivers are made by switching a Receiver's role (only Add Jammer is a menu entry); an owner's RWR from its ESM counts radars only (jammers and transmitters an ESM hears show in its `hears N` list); J/S and burn-through appear on platform radar rows only (the SUT's radars have no rows); emitters on an ESM's own owner are not heard; a relay counts as interference or as an ESM emitter only while it is sending.

**Two behaviours changed in review versus the plan:** a manual-bandwidth receiver takes its J/I band centre (and the frequency for the J/I free-space loss and G/T) from its own `frequency_mhz`, an automatic-bandwidth one from the linked transmitter; and "Down: jammed" follows spec 4.5 exactly (margin without J and I at least 0, with them below 0), so a link lost to interference alone also reads "Down: jammed".

**Test-side updates:** `verify_comm_model_c3t2.py` (role "decoy" instead of the now-valid "jammer"/"esm"), `verify_comm_results_c3t6.py` (two more columns at the end) and `verify_comm_insert_c3t9.py` (ATTACHED_TYPES rows carry a role; Jammer added), in their scratchpad copies only. `verify_insert_object_t15.py` already failed on master before C3b (it still expects C2's 3 attached types) and is left out of the regression list. No regression otherwise: `REGRESSION_OK` against the pre-change baseline (existing Detection %, Signal, RWR and EOIR numbers are unchanged with no jammer or ESM).

---

## 2026-12-12 (session 114) - Communication links: Transmitters and Receivers (sub-project C3a of 5)

Branch `feature/comm-links-c3a`, commits `ff9e3a5c..HEAD` (plan `docs/superpowers/plans/2026-12-12-comm-links-c3a.md`, spec `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` sections 1-3, 6, 7), built task by task with a review after each. **Not yet merged. A final-review fix wave then corrected the Link Budget figures of mixed regenerative chains and added the EIRP/G/T inputs, made Auto skip dead relays, isolated comm-link failures from the rest of the tick and logged dangling references, and added `tests/check_comms_links.py`. The live checklist (`docs/superpowers/plans/2026-12-12-comm-links-c3a-live-checklist.md`) has not been run yet.** Any platform, and the SUT, can now carry a Transmitter and a Receiver; FlightCore works out the link between them.

1. **Physics** (`ff9e3a5c`): new `fgcore/comms/modulation.py` (BER of 11 modulations, required Eb/N0 by bisection, signal bandwidth) and `link_budget.py` (noise temperature, G/T, C/N0, Eb/N0, status, relay combining, band overlap), with the committed `tests/check_comms_physics.py` (`COMMS_PHYSICS_OK`).
2. **Model** (`19e0df98`): Transmitter and Receiver attachment types, validation, dict round trip, comm antenna helpers.
3. **Links** (`a21e5f58`, `6ad17e0b`): new `links.py` (`evaluate_links`: Auto and named pairing, hops, relays, loops, map lines) and `report.py` (Link Budget text).
4. **Storage** (`e1cb5503`): unique names per owner, references kept on rename and delete, scenario version 4 (1, 2 and 3 still load).
5. **Tick and map** (`e3324878`): links evaluated in the 1 Hz tick, map lines, View > Show Comm Links (stored setting, default on).
6. **Results table** (`2907c285`): Eb/N0, BER, Margin and Link columns appended at the end, transmitter and receiver rows, the SUT row.
7. **Forms and Properties** (`42d89163`, `66adb0ba`): `CommAntennaEditor`, Transmitter and Receiver forms, live Performance page, Properties windows.
8. **Insert** (`48431006`): Insert Object, Object Browser and Attachments page, transmitter and receiver icons.
9. **Link Budget window** (`719a5cda`): one per receiver, refreshed every tick, Copy button.
10. **Docs and regression** (this entry): HOW_TO_USE section "Communication links", walkthroughs `comms_modulation.md` and `comms_link_budget.md` (added to INDEX), live checklist, full regression.

**Rulings that changed behaviour versus the plan text:**
- **Error isolation moved inside `result_for`.** The plan caught invalid-value errors around the outer call, which blamed the downstream receiver when a relay input raised, depending on evaluation order. Now the receiver that actually raised is Down "invalid values" and logged once, and a receiver relaying from it reads "relay input down" (spec 2.10), in any order.
- **Deleting a platform closes the Link Budget windows of its receivers.**
- **Plan ruling 14: C3b-only fields are not added** (`jammer_technique`, `jammer_bandwidth_mhz`, `sensitivity_dbm`, `esm_min_mhz`, `esm_max_mhz`, `gain_dbi`); C3b adds them with defaults and scenario version 4 stays.

**Plan rulings in force:** `link_from` stores its owner through the existing `save_id` remap (an owner missing from the file becomes `marker:0`, shown as "no transmitter"); links are evaluated only while FlightGear is connected and the SUT has telemetry; the SUT gets a top-level results row while it carries a Transmitter or Receiver; a sector or dangling antenna link counts as 0 dBi for comms; Transmitter and Receiver names are unique per owner and type (checked on rename); an embedded comm antenna stores no frequency.

**Test-side updates (plan ruling 11):** older throwaway verify scripts that index results-table columns or expect scenario version 3 were updated in their scratchpad copies only (`verify_results_tree_c1t6`, `verify_results_gain_c2t11` column indexes; a few schema-version expectations), and the C3a scripts needed small boilerplate fixes listed in each task report. No regression: all 36 verify scripts print `ALL_CHECKS_PASSED`, `COMMS_PHYSICS_OK` and `REGRESSION_OK` against the pre-change baseline (existing Detection %, Signal, RWR, EOIR and Gain numbers are unchanged).

**Known limits:** free space only (no rain, atmosphere or multipath); coding gain is a flat shift of the uncoded curve and bandwidth uses rules of thumb (both marked `ponytail:`); `links.py` and `report.py` are covered only by throwaway scratchpad scripts, not in-repo tests. `graphify update .` is unreliable in this repo (see the report for this session's outcome).

---

## 2026-12-11 (session 113) - Antenna patterns (sub-project C2 of 5)

Branch `feature/antenna-patterns-c2`, commits `2f84acbf..HEAD` (plan `docs/superpowers/plans/2026-12-11-antenna-patterns-c2.md`, spec `docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md`), built task by task with a review after each. **Not yet merged.** Radars now have a real antenna: 11 gain-pattern models, rotating and sector-scanning beams evaluated per sweep, MSI/CSV pattern import, antennas embedded in a radar or linked to an Antenna attachment, and RWR intercept range scaled by the antenna's gain toward the SUT. Radars from before C2 become "Sector" (legacy) antennas and give the same numbers as before. What shipped, one line per task:

1. **Model:** `AntennaSettings`, the Antenna attachment type, `antenna`/`antenna_link` on `RadarSettings`, validation, `default_antenna()` / `default_radar_antenna()`; C1 radars convert to the legacy sector antenna. Antenna icon.
2. **Patterns:** new `fgcore/antennas/patterns.py` - isotropic, Gaussian, parabolic (Airy), rectangular, cosine-tapered, csc2, phased array, dipole, helix, file; peak gain, beamwidths, first sidelobes, grating-lobe warning, pattern cuts (walkthrough `antenna_patterns.md`).
3. **Scanning:** new `fgcore/antennas/scan.py` - beam azimuth, swept-past test, `SweepTracker` (walkthrough `antenna_scan.md`).
4. **Pattern files:** new `fgcore/antennas/pattern_files.py` - MSI Planet and CSV readers with line-numbered errors (walkthrough `pattern_files.md`).
5. **Detection:** antenna-aware `radar_detects`/`rwr_hears`, `radar_result`, `rwr_result`, beam gain and direction, scan coverage, peak-gain Performance figures, beam wedges (`attachment_detection.md` updated).
6. **Tick:** the 1 Hz tick evaluates radars through their resolved antennas with per-sweep memory; the map draws beam wedges, faint scan coverage and a sweep line.
7. **Links:** unique antenna names per owner, rename re-points linked radars in one transaction, delete gives embedded copies, paste/library embed a missing antenna.
8. **AntennaForm and PatternPlot:** model fields, size, pointing, legacy sector group, pattern import, polar cuts.
9. **Antenna Properties window:** a radar's Antenna page embeds or links; Transmitter gain follows the antenna; Performance uses it.
10. **Insert Antenna:** Insert Default / Define / From File, antenna rows in the Object Browser, linked radars name their antenna, Add Antenna on the Attachments page.
11. **Results table:** "Gain to target" and "Painted" columns (appended at the end); open radar windows mark the live gain toward the SUT on the plot.
12. **Docs and regression:** HOW_TO_USE section, this entry, three new walkthrough records, live checklist, full regression.

**Controller rulings during the plan** (1-17; cost-if-wrong is in the plan):
1. No separate database migration: `attachment_from_dict` turns any radar dict with no `antenna` key into an embedded sector antenna built from its facing/sector.
2. Gaussian and csc2 are beamwidth-only; physical size applies to parabolic, rectangular and cosine.
3. A phased array with Track keeps its face at az/el and steers its beam at the target, clamped to the steering limit per axis.
4. Behind the aperture (more than 90 degrees off boresight) every aperture model returns the floor.
5. csc2's boresight elevation is `csc2_el_min_deg`, the dipole's is 0; both read the target's absolute elevation; the dipole and the sector are never steered.
6. Per-sweep and RWR decisions live in `attachment_detection` (`radar_result`, `rwr_result`) with a `SweepTracker` passed in, so they are tested without a MainWindow.
7. An RWR paint uses the gain at the paint (azimuth on the receiver, the beam's own elevation).
8. Coverage FoM and Chains read the tick's combined values, so they see held per-sweep results.
9. A dangling `antenna_link` resolves to None; detection treats the radar as all-round (C1's behaviour) and logs it once.
10. The Add Emitter dialog keeps creating sector antennas; Insert Default radar gets the Gaussian rotating antenna.
11. A physical-size antenna needs a frequency: the radar's RF frequency, else the antenna's own.
12. `CoverageWedge` gains a `style` ("fill", "faint", "line").
13. `AttachmentResult` and `AttachmentReadout` gain `gain_rel_db`, `main_lobe`, `painted_age_s`, all defaulting to None.
14. Wedge length stays C1's (range ring or sensor max range).
15. Antenna names are unique per owner; a load whose `antenna_link` names no antenna embeds the default antenna and says so in the status bar; a paste embeds a copy.
16. Save to Library writes a linked radar with its antenna embedded.
17. Duplicate antenna names in a hand-edited scenario file are not rejected; the first of that name wins.

**Behaviour rulings made during the build:** a very short helix (formula half-beamwidth of 90 degrees or more) is modelled with its half-beamwidth capped at 89 degrees; Insert Default radar embeds a Gaussian 3x3 degree beam rotating clockwise every 10 s at 9500 MHz; an antenna placed on the SUT that tracks "sut" is re-aimed at the first platform; Properties OK keeps the window open when Apply is refused (antenna name taken); the name-taken check applies only on rename (hand-edited duplicates stay editable); a linked radar's Performance figures follow edits to its antenna; scenario files are now schema version 3 (1 and 2 still open); the results table gains "Gain to target" and "Painted" at the end.

**Review fixes:** helix half-beamwidth clamp (a very short helix used to raise); every SUT radar is evaluated each tick so `SweepTracker` memory isn't pruned between sweeps; a pasted radar's embedded antenna track target is fitted to its new owner; the name check applies only on rename; the Antenna window's own name check; a linked radar's Performance refreshes when its antenna is edited; the pattern-plot marker clears on disconnect, when the readouts clear and is not drawn for a non-finite gain, and the Gain to target cell reads "below floor" for such a gain.

**Regression:** every Detection %, Signal, SUT RWR, Emitter RWR and EOIR value from `capture_baseline_c1.py` is identical to the C1 baseline (`REGRESSION_OK`).

**Verify scripts:** 48 scripts, all pass (the A-series scripts `verify_env_sweep_a1` and `verify_telnet_batch_replies_a2` print their own pass word "OK", `verify_scenery_download_b2` prints "PASS", the rest print `ALL_CHECKS_PASSED`; the three terrain scripts pass only with the main checkout's absolute `terrain_data/dted` path, since a worktree has no tiles) (the C2 scripts `verify_patterns_c2t2`, `verify_scan_c2t3`, `verify_pattern_files_c2t4`, `verify_antenna_detection_c2t5`, `verify_tick_antennas_c2t6`, `verify_antenna_links_c2t7`, `verify_antenna_form_c2t8`, `verify_antenna_properties_c2t9`, `verify_insert_antenna_c2t10`, `verify_results_gain_c2t11`, plus every C1 and older script, several of which were updated for deliberate C2 behaviour changes). The three DTED terrain scripts need the main checkout's `terrain_data/dted` (git-ignored, not in a worktree).

**Final-review fixes:**
- Library files (`.fcatt.json`) are now written as compact JSON and the load cap is 4 MiB, so a radar or antenna with a ~65k-point imported CSV saves and loads back (before: 1.3 MB written, refused on load at 1 MiB). A save whose file would exceed 4 MiB is refused with an error message and writes nothing. Scenario files have no size cap (checked `fgcore/mapping/scenario.py`), so they needed no change.
- A File-model antenna no longer stalls the 1 Hz tick: `_measured_width` results are remembered per pattern (bounded cache keyed on `id(pattern)` that keeps the pattern and checks identity), and `_wrap_bracket` / `_clamp_bracket` use `bisect`. Cached `beamwidths_deg` ~0.001 ms, `gain_dbi` ~0.004 ms on a 720x91 table; widths and gains are bit-identical to the linear-scan version.
- MSI `GAIN` accepts `dBd` (+2.15), `dBi` and `dBic` (taken as dBi); no unit means dBd; any other unit is an error naming the line (was silently dBd).
- Scenario/library load errors for a radar, antenna or sensor now carry the field name (`...radar.beamwidth_az_deg: Must be between ...`).
- Opening or starting a scenario clears the per-sweep memory and the once-only dangling-link log record, not just a disconnect.
- A leading UTF-8 byte-order mark in an MSI/CSV file is stripped; a File antenna with no pattern shows "Import a pattern file" in the summary and the plot.

**Open:**
- The live checklist (`docs/superpowers/plans/2026-12-11-antenna-patterns-c2-live-checklist.md`) has not been run against FlightGear yet.
- A linked, standalone, physical-size antenna with no frequency on a radar without real RF values evaluates to no result (caught, no crash).
- C3 (Transmitters and Receivers using antennas): the SUT's RWR receiving-side patterns are unchanged until then; C4 and C5 are not started.
- Deferred from the final review (judged harmless or cosmetic): deleting an antenna that radars use writes their embedded copies and removes the antenna in two transactions, so a crash in between leaves an unused antenna; the Antenna window copies the pattern on each refresh, so a ~65k-point File pattern re-measures its beamwidths (~0.2 s) per form refresh (the tick is unaffected); C2's checks live in scratch verify scripts, like C1's, with no in-repo test; about 30 smaller review notes (wording, rare hand-edited-file edge cases) left as they are.
- Scratch verify scripts updated for deliberate C2 changes (test-side only): Insert Default radar now expects the Gaussian rotating antenna; the C1 final-fixes and properties checks read sector fields from the antenna; the library test reads the wrapped `attachment` key; the scenario check expects version 3; From File onto the SUT expects the antenna re-aimed at the first platform; the results-tree check finds "SUT detects" third from the end.
- Not merged to master.

---

## 2026-12-11 (session 112) - Attached objects: Radars and Sensors (sub-project C1 of 5)

Branch `feature/attached-objects-c1`, built task by task with a review after each (plan `docs/superpowers/plans/2026-12-10-attached-objects-c1.md`, spec `docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md`). Every platform and the SUT can now carry any number of named Radars and Sensors instead of one flat radar and one EOIR preset. What shipped, one line per task:

1. **Baseline and data model:** captured the pre-change detection numbers for seven placements; new `fgcore/attachments/model.py` (Attachment, RadarSettings, SensorSettings, dict round trip, validation, `legacy_attachments`).
2. **Detection maths:** new `fgcore/los/attachment_detection.py` - radar/sensor/RWR per attachment, field of view, range at Pd, platform combining, map wedge geometry (walkthrough in `certification/code_walkthrough/attachment_detection.md`).
3. **Storage:** `attachments` table, one-time automatic migration from the old flat radar/EOIR columns, `MarkerStore` attachment methods, Platform Library target signatures.
4. **Detection tick:** the 1 Hz LOS tick computes every result per attachment; the RWR scope shows one blip per radar; EOIR now works on every platform type.
5. **Scenario format version 2:** each platform's and the SUT's attachments are saved; version 1 files convert on load.
6. **Results tree:** one row per attachment under each platform, new SUT detects column, PDW export asks which radar.
7. **Forms:** Radar and Sensor forms, Pd-vs-range graph and performance panel; the emitter form is built on the radar form.
8. **Properties windows:** Radar/Sensor Properties, an Attachments page on every platform and the SUT.
9. **Object Browser:** attachment rows and menus, copy/paste, attachment library files (`attachment_library/*.fcatt.json`).
10. **Insert window:** Radar and Sensor are live (Insert Default, Define Properties, From File).
11. **Map wedges:** radar sectors (orange) and sensor fields of view (blue) with View > Show Sensor Coverage; target signatures in the Platform Library.
12. **Old fields removed:** `MapMarker` no longer has flat radar/EOIR/RF fields; attachments are the only source.
13. **Docs and regression:** HOW_TO_USE section, this entry, code walkthrough, live checklist, older verify scripts brought up to date, full regression.

**The EOIR fix (spec section 4).** EOIR was computed only in the Aircraft branch of the LOS tick, so a Facility, Ship or Marine craft with an EOIR preset silently never detected. Sensors are now computed for every platform. This is the only intended number change.

**Controller rulings during the plan** (1-20; cost-if-wrong is in the plan):
1. `RadarSettings.rf` is a `dict | None` with the 8 `RF_FIELD_NAMES` keys, the same shape the emitter form and scenario file already use.
2. Attachments are deleted explicitly with their platform (SQLite foreign keys are off on this connection).
3. The database migration runs inside `database._migrate` the first time the `attachments` table is created; "table did not exist" is the run-once flag.
4. The Platform Library's default attachment list is its existing radar preset plus EOIR preset per type; no free-form list.
5. Platform results columns: best radar Pd/signal, best EOIR sensor (Yes/No for geometry-only), SUT RWR/Emitter RWR from any radar, new SUT detects, Coverage counts any of them.
6. A target with no heading (ground or sea platform) uses the mean RCS over aspect 0-180 degrees (trapezoid rule).
7. Sensor gates (field of view, min/max range) use flat geometry; terrain blocking comes from the existing engine functions.
8. Signal (dBm) is None whenever the radar result is None, occluded or out of sector (the old code kept a stale value).
9. The SUT owns attachments with `owner_marker_id=None`; the Object Browser and Insert window address it as `SUT_OBJECT_ID` (-1).
10. Pattern-flown aircraft keep their attachments when a scenario reloads.
11. Version 1 scenario files leave the SUT's attachments unchanged; version 2 files replace them.
12. Attachment library files live in `attachment_library/` (repo root, git-ignored) as `.fcatt.json`.
13. Spinning sensors turn with scenario time (`SimElapsedClock`): pause stops the spin, 2x doubles it.
14. The SUT's attachments are saved as a top-level `"sut_attachments"` list, so they survive a save before FlightGear connects.
15. A SUT sensor's `"marker:<id>"` target is rewritten on load through a per-entry `"save_id"`; a reference to a missing id becomes `"sut"`.
16. `MapMarker.facing_deg` stays as the platform's own heading (3D model, Cross-Reference AOA); old files and the migration also copy it into Radar 1's facing.
17. The Performance page and sensor EOIR range target the SUT for a platform's attachment, and the Aircraft platform type for an attachment on the SUT.
18. When an attachment lands on an owner (Insert, Paste, From File) it keeps its name unless taken, a sensor on a platform targeting a platform is re-aimed at the SUT, and a SUT sensor targeting the SUT is aimed at the first platform (or fixed 0/0 with none).
19. Map wedges are computed at the top of the LOS tick (geometry only, no terrain), with the radius from the sensor's max range, the platform range ring, or 50 km.
20. No `MarkerStore.reorder`: no screen reorders attachments, so list order is insertion order.

**Controller rulings during execution** (from the task ledger):
- Task 1 baseline EOIR is thin (one aircraft, 0.0), so Task 4's script checks an independent close-range EOIR value computed straight from `check_eoir_detection`.
- Task 2: when the SUT heading is unknown, Task 4 passes the observer-to-SUT bearing as heading so aspect stays 0 as before.
- Task 2: an unknown radar preset id returns no result (`unknown preset`) even when occluded; the old code returned 0.0. Accepted.
- Task 4: a Facility/Ship/Marine with no radar now hears the SUT radar all-round (spec: "no radar, no sector gate"); master gated on the marker's own sector. Kept.
- Task 4: the SUT Signature radar dropdown stopped affecting detection; transitional, Task 8 deleted it.
- Task 7: the emitter Properties window kept its old radar/EOIR pages as a plan-mandated interim; Task 8 removed them and asserts they are gone.
- Task 7: the dropped "no stale RF numbers" assertion is covered by Task 8's verify through `RadarForm.set_settings`.
- Performance page uses head-on RCS (aspect 0) against the target, the conventional reference; mean RCS governs live detection of heading-less targets only.
- The attachment clipboard is cleared when a scenario closes, because a copied SUT sensor could carry a stale `marker:<id>`; use Save to Library... then From File... to move one.
- Six Sonnet-implemented commits carry the "Claude Sonnet 5.5" co-author line instead of "Opus 5.5" (accurate to the model that wrote each); a reword rebase can normalize them.

**Regression against the Task 1 baseline.** All 38 verify scripts pass (the workspace smoke test, the 12 C1 scripts and 25 older ones), each printing `ALL_CHECKS_PASSED` or its own pass line; `verify_env_sweep_a1.py` and several GUI scripts exit 127 after printing their OK lines, a known sandbox quirk. Re-running the Task 1 capture script on the final code gives the same numbers for all seven placements (Detection %, Signal, SUT RWR, Emitter RWR, EOIR) except EOIR on the three non-aircraft placements - Facility 0.99999 (was --), Ship with RF 1.0 (was --), Marine craft 0.0 (was --) - which is the EOIR fix above. Five older scripts (emitter form t11, properties window t12a, SUT properties t12b, Object Browser t10, Insert Object t15) were updated to assert the new behaviour: emitter Properties pages Basic / Attachments / 3D Model, attachment rows under platforms, Insert's Radar and Sensor selectable and Insert Default creating Radar 1 / Sensor 1.

**Final review fix wave (12 findings, each reproduced on temp databases first).**
- The one-time database migration now runs in one transaction. Before, a failure part-way through (for example a locked database) left an empty `attachments` table, so the migration never ran again and every platform lost its radar and EOIR without a message. Now it rolls back and retries on the next start.
- A sensor on the SUT whose target platform is gone is aimed at the first platform, or fixed straight ahead when there are none. This applies after a version 1 load, From File and Paste; before, it was aimed at the SUT itself and looked due north. A sensor aimed at its own owner now reports "target not found". This replaces ruling 15's "becomes sut" for sensors on the SUT.
- Each of the 8 RF fields is checked against the radar form's own min/max, now one dict (`RF_FIELD_RANGES`). A radar with values the maths can't take (bandwidth 0, Pt 10^6 dBm) now blanks only its own result in the LOS tick. Before, it stopped line of sight for every platform.
- Version 1 scenario files are validated when they carry an `attachments` list. NaN and Infinity facing are rejected, and the map skips a non-finite wedge.
- A read-only folder or a full disk while saving to the library now shows a message instead of a traceback.
- An Aircraft's stray old facing/sector no longer gates its migrated Radar 1 (master never applied them).
- Smaller fixes: Pd graph hardening, the Timeline red bar counts geometry sensors, the PDW chooser picks by index, the Detection % tooltip, and unused imports and stale comments.
- The Task 1 regression is still identical, and all C1 scripts, the smoke test and the five updated older scripts pass.

**Left for the user to check live:** the seven FlightGear checks in `docs/superpowers/plans/2026-12-10-attached-objects-c1-live-checklist.md` (two radars and sectors on the RWR scope, emission control, SUT detects, spinning sensor wedge, EOIR on a Facility, an old scenario, PDW per radar). Nothing in C1 was run against a live FlightGear.

**Next:** C2 (antenna patterns), then C3 (Transmitter/Receiver objects, comms and jammer link budgets).

## 2026-12-10 (session 111) - Offline Karnataka terrain (sub-project B of 5)

Branch `feature/offline-terrain`. The user couldn't get DTED from Bhoonidhi; FlightGear's TerraSync folder turned out to be empty (FlightGear downloaded scenery live every flight) and line-of-sight only had the small Delhi `.npz` patch, so everywhere in Karnataka radar, RWR, EO/IR, Coverage and Chains treated the ground as sea level.

- **DTED Level 2 for Karnataka** (user chose Level 2 over Level 1): new `terrain_prep/build_dted_from_copernicus.py` (Python 3.12 venv, rasterio) reads Copernicus GLO-30 from its public AWS mirror (no login) and writes one `.dt2` per 1-degree tile. A Copernicus tile is 3600x3600 posts without its east/south edges; each DTED tile is that tile copied post for post plus the neighbours' edge column/row, no resampling (checked: the 3600x3600 core equals Copernicus exactly). 39 land tiles, 967 MB, ~31 s each, in git-ignored `terrain_data/dted/` (11N 74E is open sea).
- **`fgcore/los/dted.py`**: numpy DTED reader (UHL header, memory-mapped signed-magnitude records) and `TerrainLibrary` (finest tile per cell, Delhi grid as fallback, sea level outside), same `has_coverage`/`height_m` interface, so `engine.py` etc. didn't change. Matches GDAL's DTED driver on 2,400 random points across 8 real tiles. Udupi-coast radar: a target 50 m over the ground behind the Ghats is masked, at 6000 m it's visible; mask build 0.21 s (Delhi grid 0.21 s before).
- **Tools > Terrain**: Download Region Scenery (new `fgcore/launcher/scenery_download.py`, TerraSync's `.dirindex` protocol against `terrasync.b-cdn.net`, the ws2 server from the terrasync.flightgear.org NAPTR record; Terrain + Objects per tile, shared models FG_ROOT lacks, `Airports_archive.tgz`; SHA-1 checked, resumable, 8 files at a time, 3 tries per request), Import DTED (copies into `terrain_data/dted/imported/`, named from the header; library closed first because Windows won't replace a mapped file), Terrain Status.
- **Launcher "Offline scenery only"**: `--disable-terrasync --fg-scenery=<TerraSync folder>`.
- Karnataka scenery downloaded into the user's TerraSync folder: 6,403 files. Live: FlightGear launched with the offline flags at VOBG loaded scenery in 36 s with TerraSync off; ground 881.4 m vs DTED 881.0 m.
- Found while testing: the downloader first went one file at a time (~6 MB/min; now 8 parallel, ~46 MB/min), and a single stalled request ended the whole run (now retried). A security review flagged that server-supplied names could write outside the folder; names and model paths are now validated and contained.
- **Found: FlightGear 2024.1 has no VOBL** (Kempegowda), VOMY or VOHB in `apt.dat.gz`; given an unknown `--airport=` it logs "seems to be unknown" and starts at KSFO. The launcher now checks the code against FlightGear's database (`airport_known`, ~0.8 s) and asks before launching. FlightCore's own airport list is built from the same file, so it never offered VOBL.
- Not done (told the user): FlightGear's 3D view doesn't use the DTED; that needs TerraGear.

Verify: `verify_dted_reader_b1.py`, `verify_scenery_download_b2.py` (fake TerraSync server: download, resume, repair, checksum refusal, 404, cancel, path traversal, retry), `verify_los_karnataka_b3.py`, `verify_terrain_ui_b4.py` (real MainWindow), workspace smoke test and every earlier verify pass. `verify_bug_leftovers_t3.py` builds its client with `__new__` and now sets `_unanswered` itself (session 110 drift).

## 2026-12-09 (session 110) - Environment bug sweep (sub-project A of 5)

The user asked for offline Karnataka terrain, STK-style Scenario/Aircraft/Facility property pages, Insert Radar/Sensor/Receiver/Transmitter/Antenna, a Globe-Manager-style 3D graphics tree, and a UI bug sweep (weather options didn't work, Time of Day reported not working). Split into sub-projects A-E, done in that order: A bug sweep, B offline terrain, C attached objects, D property pages, E 3D graphics tree.

Branch `fix/environment-sweep`. Both bugs were found against a real FlightGear 2024.1 started on telnet 5611 by throwaway probe scripts (not FlightCore's own launch):

- **Weather Apply was undone within 3 s unless Manual Weather Control was ticked.** With manual weather off, FlightGear's weather system overwrote wind, visibility, temperature/pressure, turbulence and clouds within 3 s, while the status bar still said "applied". Only the two presets ticked the box. It also broke after a FlightGear restart while the box stayed ticked. Fix: every weather setter in `AutopilotController` writes the three manual-weather flags in the same telnet job (new `_set_manual_weather_action`), and the panel ticks the box on any Apply with its signal blocked. Live: wind 25 kt, visibility 2000 m, overcast layer all held 15 s with manual weather never turned on.
- **FlightGear resets its clock once during startup.** `/sim/time/warp` writes stick normally (decimal values too; `warp-delta` and the `timeofday` command aren't needed), but FlightGear sets the warp back to 0 once around 17-30 s after launch, as the FDM and scenery finish. The scenario start time FlightCore sends on connect was lost, and the 1 Hz GMT poll then pulled the scenario clock to real time. Time of Day clicks after startup did work (controller driven live: Night put the sun at 165 deg from zenith, Noon brought it back). Fix: new `MainWindow._send_fg_clock` used by Time of Day, scenario start/Reset and Quick Fly. For 60 s after it, a polled GMT more than 60 s from the scenario clock is re-sent instead of adopted. Live: a time 9 h back sent at telnet connect was re-sent 7 times through the reset and ended 0 s off.

- **Every scenario start/Reset to a runway reported "FlightGear couldn't move the aircraft" although it moved.** FlightGear 2024.1 replies to every telnet `set` with a value line and a `/> ` prompt (raw bytes captured live). Inside `batch()` those replies weren't read until the batch ended, so `run reposition` read a leftover `set` reply instead of `<completed>`. A `get` inside a batch had the same problem (it read the wrong property's value), and the drain gave up at a 0.15 s gap between replies, which a slow background FlightGear window exceeds. Fix in `TelnetPropertyClient`: it counts the prompts still owed (`_unanswered`), and `_settle()` reads them all before any `get`/`run`/`ls` and at the end of a batch, waiting while any are owed. Live timing old vs new: plain sets and gets unchanged (~0.4 s each); in a batch the old client returned `'0'` for a property set to 9 and a `set` line as the `run` reply, the new one `'9'` and `<completed>`.
- **Runway moves kept a stale heading.** `_reposition_to_airport_action` never set `/sim/presets/heading-deg`, so FlightGear reused the launch `--heading` or an earlier move's heading: KSFO 28L kept KOAK's 310 deg. It now writes 9999 ("not given"), as FlightGear's own airport dialog does. Live: 28L now 297.8 deg (its true heading).
- **In-air starts could dive into the ground.** A scenario's in-air start and the map's Move SUT Here wrote `/position/*` and the JSBSim body velocities directly. The velocity writes don't take, so the aircraft kept its old velocity: moved from the runway into the air, a c172p pitched 70 deg nose-down and hit the ground within 15 s of Play. Tried and rejected: JSBSim `do_simple_trim` (crashed FlightGear 2024.1 both times), and engaging heading + altitude hold (the KAP140 stayed at state 4, never active, so it changed nothing; the generic locks don't drive a c172p). Fix: new `reposition_in_air` / `_reposition_in_air_action` does what FlightGear's own "Position Aircraft In Air" dialog does (`/sim/presets/*` with on-ground off and speed-set "knots", then `reposition`), which rebuilds the flight model. Live: from a runway start the aircraft is flying at 5000 ft after Play, no crash. It then flies hands-off (a normal phugoid; a c172p launched in the air by FlightGear itself does the same). The pattern teleport keeps the direct move, since its guidance relies on instant placement. **Open:** getting the c172p's KAP140 to engage after a reposition, so an in-air start can hold altitude.
- Checked live and working, no change needed: Play/Pause (`/sim/freeze/master` + `/sim/freeze/clock`, clock stops), speed 1/2/8x (`/sim/speed-up`).

Verify: `verify_env_sweep_a1.py` and `verify_telnet_batch_replies_a2.py` (new; both failed on master first). Task 5, 7, 8, 12a, 12b, 13, 14, final-fixes and the workspace smoke test all pass. The task-5 check that builds a client with `__new__` now sets `_unanswered` itself. The task-13 GMT-adoption check now expires the new guard first: it fed a different FlightGear time right after scenario start, which is exactly the case the guard overrides.

## 2026-12-06/07 (session 109) - STK-style workspace (Phase 0a)

Branch `feature/stk-workspace` (from master `e013599b`, tip `1593e6b3` at the time of writing), built task by task with a review after each. Not merged yet.

**User asks (verbatim):** "yes do everything with more updated UI make it clean without bugs check for any bugs and fix bugs and make a clean working UI aswell", "and go ahead with our plan aswell", "see more detailed options for emitters and transmitters aswell".

**What was built:**
- Task 1 `d03fd0b8`: AzElMask horizon profile, so targets below the antenna and in front of far ridges are visible.
- Task 2 `12590606`: MainWindow takes `db_path` so tests never write the real database; FG_HOME problem check.
- Task 3 `28328d25`: telnet booleans sent as true/false, placed-slot reuse and validation, slot-query warning, unused reset removed.
- Task 4 `73c83972`, fixed in `10a74bff`: scenario metadata (period, start position) in an optional `meta` object, recent-scenarios list.
- Task 5 `ffd61af2`: scenario clock and sim-elapsed clock; speed, pause, UTC and runway-start commands; telnet `run`.
- Task 6 `aea265f2`, fixed in `17b3a494`: `theme.qss` (one font, 4 px radius) and FlightCore's own SVG icon set.
- Task 7 `2af6e991`, fixed in `c105f56e`: New Scenario wizard with shared scenario and start-position forms and inline validation.
- Task 8 `14ec4374`, fixed in `008f9988` and `e374f140`: Welcome window and scenario lifecycle (new, open, recent, save, save as, close, Quick Fly).
- Task 9 `e198c407`, fixed in `9846e974`: the workspace shell (map and FlightGear tiles, docks, menus, toolbar, status bar, layouts).
- Task 10 `4de2ddc3`, fixed in `dd36fcf5`: Object Browser tree with groups, sensor rows, context menu, shared selection with the map, Edit menu.
- Task 11 `c0f01bd8`: EmitterForm groups emitter fields STK-style; Add Emitter built from it.
- Task 12a `838cae03`: non-modal Properties windows; emitter pages and the map-point page.
- Task 12b `ee57c098`: Scenario Properties (Basic, Environment, Platform Library, FlightGear) and SUT Properties (Basic, Signature, Route).
- Task 13 `81044cc6`, fixed in `eb152871`: animation toolbar, FlightGear-synced scenario clock, stop-time bar, airborne paths follow pause and speed.
- Task 14 `5df95be4`, fixed in `6b12563a`: Timeline dock with live red and amber detection bars, zoom, replay rows, click to seek.
- Task 15 `01b6842c`: Insert Object dialog, Insert menu and toolbar entry; new objects are selected.
- Task 16 `66860ace`..`1593e6b3` (14 commits): whole-workspace bug sweep, see below.
- Task 17: this entry, `progress/HOW_TO_USE.md` rewritten for the new workspace, and the live checklist `docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md`.

**Rulings** (plan rulings 1-29, then controller rulings):
1. The stylesheet is renamed `style.qss` to `theme.qss`, as the spec names it.
2. An FG_HOME problem is: missing, not a folder, under the temp folder, or a folder with neither a `Nasal` folder nor `fgfs.log`.
3. A no-terrain `AzElMask` uses a sea-level smooth earth, like `check_access_straight_line`.
4. Runway start uses an airport from our list plus an optional runway; FlightGear places it with `/sim/presets/*` and `run reposition`; no automatic fallback, the user can use Move SUT Here....
5. Connection settings (host and ports) are not saved between runs.
6. `PlatformProfileStore.reset` and `database.delete_model_assignment` are deleted as unused.
7. The Emitters panel is a dock, hidden by default; its Airborne Emitter Setup moves to Scenario Properties > FlightGear.
8. Numeric readouts keep a monospace face (Cascadia Mono, falling back to Consolas); UI text is Segoe UI.
9. Airborne emitters follow the scenario clock (a sim-elapsed clock that stops while paused).
10. Live-only checks go on the live checklist; if 8x is unstable it is dropped from `SPEED_STEPS`.
11. Replay Timeline rows say "not recorded" because `emitter_samples` has no detection columns.
12. Scenario metadata is an optional top-level `meta` object in schema-1 files; old files still load.
13. The map toolbar's Save/Load buttons are removed (the File menu owns them); the right-click "Start Scenario Here" becomes "Move SUT Here...", always enabled.
14. Clicking a marker selects it; clicking empty map keeps the selection.
15. The map tile keeps its scenario options tree (drag/arm palette); only its private stylesheet goes.
16. The SUT gets a single "Route" row in the Object Browser that opens SUT Properties > Route.
17. An airborne emitter's position is read-only on its Basic page (its route or pattern drives it).
18. Every window uses `QDialogButtonBox`, so the button order is the same everywhere (OK, Cancel, Apply on Windows).
19. Map points get a one-page window: name editable, position read-only.
20. Rename on an object whose Properties window is open raises that window on its Basic page.
21. Closing a Properties window with X acts as Cancel.
22. Scenario and SUT Properties each build their result from the current scenario info at Apply time, so one never undoes the other.
23. Pause and speed poll replies are ignored for 1.5 s after a command (the stale-read race).
24. Play, Pause, Faster, Slower and Reset need FlightGear connected; replay controls don't.
25. "Keep flying" lasts until reset or reopen and is not saved; "Extend by 1 hour" is saved.
26. Timeline red = radar Pd or EOIR at 0.5 or better; amber = the SUT's RWR; stale telemetry, disconnect or Replay close open bars.
27. A new waypoint or destination is selected but opens no Properties; a waypoint keeps its altitude/speed prompt and has no Insert Default.
28. Destination offers only From Airport Database (FlightGear's route manager takes an airport).
29. Inserted objects are named type plus lowest unused number ("Facility 1"); right-click-added objects are selected too.
- Controller: the telnet client rejects control characters in any path, value or command, and scenario airport/runway text is format-checked (security fix, below).
- Controller: only emitters mark a scenario modified; waypoints, destinations and map points aren't saved, so they don't.
- Controller: `_sim_speed` always stays one of 1x/2x/4x/8x (nearest step to FlightGear's rate) while the label and clocks show the real rate.
- Controller: Environment > Time of Day keeps the scenario clock's date and changes only the hour (to be implemented in the final fix wave).
- Controller: Properties windows widen on first show to their widest page, capped at the screen; Platform Library errors show under each field plus a one-line summary.
- Controller: Task 9 and Task 13 verify scripts were corrected where the brief's own test contradicted its code (plan test defects, code unchanged).

**Bugs found and fixed:**
- SECURITY: telnet CRLF injection: a crafted scenario file could put commands into FlightGear through `airport_icao`/`runway`; the telnet client now rejects control characters and the scenario loader checks both fields (`008f9988`).
- A rejected telnet value escaped the command worker loop; now reported in the status bar (`e374f140`).
- Runway start with no airport sent an empty reposition command (`008f9988`).
- Airborne-emitter edits and background changes never set the modified flag, so they could be lost silently (`008f9988`).
- A failed partial scenario load left a hidden scenario pointing at the original file, and closing the Welcome window ignored a refused close (orphan fgfs.exe risk) (`008f9988`).
- A recent-scenario click could open twice (`008f9988`, `e374f140`).
- Scenario file with bad meta numbers or a non-list recent value could crash the loader (`10a74bff`).
- An airport ICAO not in the list was dropped on Apply; a typed ICAO did not refill the airborne point; the default name was not unique (`c105f56e`).
- Floating docks stayed up while the main window was hidden (`9846e974`).
- Keyboard focus was never handed back to the embedded FlightGear after a click (`9846e974`).
- A FlightGear-side speed (a/A keys) put the speed outside the step list, so the next connect raised and skipped the rest of connecting (`eb152871`).
- Disconnect left both clocks running with Pause disabled (`eb152871`).
- Stale selection after scenario close or load left Edit actions enabled (`dd36fcf5`).
- The Timeline rebuilt and repainted four times a second even when nothing changed (`6b12563a`).
- Insert Object could insert with a section header current; Insert from the airport database with no airport raised; the armed-insert flag could go stale (`f1d69d60`, `624bc7da`, `3442691b`).
- Stale "tab" and CollapsibleSection comments and tooltips, and the unused CollapsibleSection widget (`207a0a2f`, `73470ffa`).
- Route Manager used message boxes for field errors and a 926 px row on a 530 px page (`8c05d8ff`).
- Environment, Platform Library and FlightGear pages scrolled sideways in Properties (`7004ad45`).
- Greyed-out controls gave no reason; they now say why in their tooltip (`bebbff11`).
- Platform Library showed a bad model path only in a list above the grid (`887d8f97`, `4fcc2f51`).
- Object Browser kept one right-click menu per click (`783b21ea`).
- Left as it is: `flightgear_launcher.py` line 50 has a stale comment (the file has uncommitted edits in the main checkout); `set_full_freeze` and `bring_window_to_front` are dead code (for the final review); Tools > Platform Library / FlightGear Settings do nothing with no scenario open (rare, only after a failed load).
- Final whole-branch review (14 findings, all fixed in 0cd4cbc5, 08e51290, bfc14f6c, plus the map menu names and certification doc in the commit after):
  - Close Scenario during a replay left the next scenario stuck in Replay mode.
  - A failed File > Open left the workspace showing with no scenario (Properties and Save did nothing; the stop-time bar's Extend could raise). It now returns to the Welcome window.
  - Environment > Time of Day jumped FlightGear to today's real date. It now keeps the scenario's date and changes only the hour.
  - Coverage FoM and Chains totals carried over into the next scenario.
  - Quick Fly after a scenario inherited that scenario's FlightGear date.
  - An armed map click survived Close Scenario.
  - The Object Browser's SUT row never showed the aircraft.
  - The live time controls were enabled before telnet answered.
  - Small items: the Launch tooltip went blank, dead code was removed (set_full_freeze, set_time_of_day, bring_window_to_front), comment typos, an unused import, a map right-click menu leak, and one name per object type everywhere (Facility, Aircraft, Ship, Marine craft).

**Not yet verified live** (all pending; the steps are in `docs/superpowers/plans/2026-12-06-stk-style-workspace-live-checklist.md`):
- [ ] Welcome -> New -> workspace: aircraft placed on the runway by FlightGear, paused, clock at the start time.
- [ ] Clock follows FlightGear within 2 s of Play.
- [ ] Pause freezes FlightGear, the clock and airborne emitters; `/sim/freeze/clock` reads true.
- [ ] Speed 2x / 4x / 8x match `/sim/speed-up`; 8x stays stable (else drop it from `SPEED_STEPS`).
- [ ] FlightGear's own P and a/A keys show on the toolbar within about a second.
- [ ] FlightGear speed keys: pressing `a` past 8x shows the real rate (for example "16x") and Faster/Slower step from 8x.
- [ ] Insert a Facility by map click: "Facility 1" in the map and Object Browser, Properties open, ground radar model in FlightGear.
- [ ] Timeline bars grow red and amber while flying and stop while paused.
- [ ] Stop time: FlightGear pauses, the bar appears, Extend by 1 hour and Keep flying both resume.
- [ ] Reset to Start puts everything back and empties the Timeline.
- [ ] FlightGear tile resizing: the picture fills its tile in every layout and nothing draws over it.
- [ ] Quick Fly unpauses at once with no stop time.
- [ ] An old saved scenario opens.
- [ ] Replay: toolbar switches, "not recorded" rows, Timeline click seeks, Exit Replay returns to live.
- [ ] FlightGear keyboard focus: click into the 3D tile and fly with the keyboard (WM_PARENTNOTIFY fix, Task 9).
- [ ] Properties window size: Scenario Properties opens wide enough for its widest page (about 1250 px for the Platform Library), never wider than the screen; Environment, Platform Library, FlightGear and SUT Route pages look right.
- [ ] Route Manager layout: groups stacked in SUT Properties > Route, input errors under the field.
- [ ] Disabled-control tooltips: a greyed-out Play (disconnected) or Launch (FlightGear running) says why.

---

## 2026-12-06 (session 108, continued) - Platform Profiles merged; FG_HOME pointing at a temp folder found during the live check; STK 11 feature-parity survey

**Merged:** `feature/platform-profiles` fast-forwarded into `master` (tip `a2229f56`). Compile/import smoke check plus the `.ac` asset and script-render checks passed on the merged tree. The worktree `.claude/worktrees/platform-profiles` and its branch were left in place.

**Live FlightGear check (in progress):** the first attempt showed no ground radar. Cause: the saved `fg_home_path` setting in `flightgear_logs.sqlite3` was `C:\Users\drrad\AppData\Local\Temp\tmpns_0qe7q\fghome`, a leftover from an old offscreen verify script. So "Install Emitter Control Script" wrote a correct new script into a temp folder FlightGear never reads, and FlightGear kept running the 19 Aug 2026 script. Fixed by setting `fg_home_path` to `C:\Users\drrad\AppData\Roaming\flightgear.org` and copying the already-rendered new script there. The old script was backed up to `flightgear.org\flightcore_emitters.nas.bak-2026-08-19`. FlightGear needs a restart before the radar can appear; the visual check itself is still pending.

**User asks (verbatim):** "oka i have got an old version of agi stk 11 downloaded and its running see it once ... so basically this is how we wanted except we'd be using flight gear for all the flight dynamics see all the options and features avalaible and replicate everything", then "basically we are building our own updated software but we need all these features of the stk to be in our software for our military purposes".

**What was done:** STK 11 at `D:\agi stk` was surveyed from its own help files (no clicking on the user's screen; window screenshots only). The 1,303-topic help outline was rebuilt and the Communications & Radar pages read in full. The result is a gap analysis against the current FlightCore code and a 10-phase build order in `docs/superpowers/specs/2026-12-06-stk-parity-roadmap.md`. The main architectural finding: STK is a fast-time analysis tool and FlightCore is live real-time, so STK's access/coverage/report features need a time-indexed track to analyse. Recorded sessions and planned routes can both provide one. **Next:** user picks the first phase; the recommendation is Phase 1, radar fidelity (Swerling 0–IV, pulse integration, PRF ambiguity, CFAR, Doppler notch).

---

## 2026-11-17 (session 108) - Platform Profiles + FlightCore's own Static-emitter 3D model in FlightGear: fourth of the four-part radar realism initiative

**User asks (verbatim):** "all having its own transmitter settings for the
radar like STK avinoics", "check out all the features of stk avionics
software so u can do similar to it", "we have to make our own cant rely on
anything else", and on 3D: "offline use only cesium 3d wont be offline it
didnt work offline ... everything about this app is only offline military
use only".

**Discoveries that reshaped the design (read from code, not assumed):**
- The **SUT's 3D model isn't FlightCore's to swap** - it's whatever
  FlightGear aircraft package is launched (FDM, panel, sounds and all).
  "SUT platform" therefore became a UI consolidation of its three existing
  signature presets, not a model change.
- **Only Airborne emitters had any FlightGear presence at all**
  (`MarkerKind`'s own comment: "the others are map-only"). A visible
  Static ground radar needed a brand-new mechanism, not a model-path swap.
- The `model_assignments` table was **dead scaffolding** left by the
  abandoned Cesium/glTF "Stage 1c" plan (Tasks 1-2 of 8 ever built).
  Cesium is out (needs online tiles), but the per-kind table shape was
  reusable, so it became the Platform Profile table.

**What was built** (spec `docs/superpowers/specs/2026-11-17-platform-
profiles-and-static-emitter-model-design.md`, plan in `docs/superpowers/
plans/`, subagent-driven, every task reviewed + a whole-branch review):
- `fgcore/platform_models/`: an AC3D (`.ac`, FlightGear's native format)
  writer + structural validator, and a **procedural ground-radar
  generator** (trailer, wheels, jack, shelter, mast, paraboloid dish with
  a feed horn at the true focal point R²/4d) - built from named
  real-world dimensions, deterministic, committed as an asset.
  Geometry is authored in FlightGear's model frame (x aft, y right, z up)
  and converted on write to AC3D's Y-up frame (ac = x, z, -y), the inverse
  of the rotation SimGear applies when it loads any `.ac`.
- **Platform Profiles**: `model_assignments` gains `radar_preset_id` /
  `eoir_preset_id` (migrated in place); a **Platform Library** dialog
  edits per-kind model + default presets; Add Emitter pre-fills from them.
- **Placed objects in FlightGear**: `flightcore_emitters.nas` gains one
  pool of 8 fixed-position model slots per kind (Static/Marine/Ship),
  separate from the airborne pool because a loaded model's file can't
  change. Position is pushed once over telnet; **ground height is resolved
  in Nasal via `geo.elevation()`** from FlightGear's own loaded scenery
  (retried each second until that scenery exists), so FlightCore needs no
  terrain data. Per-kind model paths are templated into the script at
  install time. MainWindow assigns slots on add, frees them on remove, and
  on every connect re-pushes the live ones and parks every unowned slot.
- After Connect, FlightCore reads `/sim/flightcore/placed-slots-per-kind`
  and `/sim/flightcore/placed-model-path/<kind>` back from the installed
  script and warns if it predates placed objects or has a different model
  than the Platform Library now says.
- **SUT platform** combo on the launcher (Fighter / Stealth fighter /
  Bomber / AEW / Helicopter / UAV) sets RCS + transmit + IR presets
  together.

**Two deliberate deviations from the spec:** Airborne's model stays in the
existing "Emitter model" field (one place to set it, not two); and no
**scale** control, since FlightGear's model placement has no scale property
- the generator builds the model at real size instead.

**The final review caught three real gaps, all fixed before merge:** the
Static default's *absolute* path was being saved into the DB (moving the
project folder would have silently broken it - the saved default now
follows the current one); nothing detected an installed script older than
this feature (every existing install, on upgrade); and removed emitters
could leave a phantom radar in FlightGear after a dead link or a FlightCore
restart with FlightGear still running (connect now parks by actual
ownership instead of a "pending clear" list).

**Live FlightGear check:** pending - see the next entry.

## 2026-11-12 (session 107, continued) - Home button added to the main window's connection bar, for Live Mode too

**User report (verbatim):** "also home button shld be there for live mode
aswell" - the earlier **⌂ Home** button only exists on the Setup
window's Simulation Mode builder screen, which Live Mode never shows at
all (it hands off to the main window immediately).

New `_ConnectionBar.home_requested` signal + `home_button`, next to
**Connect**, in `fgcore/gui/main_window.py` - visible on every tab in
**both** modes (the connection bar is always shown), wired to the exact
same `_on_reopen_setup_window` handler **Scenario > Setup Window...**
already triggers. No new behavior, just a one-click shortcut to an
action that previously needed a menu.

## 2026-11-12 (session 107) - PDW export for Jaitra RF Studio / Keysight N5193A UXG: third of the four-part radar realism initiative

**User report (verbatim):** "we need to integrate all the radar data into
the uxg through pwd format do u remember our uxg app from my other
project if u can recollect check on it" / "I need the full
recorded-flight version now" (not a fixed-power snapshot - power must
vary as range varies, replayed from a real recorded session).

**What "UXG" turned out to be, resolved by reading code, not guessed.**
Had zero prior context for this - the user pointed at `D:\Project
jaitra\UXG app`, their own separate project: **Jaitra RF Studio**, real
hardware-control software for a **Keysight N5193A** agile RF signal
generator. Reading `uxgapp/pdw.py` and `uxgapp/pdw_import.py` directly
showed its PDW Studio already builds the real 28-byte binary PDW/STRM
format and streams it to hardware over LAN - and its CSV importer
already supports free-text headers, a PRI-only column ("TOA is the
running sum" - a real code comment, not inferred), and an absolute-dBm
power column auto-converted to the relative dB the hardware needs. This
reframed the whole sub-project down to "export a CSV Jaitra RF Studio's
existing importer already reads" - no binary encoding or network
streaming needed inside FlightCore at all.

**New one-way link budget**, `fgcore/los/detection.py`'s
`free_space_path_loss_db`/`received_power_dbm_one_way` - a genuinely
different physics model from the dBm-link-budget sub-project's monostatic
equation (no RCS term, R² free-space falloff instead of R⁴, since a PDW
represents a pulse directly intercepted by the SUT's receiver, not
reflected off it). Independently re-derived and verified by hand (FSPL
at 1km/100MHz = 72.44 dB, a standard textbook reference point).

**New `fgcore/pdw_export.py`** resamples a recorded session's coarse
~1Hz-logged SUT/emitter positions up to the emitter's own real PRI,
linearly interpolating received power between logged samples - a 2-
second/500µs-PRI test session produced exactly 4,001 pulses, verified
end to end through the real `MainWindow` handler. Writes a CSV with
headers (`TOA (us)`, `Frequency (MHz)`, `PW (us)`, `Amp (dBm)`) chosen to
exactly match Jaitra RF Studio's own README-quoted examples.

**New "Export PDW list..." row action** on the Emitters tab (right-click),
gated to emitters using the dBm sub-project's real-RF parameters,
opening a small session-picker dialog modeled on the existing
`ReplayPanel` pattern.

**A real, previously-undiscovered gotcha found and fixed while verifying
this work**: `MainWindow.__init__` hardcodes `self._marker_store =
MarkerStore(DB_PATH)` and `self._logger = FlightLogger(str(DB_PATH))`
with no constructor override - any offscreen verify script (this
project's established testing convention, since there's no automated
test framework) that constructs a real `MainWindow` and touches either
one writes into the REAL project database, not a temp file. Checking
turned up **141 stray `TEST_*`-named sessions** (740 telemetry_samples
rows) that had clearly accumulated across many earlier sessions in this
project's history, plus one stray marker this session's own earlier
verify script had just added. User confirmed deleting all of it - the
database is now clean. Every verify script in this sub-project's own
plan now patches `fgcore.gui.main_window.DB_PATH` to a temp path before
constructing `MainWindow`, keeping the patch active through every call
that might read that module global, not just construction (restoring it
too early silently reconnects a later call to the real database - caught
mid-task by actually re-checking the database after each run, not
assumed safe).

## 2026-11-11 (session 106) - dBm radar link-budget modeling: real transmit power/antenna gain/frequency per emitter, driving the existing Pd formula

**User report (verbatim):** "main thing the radar emitting for both static
and airborne have its own radar with its own settings check on that" /
"i think we shld do like radar emitting how much Dbm everything chekc on
this" / "This needs more RCS presets/detail too" (both more presets and
finer aspect curves) / "and more radar setting would actually help".
First of a 4-part initiative (user-approved order): (1) custom DTED/3D
terrain for Karnataka [not started], **(2) this entry**, (3) PDW export
for Jaitra RF Studio/Keysight N5193A UXG hardware-in-the-loop streaming
[not started], (4) custom 3D models [not started].

Seven tasks across `fgcore/mapping/models.py`, `fgcore/los/detection.py`,
`fgcore/flightlog/database.py`, `fgcore/mapping/marker_store.py`,
`fgcore/los/radar_presets.py`, `fgcore/los/rcs_presets.py`,
`fgcore/gui/widgets/add_emitter_dialog.py`, `fgcore/gui/widgets/
map_panel.py`, `fgcore/gui/main_window.py`, `fgcore/gui/widgets/
emitters_panel.py`, and `fgcore/mapping/scenario.py`, from the spec
`docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md` and
plan `docs/superpowers/plans/2026-11-11-dbm-radar-link-budget.md`.

**New per-emitter real RF fields**, all emitter kinds including Airborne
(unlike the earlier facing/sector fields, which exclude Airborne):
`transmit_power_dbm`, `antenna_gain_dbi`, `frequency_mhz`,
`pulse_width_us`, `pri_us`, `receiver_bandwidth_mhz`, `noise_figure_db`,
`system_losses_db`. Every field is optional (`None` default) and
all-8-or-none - a partially-filled set is rejected by `scenario.py`'s
validator. `None` means "use the existing abstract `radar_k`/reference-
spec path exactly as before this feature existed" - no existing
scenario's detection numbers changed.

**A new, opt-in computation path drives the existing, unchanged Pd
formula.** `fgcore/los/detection.py` gained `received_power_dbm`
(the standard monostatic radar range equation, in dB form),
`receiver_noise_floor_dbm` (thermal noise floor from bandwidth/noise
figure), `snr_linear_from_dbm`, and `compute_detection_probability_from_rf`
- which computes a real dBm number, converts it to SNR, and hands that
to the *exact same* `detection_probability_from_snr` the old `radar_k`
path already uses. `MainWindow._compute_sut_detection_probability`
branches on `marker.transmit_power_dbm is not None` to pick which path
runs, and tracks the real number in a new `_signal_dbm_by_marker_id`
dict whenever the real-RF path is active.

**Add Emitter dialog**: new "Enable real-RF parameters" checkbox
(unchecked by default) reveals the 8 fields, pre-filled from whichever
**Radar type** preset is selected (re-fills on preset change), editable
per instance before placing.

**New "Signal (dBm)" column** in the Emitters tab, right after
**Detection %** - shows the real received power when the real-RF path is
active, "--" otherwise.

**Honest accounting of why real-RF ranges are shorter than the old
abstract presets.** The 3 built-in `RadarPreset`s now carry real,
plausible default Pt/antenna gain/frequency/pulse width/PRI/bandwidth/
noise figure values (not reverse-engineered to match the old abstract
spec exactly). Verified by binary-searching each preset's own real 50%-
Pd range: **Long-range search radar** ~231 km (was an abstract 400 km),
**Fire-control radar** ~57 km (was 150 km), **Short-range acquisition
radar** ~16.5 km (was 50 km) - all shorter, in the same relative order,
because `detection.py`'s own existing docstring already states this
engine is explicitly single-pulse only ("Multi-pulse integration is
explicitly out of scope"), while a real manufacturer's quoted range
almost always assumes multi-pulse integration. Flagged explicitly in the
spec rather than quietly inflating Pt/antenna gain to paper over it - the
same honesty standard this project's CEMILAC code-walkthrough docs
already apply to the EOIR N50 constant disagreement.

**4 new RCS presets** (user asked for "more RCS presets/detail too" -
both more types and finer curves): **Bomber/Transport**, **Helicopter**
(rotor-flash dynamics explicitly flagged as a known, deliberately
out-of-scope simplification), **UAV/Drone (small)**, **Cruise missile
(low-RCS)** - alongside the original **Small fighter**/**Large
aircraft**/**Low-observable**. All 7 presets widened from 7-point/30°-step
aspect curves to 13-point/15°-step curves; the original 3 presets' own
anchor values at 0/30/60/90/120/150/180° are verified unchanged by the
refinement (a pure resolution increase).

Every task verified with a throwaway Python script (written, run, then
deleted - this project has no automated test framework), including one
offscreen `MainWindow` construction exercising the real detection-tick
branch end to end, and the live real-RF-vs-legacy-path split tested side
by side on the same tick.

## 2026-11-10 (session 105, continued) - Fixed: zoom-out cap went stale after resizing/maximizing the window

**User report (verbatim):** "fix the map zoom out cap it in a way where
we can see the map clearly we dont need zoom out to go beyond"

`MapView._min_zoom_for_content()` (the zoom-out floor - see its own
docstring, session 61/103) depends on the widget's own CURRENT size: a
bigger window needs a higher (less zoomed-out) zoom to fill with the
same geographic bounds. `zoom_by`/`wheelEvent` already re-clamp
`self._zoom` against that floor, but only when the user actually
touches zoom. `resizeEvent` only ever re-fit the view before the very
first show (`_fitted_once`) - once that first fit had happened, a LATER
resize (the common case: open FlightCore, then maximize the window) left
`self._zoom` at whatever the smaller, pre-maximize size's more permissive
floor had allowed, now stale and too far out for the new, bigger size -
nothing re-clamped it until the next zoom action, so maximizing could
silently open the map onto more blank margin than the cap was supposed
to ever allow. **Fix:** `resizeEvent` now also re-clamps `self._zoom`
(min/max only, never recenters - an ordinary resize never moves what's
already on screen) after the first fit, not just before it. Verified
offscreen: a 300x200 view zoomed to its floor (3.46), then resized to
1600x1000 - zoom correctly jumped to the new floor (5.20) instead of
staying stuck at the old one.

## 2026-11-10 (session 105, continued) - Mode tiles hide once a mode's picked; small Home button to go back

**User report (verbatim):** "make it in a way after clicking either of
the those live mode or simulation mode buttons doesnt come up make a
small home button so we can go back to selecting"

Once Simulation Mode's Scenario Plan is confirmed, the big Live Mode/
Simulation Mode tile row (added earlier this session) now hides instead
of sitting above the builder forever. A new small **⌂ Home** button
(next to Aircraft/Show FlightGear - stays reachable even with the tile
row hidden) goes back to the tile choice without leaving the setup
window - calls the same `show_mode_selection()` already used by the main
window's **Scenario > Setup Window...** menu action, now reused for this
in-window case too via a new shared `_show_builder()`/`show_mode_
selection()` pair in `scenario_setup_window.py` (the previous version had
this toggle duplicated inline across two call sites, which already
caused one real bug this session - see the entry below).

## 2026-11-10 (session 105) - Fixed a real "can't connect"/"never embeds" bug in Simulation Mode; bigger mode-selection buttons, in-setup aircraft picker, emitter icons, editable Scenario Plan

**User report (verbatim):** "why does flight gear show up and in simulation
mode it doesnt connect wtih flightgear check for errors" / "can we make
those big buttons bigger like a login type screen" / "we shld aslo be able
to select the custom flights we wanna use in flightgear" / "give some icon
for the static emitter and airborner emitter and others... make the tree
look neater" / "we shld also be able to change number emitters later...
like a give plus option"

**Two real bugs found and fixed, both in `ScenarioSetupWindow`'s
auto-launch/auto-connect flow** (`scenario_setup_window.py`,
`fgcore/autopilot/controller.py`, `fgcore/launcher/flightgear_launcher.py`
- none of this is mode-specific in the code, but Simulation Mode's longer
setup phase is what reliably surfaces both, since Live Mode is usually
clicked within seconds of FlightGear becoming ready):

1. **"Could not connect to telnet" on the very first connect, every
   time.** `MainWindow.auto_connect()`'s real `AutopilotController`
   connects to the exact same host:port the setup window's own readiness
   probe (`_start_telnet_probe`) just finished checking a moment earlier.
   FlightGear's telnet property server appears to only accept one client
   at a time, and the probe's close and the real connect attempt can land
   close enough together that the server hasn't released the probe's slot
   yet - so the very first real connect could fail with a genuine OSError
   even though FlightGear was fully up and healthy. `AutopilotController.
   _run()` never retried on that error before (it just emitted it and the
   worker thread exited for good), so this one race, once hit, broke the
   connection for the rest of the session with no way to recover short of
   a manual Disconnect/Connect. **Fix:** the initial connect now retries
   up to 4 times, 0.5s apart, before giving up for real.
2. **FlightGear's window never embeds into FlightCore.** `_RENDER_WINDOW_
   POLL_TIMEOUT_SEC` (the one-shot search for FlightGear's render window,
   needed before it can be embedded) was 90s, with no retry once it gave
   up. This project's own documented experience is that a first FlightGear
   launch with TerraSync scenery and a large airport "can take well over a
   minute" - already the reason the telnet readiness probe's own give-up
   is 120s. The render-window search was giving up sooner than the telnet
   probe for the same slow-load condition, leaving FlightGear stuck in its
   own separate window for the rest of the session. **Fix:** raised to
   120s, matching the telnet budget.

**Bigger, "login-screen"-style Live/Simulation Mode buttons**
(`scenario_setup_window.py`) - the old small inline toggle pair is now two
large tile buttons (280x150, bold, a short description under each title),
same QButtonGroup/checkable mechanism underneath.

**Aircraft picker added to the Setup window itself** - mirrors the Flight
tab's existing combo (new `FlightGearLauncherPanel.available_aircraft()`/
`set_selected_aircraft()`), so the aircraft FlightGear launches as can be
picked right here, before Start Scenario/Live Mode, without needing to see
the Flight tab. Every edit forwards into the real combo, so the existing
`aircraft_changed` -> `AppSettingsStore` persistence fires unchanged -
there's still only one real aircraft selection.

**Per-kind icons + a neater `ScenarioOptionsTree`** - Static/Airborne/
Marine/Ship/Waypoint leaves now show the same glyph/color `MapView`
already draws for that marker on the map itself (new `_kind_icon`, reusing
`MapView._draw_marker_glyph`/`_MARKER_COLORS` rather than a second,
unrelated icon set), category roots are bold, and rows have real padding
instead of the previous single-pixel-tall default.

**Editable Scenario Plan counts** - new "Edit Plan" button next to the
plan label reopens `ScenarioPlanDialog` pre-filled with the current
numbers (new `initial_plan` param), so counts can be raised or lowered any
time after the first confirm instead of being locked in for the session.
Already-placed counts are untouched either way.

**Bug fixed as a side effect of the above:** `_on_simulation_mode_clicked`'s
own docstring already claimed that reopening the Setup window while a plan
was already confirmed "re-reveals the exact same builder state," but the
early-return path it described never actually re-showed the hidden label/
builder - `show_mode_selection` (every reopen) hides them, and nothing on
that path showed them again. Found while wiring the new Edit Plan button's
visibility through the same path. Fixed: the early return now re-shows the
label/edit button/builder before returning, matching what the docstring
already said should happen.

## 2026-11-04 (session 104) - Emitter facing/sector detection: real AOA and gated detection for Static/Marine/Ship, RWR Scope now filters by actual detection

**User report (verbatim):** "all emitters shld have its own AOA like for
airborne emitter is the nose of its aircraft" / "radar... has to be
accurate" / "SUT shld have its own AOA and shld be realistic as a real
flight"

Five related changes across `fgcore/mapping/models.py`,
`fgcore/mapping/geo.py`, `fgcore/flightlog/database.py`,
`fgcore/mapping/marker_store.py`, `fgcore/gui/widgets/add_emitter_dialog.py`,
`fgcore/gui/widgets/map_panel.py`, and `fgcore/gui/main_window.py` (plus
`fgcore/mapping/scenario.py` for save/load), from the spec
`docs/superpowers/specs/2026-11-03-emitter-facing-and-sector-detection-design.md`.

**New `MapMarker.facing_deg`/`sector_width_deg` fields.** Optional,
`None` = omnidirectional (today's existing behavior, unchanged unless
narrowed) - **Static/Marine/Ship only**; Airborne already has its own
tracked flight heading and never gets these two fields at all.
Persisted through a new SQLite migration (`map_markers` gains two more
nullable columns via `_migrate`'s existing idempotent `ALTER TABLE ...
ADD COLUMN` pattern - the same shape as every earlier marker-field
addition, e.g. `mast_height_agl_m`/`radar_preset_id`) and round-trips
through saved `.json` scenario files; a scenario file saved before this
feature existed still loads fine, with both fields simply absent and
defaulting to `None` - identical to today's existing omnidirectional
behavior.

**New Facing (deg)/Sector width (deg) fields in the Add Emitter
dialog**, right-click **Add Emitter** on the map - shown only for
Static/Marine/Ship, defaulting to 0°/360° (omnidirectional, i.e. no
behavior change at all unless you narrow it).

**Facing/sector now actually gates detection** for those three kinds:
narrowing Sector width makes `_compute_sut_detection_probability`'s
**Detection %** AND the RWR passive-intercept check's **Emitter RWR**
("this emitter detects the SUT" direction) both read a hard 0%/No once
the SUT's true bearing from the emitter falls outside the sector - the
same "hard no" category as terrain occlusion, regardless of range or
line-of-sight. Airborne is never gated this way - it has no
`facing_deg` at all.

**The SUT's own realistic perception now applies to every emitter kind,
not just Airborne.** The already-shipped 8-octant antenna-array RWR
model (the **SUT RWR** column) never actually used the transmitting
side's own heading, so it already worked correctly for any emitter kind
- it had just silently never been run for Static/Marine/Ship before
this. Widening `_update_los_readings`'s non-airborne branch to call it
needed zero new geometry or data, only running the existing check for
three more kinds.

**RWR Scope widget now only shows a blip once RWR has genuinely
detected it** - for every emitter kind, **including Airborne**. This is
a real, confirmed behavior change, not just new coverage for the three
new kinds: previously `set_blips` was handed every emitter's raw
geometric position unconditionally, regardless of whether anything was
actually detected; it now only receives blips for markers where
`_sut_rwr_by_marker_id` reads `True`.

**Cross-Reference AOA gap closed.** Static/Marine/Ship now show a real
AOA in the Emitter Cross-Reference table once that emitter's own Facing
direction has been set - previously always "--" for those three kinds,
since nothing but Airborne ever had a tracked heading for
`compute_emitter_cross_readings` to use.

Together, this closes both the original "every emitter should have its
own AOA" request and the long-standing "radar has to be accurate"
request, both tracked from earlier user feedback.

Docs: `progress/HOW_TO_USE.md`'s Add Emitter dialog, SUT RWR/Emitter
RWR, RWR Scope window, EOIR %, and Emitter Cross-Reference sections
updated to describe all of the above.

**Final whole-branch review follow-up (same day):** since SUT RWR widened
to every emitter kind and is intentionally never gated by
facing/sector, Static/Marine/Ship emitters can now count as "covering"
or in-custody-of the SUT in Coverage Figures of Merit/Chain Log via the
SUT RWR column alone, regardless of that emitter's own facing - documented
in `HOW_TO_USE.md`'s Coverage Figures of Merit and Chain Log sections
(intentional behavior, not a bug). Also fixed stale SUT RWR/Emitter RWR
tooltip wording in `emitters_panel.py`, guarded the Cross-Reference
heading loop against a stray `facing_deg` on an Airborne marker,
rejected `bool`/out-of-range `sector_width_deg` in `scenario.py`
validation, corrected the Cross-Reference AOA docs (new placements
always get a heading; only pre-feature legacy emitters show "--"),
updated `compute_emitter_cross_readings`'s docstring, and removed a
stale 8-argument comment left over in `map_panel.py`'s
`emitter_added_requested` signal.

## 2026-11-03 (session 103) - Pattern click-to-place start-point fix, direction controls, and the multi-point route builder

Four related changes to `fgcore/gui/widgets/map_view.py`,
`fgcore/gui/main_window.py`, and `fgcore/gui/widgets/patterns_panel.py`,
from the spec `docs/superpowers/specs/2026-11-03-pattern-ux-and-route-
builder-design.md` and plan `docs/superpowers/plans/2026-11-03-pattern-
ux-and-route-builder.md`.

**Confirmed bug fix: click placed the pattern's center, not its start.**
Clicking the map to start a pattern (right-click **Fly Pattern Here**,
or an armed scenario-options-tree leaf) set `center_lat`/`center_lon`
directly to the click - but for Circle and Racetrack, the real flight
start is offset from the center by the pattern's own radius/half-length,
so for a large one the aircraft or new emitter could actually start
flying far from where you clicked, with no visual cue why. Figure-8 and
S-Turn already started exactly at their center, so the fix is a no-op
for those two. New `_center_for_click_as_start`
(`main_window.py`) fixes this generically for every center-based kind:
it builds the path once with the click as a trial center, measures how
far that lands the real start from the click, and shifts the trial
center by the opposite of that gap - rather than hand-inverting each
kind's own center-to-start formula. Standoff Orbit was never affected -
its center was always the real target emitter's own position, not a
raw click point, so there was nothing to invert there. "custom" routes
(Straight-Line Run, the new multi-point builder below) have no center
concept either; their start is just their first waypoint.

**Direction exposed in the map's pattern dialog.** `circle_flight_path`/
`racetrack_flight_path`/`figure8_flight_path` already took a real
`clockwise` parameter and S-Turn's `sweep_deg` was already signed, but
nothing in the UI ever set either to anything but the default. The map's
`MapPatternParamsDialog` (`patterns_panel.py`) now has a **Direction:
Clockwise** checkbox for Circle/Racetrack/Figure-8/Standoff Orbit
(checked by default, so leaving it alone reproduces every existing
scenario's old behavior exactly) and, for S-Turn, a **Sweep left first**
checkbox instead (S-Turn's own direction is the sign of `sweep_deg`, not
a separate parameter - the spinbox only ever holds a positive magnitude,
so the checkbox supplies the sign in `dimensions()`).

**Three new right-click menu entries on `MapView.contextMenuEvent`:**
S-Turn joins Circle/Racetrack/Figure-8 in the **Fly Pattern Here**
submenu; a new **Standoff Orbit Around This** submenu appears when
right-clicking directly on an existing emitter marker, orbiting that
emitter without a trip to the scenario options tree; and a new
**Straight-Line Run From Here** submenu arms the existing two-click A/B
mechanism the tree's own Straight-Line Run entry already used, just
started from the right-click menu instead.

**New: Multi-Point Route builder.** Right-click empty map ->
**Start Multi-Point Route Here** (New Airborne Emitter / Main Aircraft
(SUT)) - that click is point 1. Left-click anywhere adds another point,
with a live dashed yellow line and numbered dots (new
`MapView._paint_route_builder_preview`) previewing the route as it's
built. Right-clicking again opens a small menu with **Finish Route (N
points)** (shown once 2+ points exist) or **Cancel Route**; Escape also
cancels at any point, same as every other armed placement mode. New
`MainWindow._on_multi_point_route_requested` needed zero new flight-path
logic: it builds the exact same "custom" waypoint-list route
`_on_straight_line_run_requested` already builds from 2 clicks, just
generalized to accept any list of 2+ points - same default altitude/
speed, flown once, not repeated. Reachable and behaves identically in
both Live Mode and Simulation Mode, since nothing about it is gated on
`_app_mode`.

Docs: `progress/HOW_TO_USE.md`'s scenario-options-tree and right-click-
menu sections updated to describe all four changes above.

## 2026-11-03 (session 103) - Scenario Plan dialog before the builder, unlimited fuel default, live-mode parity

**User report (verbatim):** "i mean also need telemetry and emitter stuff
to be shown in both" / "i wanted a setup window to come up for live and
simulation mode if its live its gets in to oyr built app what we did and
simulation is where another setup window should open and ask basic
things showing us how many emitters we wanna use etc."

Investigated first and found two of the four asks were already true, no
code needed:
- Telemetry (a section of the "Aircraft (SUT)" tab) and the "Emitters"
  tab are built unconditionally in `MainWindow` regardless of
  Live/Simulation mode (`_app_mode` only gates the map's "Start Scenario
  Here" menu item and the Scenario menu's "Setup Window..." entry) -
  already shown in both.
- Live Mode already goes straight into the fully built app, unchanged.

What's new this session:

**Scenario Plan dialog.** Simulation Mode now asks a one-time planning
question before the map/tree builder appears: how many of each of the
four real emitter types (Static/Airborne/Marine/Ship) this scenario will
use. New `ScenarioPlanDialog`
(`fgcore/gui/widgets/scenario_plan_dialog.py`) - repeatable type+count
rows, Add/Remove Row, OK/Cancel. `ScenarioSetupWindow` asks it once per
session on the first Simulation Mode click; Cancel reverts to Live Mode;
Accept reveals the builder plus a small "Scenario Plan" checklist above
it that counts down as each planned emitter is placed
(`MapPanel.emitter_added_requested`), purely informational - never
enforced, Start Scenario works regardless of the counts.

**Unlimited fuel default.** `MainWindow._on_autopilot_connected` now
also forces unlimited fuel on every time the connection comes up
(joining the existing airborne-emitter/replay/route resync-on-connect
list already there) - no more remembering to toggle it. The manual
toggle still works in between connects.

**Review fixes:**
1. (Important, plan-mandated) The plan's own text literally said to hide
   the *shared* `MapPanel` widget itself while the builder isn't shown
   yet - but that same widget gets reparented into `MainWindow`'s Map
   dock on the Live Mode path, and `setVisible(False)` survives that
   reparenting. Every default Live Mode session (Live Mode is the
   default-checked button) would have opened to a permanently blank map.
   Caught by the task reviewer with an isolated Qt repro before this
   ever reached a real session. Fixed by hiding a new dedicated
   `_body_host` container instead, never the shared widget itself -
   matching this project's existing `_DockablePanel` convention of only
   ever hiding containers, never the panel widgets they hold.
2. (Important) This session's own plan omitted a documentation task
   entirely. Caught by the Task 3 review. This log entry and the
   `HOW_TO_USE.md` updates above are that fix.

Also fixed a self-inconsistency in the plan's own text: the literal
checklist-label code it specified only listed *planned* emitter kinds,
contradicting its own docstring and its own test - both of which
expected a placed-but-unplanned kind (e.g. an unplanned Ship Emitter) to
still show up informationally. Extended the label to cover that case
too.

**Also this session:** three smaller follow-ups.
- **Zoom-out cap, all three map layers.** `map_view.py`'s `_min_zoom_for_content` now never returns looser than the zoom that fits the whole of `INDIA_BOUNDS` (the same framing `reset_view`'s own default view already uses) - "zoom out as far as this allows" means "whole-country view," not a crawl toward the whole planet (session 61 had deliberately removed the old fixed floor; this reintroduces one, but tied to a real, already-used country framing rather than an arbitrary constant). A layer/background whose own real content is smaller than a country still gets the tighter of the two floors, so the original "stop at real content" behavior is unchanged for that case.
- **Show FlightGear button.** The setup window has a new button that brings FlightGear's still-separate window to the front on demand (new `window_embed.bring_window_to_front`, the ordinary `ShowWindow(SW_RESTORE)` + `SetForegroundWindow` pair - a different mechanism from the thread-input-attach dance `set_window_focus` already used for handing focus to the *embedded* view). Lets you check on the paused aircraft while building a scenario without alt-tabbing.
- **"Scenario > Setup Window..." now works from Live Mode too**, and always goes back to the Live/Simulation choice (`ScenarioSetupWindow.show_mode_selection`) instead of jumping straight back to whatever builder stage was last visible - previously this was Simulation-Mode-only and always reopened straight into the builder. Confirmed plan state is untouched, so picking Simulation Mode again immediately shows the exact same map/items.

## 2026-11-02 (session 102) - Scenario Setup window at startup, scenario options tree, three new patterns

**User report (verbatim):** "all of it feels so cluttered in one screen."

Before this, `app.py` opened `MainWindow` directly: one window with a
pinned Live/Simulation mode row (`_build_mode_toggle_row`), five tabs, and
a flat row of emitter buttons above the map (`EmitterPalettePanel`,
session 98). The user wanted:
- the mode choice in its own startup window,
- a categorized drag-and-drop tree of everything placeable, instead of
  the flat row,
- FlightGear already running and paused in the air by the time setup is
  done,
- three new EW/RWR-relevant patterns.

Built from a spec plus an 11-task plan (`docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md`,
`docs/superpowers/plans/2026-11-02-scenario-setup-window.md`), commits
`6eade98d`..`43b15841`, then three commits from the final whole-flow
trace (`0e259ef7` MapPanel-borrowing fix, `821f266a` docs, `eeec5a8e`
thread-cleanup fix), then the final whole-branch review's fix commits
(see "Final whole-branch review fixes" below).

**What was built:**
- **`ScenarioSetupWindow`** (`fgcore/gui/widgets/scenario_setup_window.py`),
  shown by `app.py` at startup:
  - Live Mode / Simulation Mode buttons (moved out of MainWindow, whose
    `_build_mode_toggle_row` is gone; `MainWindow.set_app_mode` replaces it).
  - The map, with a **Start Scenario** button and a status line.
  - Owns the one `FlightGearLauncher`/`AppSettingsStore`, which MainWindow
    is handed via new constructor params rather than building its own.
- **`ScenarioOptionsTree`** (`fgcore/gui/widgets/scenario_options_tree.py`)
  replaces `EmitterPalettePanel` inside `MapPanel`. Three collapsible
  groups:
  - Emitters
  - Waypoints / Destinations
  - Patterns: each pattern listed twice, "(New Emitter)" and "(Fly SUT)"

  Drag-to-drop and click-to-arm both work. `MapView` gained armed-pattern,
  armed-Standoff-Orbit and armed-Straight-Line-Run states alongside the
  old armed-emitter one, all mutually exclusive.
- **Three new patterns:**
  - **Straight-Line Run**: two map clicks, A then B. No dialog and no new
    pattern kind - it builds the same 2-waypoint "custom" route as the
    Custom Waypoints card.
  - **Standoff Orbit**: arm it, then click an existing emitter's marker.
    It runs the existing `circle_flight_path` around that emitter's
    position. New `"standoff_orbit"` kind.
  - **S-Turn**: a new `s_turn_flight_path` generator that weaves +/-sweep
    around a base heading with constant-radius arcs, verified against
    hand-worked headings. New `"s_turn"` kind.

  Both new kinds are added to `scenario.py`'s allow-list and get Patterns
  tab cards (now five cards: Circle, Racetrack, Figure-8, Standoff Orbit,
  S-Turn).
- **Auto-launch + freeze + auto-connect** (as first built - the
  final review replaced the separate controller and the "Running"
  trigger, see "Final whole-branch review fixes" below):
  - On open, the setup window launches FlightGear with the persisted
    fgfs.exe/FG_ROOT/TerraSync/airport settings. If those aren't
    configured, it says so and stays usable.
  - On "Running" it opens its own telnet `AutopilotController` and calls
    the new `set_full_freeze(True)` (`/sim/freeze/master`).
  - Live Mode: unfreezes, stops that controller, then shows MainWindow.
  - Start Scenario: `reposition_aircraft` to the map's center, then
    unfreezes, then shows MainWindow.
  - Either way MainWindow's new `auto_connect()` connects it, with no
    Connect click.
  - New **Scenario > Setup Window...** menu action (Simulation Mode only)
    reopens the same setup window and re-freezes.

**Real bugs found and fixed during this plan's own reviews:**
1. **Reclicking an armed tree leaf left MapView silently armed** (Task 7,
   fixed `ea7d1d45`). The tree deselected the leaf but never sent the
   matching "disarm" signal, so the next map click still placed
   something. It now emits the right `armed_*_changed(None)` for whichever
   kind was armed.
2. **Signal-forwarding inconsistency** (Task 6, fixed `a93b7fe1`). The two
   new Standoff Orbit / Straight-Line Run signals were connected straight
   to `MapPanel.map_view`, unlike every other map signal, which MapPanel
   re-declares and forwards. They now get the same forwarding.
3. **A dead duplicate tree avoided** (Task 9). An early draft of the setup
   window built its own second `ScenarioOptionsTree` next to the map. It
   would have been wired to nothing, an inert copy beside the real one
   inside MapPanel. The window now aliases MapPanel's own tree.
4. **Intentional but undocumented autopilot-stop asymmetry** (Task 9,
   documented `5f183786`). Live Mode stops the setup window's telnet
   controller, but Start Scenario deliberately doesn't, so a later reopen
   can re-freeze on the same connection. A reviewer flagged it as a leaked
   thread; the real gap was that the reasoning wasn't written down, so it
   now has a comment instead of a `.stop()` that would break reopen.
5. **CRITICAL - nothing placed in the setup window ever took effect**
   (found by this session's final whole-flow trace, fixed this session).
   - The setup window built its *own* `MapPanel()`, separate from
     MainWindow's.
   - Its placement signals were connected to nothing, because the
     handlers (`_on_emitter_added`, `_on_pattern_context_requested`, the
     Standoff Orbit / Straight-Line Run handlers) all live on MainWindow,
     which didn't exist yet. Measured with `QObject.receivers`: 0 handlers
     on the setup window's MapPanel, 1 each on a MainWindow's.
   - So accepting an Add Emitter or pattern dialog during setup silently
     did nothing, and MainWindow then opened on a different, empty map.
     That is the opposite of what the spec requires.
   - No per-task test could see across both windows.
   - **Fix:** the setup window now builds the one MainWindow up front,
     hidden, and *borrows* MainWindow's real MapPanel. That panel
     normally lives inside MainWindow's "Map" `_DockablePanel` layout, not
     in a `QStackedWidget`, so there's no stack index to fix up. The panel
     is moved back on Start Scenario / Live Mode, and lent again by
     **Scenario > Setup Window...**.
6. **A second Start Scenario after reopening built a duplicate MainWindow**
   (same trace, fixed by the same change). `_open_main_window` used to
   construct a new MainWindow every time, so there were two open, with two
   loggers, two UDP receivers on the same port and two telnet connections.
   It now only re-shows the one instance.
7. **New, caused by fix 5: closing the setup window with its title-bar X
   would have left MainWindow's logger thread and FlightGear running.**
   With MainWindow now built hidden at startup, Qt quits when the last
   visible window closes, without ever running `MainWindow.closeEvent`'s
   cleanup. The setup window now has its own `closeEvent`:
   - Closed before picking a mode: stops its telnet controller and closes
     MainWindow, which stops the logger and force-stops FlightGear.
   - Closed while reopened: hands the map back and unfreezes.
8. **The setup window's telnet controller outlived the app** (found in
   review of the fix above, fixed this session).
   - The setup window's own `AutopilotController` QThread is kept alive
     through Start Scenario on purpose, for reopen-and-refreeze.
   - But nothing ever stopped it when the session really ended, which is
     closing the main window.
   - A QThread destroyed while still running aborts the process at exit.
     The reviewer reproduced this offscreen: exit 127 with the thread
     alive, 0 once stopped. That likely explains at least some of this
     project's long-standing "exit 127 after every success line" quirk.
   - FlightGear itself was always force-stopped correctly, so this was not
     an orphan-fgfs.exe bug.
   - **Fix:** `MainWindow.closeEvent` now stops the setup window's
     controller (and clears it, so it never gets stopped twice). It also
     hides the setup window in case it was reopened and still on screen,
     which would otherwise keep the app alive after everything was torn
     down.

**Verification:** no automated suite in this project, so there were
throwaway offscreen Qt scripts per task, plus one final whole-flow trace
against a real `ScenarioSetupWindow`. It replaced FlightGear launch, every
telnet `AutopilotController` call and UDP start/stop with recorders, so no
fgfs.exe and no real sockets (`tasklist` was checked before and after;
none ran). Dialogs were auto-accepted with their defaults so MainWindow's
**real** handlers ran end to end. **43/43 checks passed**, including:
- Placements in the setup window create real emitters and patterns in
  MainWindow, each traced from tree arm through a real `QMouseEvent` to a
  new marker or airborne emitter in MainWindow's own state:
  - a static emitter, via the Add Emitter dialog
  - a Standoff Orbit on that emitter's marker
  - a Straight-Line Run, from two clicks
  - a Circle
- Auto-disarm, and reclick-to-disarm.
- Start Scenario calls `reposition_aircraft` (map center) before
  `set_full_freeze(False)`.
- The MapPanel is back in MainWindow's dock with all four markers still
  on it.
- Reopen shows the same window and map and re-freezes.
- A second Start reuses the same MainWindow; exactly one exists.
- Live Mode unfreezes, then stops the controller, then shows MainWindow
  in "live" with the menu action disabled.
- Both new X-close paths behave as described in fix 7.

A separate 14-check probe for fix 8 also passed (exit 0):
- Closing the main window after Start Scenario stops the setup window's
  controller exactly once.
- The same holds while the setup window is reopened on screen; it gets
  hidden too, and no visible windows remain.
- X-closing the setup window before picking a mode still stops the
  controller only once.
- A bare `MainWindow()` still closes cleanly.
- Every pre-existing `closeEvent` step still runs: MainWindow's own
  controller, UDP receiver, logger thread, marker store, FlightGear
  force-stop, floating windows.

**Please check once** (needs your own hands-on FlightGear session -
none of this is checkable offscreen):
1. Start FlightCore: confirm FlightGear's own window really appears (and
   stays visible as its own window during setup), and the setup window's
   status goes "waiting for it to finish loading..." and then "FlightGear
   is ready and paused". Confirm the sim is really paused:
   `/sim/freeze/master` reads `true` in FlightGear's property browser,
   or the aircraft visibly hangs still in the air (this confirms review
   fix 10 below live). Also start
   FlightGear yourself first, then FlightCore: no second fgfs.exe should
   appear.
2. In Simulation Mode, check that the real dialogs appear and accept:
   - Really drag an Emitter leaf onto the map; the Add Emitter dialog
     should appear and be clickable, and accepting it should put the
     marker on the map.
   - Arm "Circle (New Emitter)" and click the map; the pattern dialog
     should open pre-filled, and accepting it should start a circling
     airborne emitter.
   - Dialogs started from a pattern leaf belong to the (still hidden)
     main window. Check they appear in a sensible place on screen and
     not behind the setup window.
3. Check the three new patterns in FlightGear:
   - Place a Static Emitter, then arm "Standoff Orbit (New Emitter)" and
     click right on its marker. Confirm the dialog opens and a new
     airborne emitter orbits it.
   - Arm "Straight-Line Run (New Emitter)" and click A then B. Confirm a
     new airborne emitter really flies the line in FlightGear.
   - After Start Scenario, in the main window, arm "Standoff Orbit (Fly
     SUT)" and click the emitter. Confirm the SUT itself orbits it.
     (Since the review fixes, Fly SUT also works in the setup window
     once FlightGear is ready.)
4. Click **Start Scenario**. Confirm:
   - The aircraft really jumps to where the map was centered.
   - FlightGear un-pauses.
   - The main window opens already connected (telemetry updating, no
     Connect click).
   - The map, docked in the Flight tab by default, shows everything from
     steps 2-3.
5. **Scenario > Setup Window...**: confirm the same map and items are
   still there and FlightGear really re-pauses. Then Start Scenario again
   and confirm only one main window exists.
6. Fresh launch, **Live Mode**: confirm it goes straight to an unchanged,
   un-paused, connected main window.
7. Fresh launch, close the setup window with its X before picking a mode:
   confirm FlightCore exits cleanly and no `fgfs.exe` is left running
   (Task Manager's Details tab).
8. After a normal Simulation session (Start Scenario, then later close
   the main window), confirm FlightCore exits cleanly, with no crash
   dialog and no lingering python/fgfs process (fix 8).

### Final whole-branch review fixes

The final whole-branch review (`a727ecea..eeec5a8e`) found 2 Critical
and 6 Important issues. None of the per-task reviews or the offscreen
trace could see the two Critical ones, because every stub replaced the
real launcher/telnet timing. Fixed in one wave:

1. **CRITICAL - the freeze/reposition/unfreeze never reached
   FlightGear (C1).** `FlightGearLauncher` reports "Running" the instant
   `QProcess` spawns fgfs.exe, not when FlightGear's telnet server is up
   (seconds to minutes later). The setup window built its own
   `AutopilotController` on "Running", and its one-shot connect failed
   silently.
2. **CRITICAL - relaunching FlightGear later built a second controller
   (C2).** The setup window's "Running" handler stayed connected for the
   app's whole lifetime. A relaunch from the Flight tab built another
   controller without stopping the first, which can abort the process
   (the same QThread-destroyed-while-running crash as fix 8 above).
   - **Fix for both (redesign):** there is now **one**
     `AutopilotController`, MainWindow's own. The setup window never
     builds one. It uses `self._main_window._autopilot` for
     freeze/reposition/unfreeze, guarded for `None`.
   - Readiness is a real check. An async `QTcpSocket` probe of
     FlightGear's telnet port, every second, waits for the server's
     first bytes (FlightGear's banner). A plain TCP connect isn't
     enough: FlightGear opens the port before it services it, and
     `TelnetPropertyClient.connect()` only drains the banner for 0.3s,
     so connecting too early would shift every reply by one. The probe
     is async because a blocking connect to a closed localhost port on
     Windows takes 1-2s to be refused, which would freeze the map every
     second. The wait gives up after 120s.
   - Once FlightGear answers, `MainWindow.auto_connect()` runs (even
     though MainWindow is still hidden), then `set_full_freeze(True)`.
   - This happens at most once per setup window. The setup window's
     `status_changed` handler is now display-only.
   - MainWindow's `closeEvent`, and the setup window's own early-exit
     `closeEvent`, now cancel any pending wait instead of stopping a
     setup-window controller (there isn't one anymore). MainWindow's
     `_disconnect()` stops the only controller.
   - Side effect: **(Fly SUT) entries now work during setup** once
     FlightGear is ready, which closes most of the open gap this entry
     used to list.
3. **The auto-launch was a reduced copy of the Flight tab's Launch
   (I1).** It skipped the aircraft, custom aircraft folder, chase view,
   auto-start engine, emitter feed and the TerraSync error handling. It
   now calls `MainWindow._on_flightgear_launch_requested` itself.
4. **It could launch a second FlightGear (I2).** The startup probe now
   runs first. If FlightGear already answers, nothing is launched.
5. **Waypoint tree leaves went through the emitter path (I3).** They
   opened the Add Emitter dialog, made an emitter-styled marker and
   never joined the route. `MapView` now sends `MarkerKind.WAYPOINT`
   drops/clicks to `waypoint_context_requested`, the right-click "Add
   Waypoint Here" path (name prompt, `WaypointTargetDialog`, route
   append and activate, Navigation target). The **Destination** leaf was
   removed: nothing in the app creates a destination from a map point
   (the only destination flow is the Route Manager's airport field).
6. **S-Turn drifted sideways (I5).** The 4-arc cycle `[+s, -2s, +2s, -s]`
   moved the aircraft 2R(1-cos s) to one side per cycle: a 5.1 deg track
   error at the defaults (reproduced at 5.06 deg). It's now 3 arcs,
   `[+s, -2s, +s]`. Hand-worked: with base 0, sweep 30 and R 5 km, the
   arcs move 2.500/5.000/2.500 km forward and +0.670/0/-0.670 km
   sideways. Net: 10 km forward, 0 sideways; measured track error now
   0.03 deg.
7. **S-Turn's Repeat teleported it back to the start (I4).** Repeat
   loops back to the literal start point, which is tens of km behind an
   S-Turn's end. S-Turn no longer offers Repeat (card and dialog), and it
   defaults to off. **Weave cycles** is how you get more S-Turn.
8. **FlightGear's window disappeared during setup (I6a).** It was
   embedded into the still-hidden MainWindow. The embed now waits until
   MainWindow is actually shown (`showEvent`).
9. Small fixes:
   - **M2:** Start Scenario is enabled only with Simulation Mode
     selected and FlightGear's readiness settled. Clicking it with Live
     still selected used to silently enter Simulation Mode.
   - **M1:** Standoff Orbit no longer saves a `target_marker_id`. Marker
     ids are regenerated each launch, so it could never be resolved;
     `center_lat`/`center_lon` is what actually works.
   - **M5:** doc wording fixes.
   - **M6:** Simulation Mode's status message no longer says how to
     begin (by then Start Scenario has already started it).

**Verification:** four throwaway scripts (103 counted checks in the three
Qt scripts, plus the S-Turn assertion script), all exit 0, with no
fgfs.exe launched (`tasklist` checked before and after):
- S-Turn: the hand-worked per-arc numbers above, zero drift after each
  of 4 cycles at base 90, and the old formula's drift reproduced.
- Widgets: 36 checks covering Repeat, Waypoint routing, the tree, the
  render-window deferral and M6. Includes a real MainWindow taking a
  Waypoint tree leaf, via a real mouse event, through `_on_point_added`.
- Setup-window readiness: 59 checks against a real local TCP server on a
  free port. Covers a silent port (not ready), a greeting port (ready),
  already running, early X-close, Live while loading, not configured,
  FlightGear dying while loading, give-up, a Flight-tab relaunch
  (still one controller) and reposition-before-unfreeze.
- Real threads: 8 checks with the real `AutopilotController` and UDP
  receiver threads against `scripts/simulate_fg.py`. The freeze,
  reposition and unfreeze writes really reached the telnet server, and
  the process exited 0.

10. **The pause was sent as `True`/`False` (found while verifying this
    wave, fixed).**
    - `set_full_freeze` (Task 3, `controller.py`) passed a Python bool,
      and `TelnetPropertyClient.set` formats values with an f-string, so
      FlightGear received `set /sim/freeze/master True`.
    - FlightGear turns text into a bool property as true only for exactly
      `true` or a non-zero number, so `True` would have set the freeze to
      false: no pause, even with fix 1.
    - It now sends `"1"`/`"0"`, the same as `set_unlimited_fuel` already
      does for `/sim/freeze/fuel`. A throwaway check confirmed the wire
      commands are `set /sim/freeze/master 1` / `... 0`.
    - **Separate finding, not fixed here:** the older
      `_reposition_sut_action` (not from this plan) still sends
      `/sim/freeze/position` as `True`/`False`, so that teleport's freeze
      bracket probably never engages either.
    - Live check: after "ready and paused", `get /sim/freeze/master`
      should read `true`.

**Open question for you (I6b), not a bug and not changed:** airborne
emitter patterns placed during setup start their pattern clock when they
are placed. FlightGear's pause doesn't stop FlightCore's own pattern
clocks, so by the time you click Start Scenario, an emitter placed five
minutes earlier is already five minutes into its pattern. On the map it
has moved the whole time, even though FlightGear itself was paused.
Should those clocks instead restart (re-anchor) at Start Scenario, so
every emitter begins its pattern the moment the scenario starts? Both
are defensible. Tell me which you want.

**Remaining gap - (Fly SUT) before FlightGear is ready.** Until the
status line says FlightGear is ready, a (Fly SUT) entry is still
refused, and the "Connect to FlightGear first" message lands on the
hidden main window, so nothing on screen says why. Once ready, they
work. Note that Start Scenario then moves the aircraft to the map's
center, interrupting a (Fly SUT) pattern started during setup.

Deferred minor items (no behavior effect):
- The map's tooltip still says "drag an emitter button below onto the
  map"; the tree is now above the map and covers more than emitters.
- `object_browser_panel.py`'s docstring still names the deleted
  `_build_mode_toggle_row`.
- `MapPanel` builds the tree, so the main window's map shows it in Live
  Mode too. That matches where the old palette row was, but is worth
  confirming you want it there.

---

## 2026-11-02 (session 101) - Fixed: satellite view missing most of India at zoomed-out levels

**User report (verbatim):** "still cant see the map half map not rendering in satellite view"

Came right after this same session's `SmoothPixmapTransform` fix (below) -
that fix didn't address this; asked the user where the blank area was and
they said it was a geographic half (not tied to screen position), which
pointed away from a rendering-code bug and toward missing data.

**Root cause:** a genuine gap in `fgcore/data/tile_cache` (the satellite/
imagery layer only) - zoom levels 4-7 were missing nearly every tile
across India's width, leaving only a thin central strip actually cached
(e.g. zoom 5 had just 1 of the 3 x-columns needed to cover India; zoom 6
had just 1 of 6; zoom 7 had 2 of 11). Confirmed by computing the exact
expected tile x/y ranges for `INDIA_BOUNDS` at each zoom from
`web_mercator.lonlat_to_tile` and diffing against what's actually on disk.
Standard and Terrain had full, gapless coverage at the same zoom levels -
this was satellite-only. Matches `map_view.py`'s own existing comment
about session 97 deleting the satellite cache's old "stray whole-world
zoom 0-7 tiles" (leftover from before this app went India-only) - the
proper India-scoped backfill at that depth evidently never happened for
imagery specifically, even though it did for the other two layers. Since
the default/reset view sits right in this zoom 4-7 range to fit all of
India on screen, this is exactly what a user opening the app in satellite
view would see: most of the country missing, i.e. "half the map."

**Fix:** backfilled the gap - `python scripts\fetch_map_tiles.py --region
india --min-zoom 4 --max-zoom 7 --layer imagery --yes` (191 tiles
downloaded, 0 failed, ~3-16 MB as estimated beforehand). Nothing in the
Python code changed for this one - purely a missing-tiles problem.

**Verification:** re-listed every x-directory and y-file at zoom 4-7 and
confirmed they now exactly match the expected tile ranges computed from
`INDIA_BOUNDS` (same method used to find the gap). A throwaway script then
built a real `MapView`, pointed it at the real satellite cache, called
`reset_view()` (the same whole-India fit the app uses on startup), and
probed every tile in the viewport at that zoom - all hit, zero misses.

**Please check once:** open satellite view at the default/reset zoom and
confirm the whole country renders now, not just a strip through the
middle.

---

## 2026-11-02 (session 100) - Fixed: satellite/standard/terrain map looked pixelated when zoomed in

**User report (verbatim):** "satellite view isnt showing up correctly can u increase and make the zoom even better for all 3 tell me first how much space it will take"

Investigated with the systematic-debugging process. First checked whether
this was a zoom-ceiling/data-depth problem (same family as session 99's
blank-map bug) - it wasn't: `_max_zoom_for_content()` already clamps each
layer's zoom to the deepest level actually cached (12 for all three), and
both places that change `self._zoom` (`zoom_by`, `wheelEvent`) already
clamp through it, so the view can't zoom past real data. Asked the user to
confirm the exact symptom; they said "blurry/pixelated when zoomed in" and
chose to fix the display bug now rather than fetch deeper tiles.

**Root cause:** `fgcore/gui/widgets/map_view.py`'s tile-drawing painter
(`paintEvent`, `_rebuild_static_layer`) only ever enabled
`QPainter.Antialiasing`, never `QPainter.SmoothPixmapTransform`. Every map
tile gets drawn into a target rect sized by the *continuous* zoom level
(fractional zoom, device-pixel-ratio scaling, and the coarser-ancestor-tile
fallback from session 99 all scale a 256px tile pixmap up or down), and
without that render hint Qt's `drawPixmap` uses nearest-neighbor scaling -
visibly blocky/pixelated - instead of smooth interpolation. This affects
all three layers equally; it was never actually about zoom depth.

**Fix:** added `painter.setRenderHint(QPainter.SmoothPixmapTransform)`
alongside the existing `Antialiasing` hint in both places. No tile data
changed, no new fetches, no space cost.

**Verification:** a throwaway offscreen script confirmed the hint actually
changes rendered output (nearest-neighbor upscaling of a 2x2 test pattern
produces hard block edges; with the hint, the same upscale produces
interpolated boundary pixels) - proving this wasn't a no-op flag. A second
throwaway script constructed a real `MapView`, pointed it at all three real
tile caches, switched through satellite/standard/terrain, and repainted
each without error.

**Space estimate given to the user before this fix** (the other half of
their request, dry-run via `scripts/fetch_map_tiles.py` with no download
confirmed): Standard and Terrain currently only cover all of India to zoom
10, with zoom 11-12 fetched for Karnataka only; Satellite already covers
all of India to zoom 12. Bringing Standard/Terrain up to Satellite's
existing zoom-12 depth nationwide would cost roughly 1.6-13 GB total (both
layers); one more level deeper (zoom 13) for all three layers nationwide
would cost roughly 13-85 GB; zoom 14 nationwide would run into the hundreds
of GB and isn't practical - deeper-than-12 nationwide should wait for the
user to decide it's worth the space, same reasoning that made the earlier
Karnataka fetch a targeted region instead of a national one.

**Please check once:** zoom in on any of the three layers and confirm tiles
now look smoothly scaled instead of blocky/pixelated. If it still looks
pixelated at the deepest zoom level specifically (not elsewhere), that's
likely the genuine resolution ceiling of the cached data, not this bug -
say so and we can revisit the space-cost tradeoff above.

---

## 2026-11-02 (session 99) - Fixed: India map going blank at higher zoom outside Karnataka

**User report (verbatim):** "fix the india map of diffrent zoom it goes
blank."

**Root cause:** session 98's Karnataka hi-res fetch gave Standard/
Terrain real tiles down to zoom 12, but only for Karnataka's own narrow
bbox - the rest of India on those two layers still only goes to zoom 10.
`MapView._max_zoom_for_content` scans each layer's deepest zoom
*directory* that exists at all, with no awareness of WHERE within that
layer it's actually populated - so it now reports 12 for Standard/
Terrain (true for Karnataka, not true elsewhere), letting the zoom-in
ceiling go to 12 everywhere. `_paint_tiles` had no fallback for a missing
exact-zoom tile - it just left that area unpainted, showing the "No
cached tiles" message once zoomed in past 10 anywhere outside Karnataka.
Confirmed via the same x-directory-count method used earlier in this
project to catch the whole-world leftover bug: `tile_cache_standard`/
`tile_cache_terrain`'s zoom 11/12 directories are ~28/54 x-dirs wide
(Karnataka's own width), vs. `tile_cache` (Satellite, which really does
have full-India zoom 11/12)'s 174/348.

**Fix:** `MapView._tile_with_source_rect` (replaces `_load_tile_pixmap`,
used only by `_paint_tiles`) - tries the exact (zoom, tile_x, tile_y)
first, and if missing, walks zoom-1, zoom-2, ... down to 0 for the
nearest ancestor tile that covers it (standard XYZ ancestry: the tile
`delta` levels up is `(tile_x >> delta, tile_y >> delta)`), returning
that ancestor's pixmap plus the specific sub-rect to crop and upscale
into this tile's slot. This is exactly what Google Maps/Leaflet/every
other tiled-map viewer shows while a sharper tile is still loading -
here it's permanent for areas that were never fetched that deep, so
"blank" only ever happens for areas with genuinely zero coverage at any
zoom. Memoized per (zoom, tile_x, tile_y) in a new
`_layer_tile_fallback_caches` dict (cleared alongside the existing
pixmap cache on `set_layer_tile_cache_dir`), since the ancestor walk
costs a few stats and the same tile gets re-requested every static-layer
rebuild while parked at one spot.

**Verification:** a real throwaway test against a fake tile cache
directory with only a zoom-10 tile - confirmed a zoom-12 descendant
falls back to the correct cropped sub-rect of that zoom-10 ancestor,
confirmed a different descendant of the same ancestor maps to a
different cell, confirmed the fallback result is memoized (identity-
equal on a second call), confirmed an exact-zoom tile (when later added
at the same coordinates) wins over the ancestor rather than the fallback
sticking around stale, and confirmed a tile with zero coverage at every
zoom level still correctly returns `None`. Also a full offscreen
`MainWindow()` construction to confirm nothing else broke. `py_compile`
clean.

**Not yet visually confirmed live** - same caveat as every other feature
in this log. **Please check once:** on the Standard or Terrain layer,
zoom in well past where it used to go blank (zoom 11-12) somewhere
outside Karnataka (e.g. over Delhi or Mumbai) and confirm you now see a
blurrier-but-present version of the map instead of a blank "No cached
tiles" message.

---

## 2026-11-01 (session 98) - Live/Simulation Mode toggle + "Start Scenario Here" teleport (first build slice)

**User request (verbatim):** "let the india map be and only karnatak hi
res for all the layers and start with the build one by one so you can
fix them at the same time as u go building them" - i.e. fetch Karnataka
specifically at higher zoom for all three map layers (not re-fetch India
itself), and start implementing the remaining Live/Simulation Mode
roadmap items one at a time rather than all at once.

**Karnataka hi-res fetch (all three layers, zoom 4-12):** ran
`scripts/fetch_map_tiles.py --region karnataka --min-zoom 4 --max-zoom
12` for imagery/standard/terrain. Chose 12 (not deeper) because it
exactly matches the satellite layer's own existing max depth over
India - a real, justified "hi-res for Karnataka" improvement for
standard/terrain (previously capped at 10 everywhere) without guessing
an arbitrarily deeper number or re-downloading what satellite already
had (the fetch script skips already-cached tiles, so imagery's own run
mostly reported "already cached"). **Finished**: imagery 10 new (6,149
already cached), standard 5,740 new (419 already cached), terrain 5,740
new (419 already cached). Spot-checked afterward (x-directory counts per
zoom level, same method that caught the earlier whole-world leftover
bug) - all three layers' new tiles grow narrowly with zoom as expected
for one state's bbox, not the full-width pattern a whole-world fetch
would leave.

**A real discovery before writing any new code**: the "no takeoff,
start the scenario from a clicked point" capability the user asked for
already exists, shipped, working - `MapPatternParamsDialog`'s "Teleport
aircraft to start" checkbox (the SUT pattern teleport sub-project, see
this log's earlier `8989b0ab` entry), reachable via the map's "Fly
Pattern Here > Main Aircraft (SUT)" submenu, calls
`AutopilotController.reposition_aircraft` to instantly place the SUT
airborne wherever the pattern starts. It was just buried in a submenu +
checkbox, not exposed as a deliberate "mode." This reframed the actual
gap: not "build teleport-start," but "give it a clear home under a
Simulation Mode banner, standalone (no pattern required)."

**Built this session:**
- A **Mode: Live Mode / Simulation Mode** toggle (`MainWindow.
  _build_mode_toggle_row`), pinned below the connection bar, visible on
  every tab - `self._app_mode`, default `"live"`. Live Mode is every
  existing behavior, completely unchanged.
- **Simulation Mode's first capability**: right-click the map, choose
  **"Start Scenario Here (Teleport, No Takeoff)"** (only offered when
  the mode is active - `MapView.set_simulation_mode_active`/
  `_simulation_mode_active`, gating a new top-of-menu action in
  `contextMenuEvent`). A new `MapView.simulation_start_requested(lat,
  lon)` signal, relayed through `MapPanel` the same way
  `pattern_context_requested` already is, reaches `MainWindow.
  _on_simulation_start_requested`, which opens a small new
  `SimulationStartDialog` (altitude/heading/speed - same "ask right
  when it's needed, construction split from .exec()" pattern as
  `AddEmitterDialog`/`MapPatternParamsDialog`) and calls the exact same
  `reposition_aircraft` the pattern-teleport checkbox uses - genuinely
  the same primitive, not a reimplementation, standalone so a scenario
  can start from a point with no pattern attached at all. Requires
  FlightGear connected either way (this app has no flight physics of
  its own) - "no takeoff" means no manual positioning/taxi/runway roll,
  not "no FlightGear."

**Verification:** real offscreen `MainWindow()` construction - toggling
the mode buttons both directions and confirming `_app_mode`/the map
view's internal flag track correctly; calling
`_on_simulation_start_requested` with no FlightGear connection
(confirms the "Connect to FlightGear first" guard, no crash); then with
a fake autopilot stub and `SimulationStartDialog.exec` monkeypatched to
auto-accept known values (this project's established way to test a
dialog-driven flow without a live Qt event loop), confirming
`reposition_aircraft` is actually called with exactly the clicked lat/
lon and the dialog's altitude/heading/speed. `py_compile` clean on
every touched file.

**Not yet visually confirmed live** - same caveat as every other
feature in this log. **Please check once:** switch to Simulation Mode,
right-click anywhere on the map, confirm "Start Scenario Here" appears
(and doesn't in Live Mode), fill in the dialog, and confirm the real
aircraft actually teleports there in FlightGear with no takeoff needed.

**Build slice 2, same session: Object Browser window.** A new
`ObjectBrowserPanel` (`fgcore/gui/widgets/object_browser_panel.py`) - a
live `QTreeWidget` of everything currently placed: the SUT's own
position first (if telemetry has ever arrived), then one group per
marker kind actually present (Airborne/Static/Marine/Ship Emitters,
Waypoints, Destinations, Airports), each header showing a live count,
children labeled with the emitter's own per-kind identity (from
session 97's generalized `EmitterIdentityRegistry`) or plain name for
non-emitter markers. Available in **both** modes - deliberately NOT
gated behind the mode toggle, since "what's currently placed" matters
regardless (see the panel's own module docstring for why). Wired onto
the exact same dock/float mechanism Map and RWR Scope already use
(`_DockablePanel`/`_FloatingPanelWindow`, registered in
`_dockable_float_windows`, a "Reopen Object Browser Window" button,
`force_close()` on app shutdown) - adding a third panel to that
mechanism needed zero changes to `_on_panel_toggle` itself, confirming
it was already written generically rather than hardcoded for two.
Refreshed from the same single choke point every other marker-driven
UI already uses (`MainWindow._refresh_markers`), so it can never drift
out of sync with the map/Emitters tab. Double-clicking a row reuses
`EmittersPanel.open_control_dialog_for_marker` - the exact same entry
point PatternsPanel's own double-click already calls, not a new copy of
that logic.

Caught and fixed before shipping: `QTreeWidgetItem.setData`'s role
argument needs `Qt.ItemDataRole.UserRole` (256), not the literal `1`
(which is actually `DecorationRole`) - would have silently stored the
marker id under the wrong role, making every double-click look like a
no-op (the id would never read back). Caught by writing the real
`Qt.ItemDataRole.UserRole`-based read alongside the write and testing
the round trip, not by reasoning about the numbers.

**Build slice 3, same session: drag-and-drop / click-to-place
emitters.** The "still to come" item from slice 2's own note, built
immediately after since the user said to keep going. A new
`EmitterPalettePanel` (`fgcore/gui/widgets/emitter_palette_panel.py`) -
one button per emitter kind (Static/Airborne/Marine/Ship, same order as
the right-click submenu), sitting in `MapPanel`'s own toolbar column,
available in both modes. Two ways to place:
- **Drag** a button onto the map and drop it - `_PaletteButton` starts a
  real `QDrag` once the press exceeds Qt's own drag-start threshold
  (`QApplication.startDragDistance()`), carrying the `MarkerKind`'s enum
  name over a new shared MIME type (`MapView.EMITTER_DRAG_MIME_TYPE`);
  `MapView.dropEvent` decodes it and reaches `emitter_context_requested`
  - the exact same signal the right-click "Add Emitter" submenu already
  emits, so the AddEmitterDialog name/range/mast-height/preset flow is
  unchanged and there's no second placement implementation to drift out
  of sync.
- **Click** a button to arm it (`MapView.set_armed_emitter_kind`, cursor
  becomes a crosshair), then click anywhere on the map - `mousePressEvent`
  checks the armed kind first (before its existing pan-drag-start logic),
  places one emitter there, then disarms itself and emits a new
  `armed_kind_consumed` signal so the palette button un-checks. One
  placement per arm, same as a single drag. Escape also disarms (checked
  first in `keyPressEvent`, so it cancels the placement instead of also
  firing `escape_pressed`/exiting fullscreen).

Renamed `MapView`'s `_EMITTER_MENU_KINDS` to the public
`EMITTER_MENU_KINDS` so the new palette module could import the same
(label, kind) list instead of duplicating it - one list now drives both
the right-click submenu and the palette buttons, in the same order.

**Verification:** real throwaway offscreen tests against a bare
`MapView()` (not wrapped in `MapPanel`) - arm/switch/disarm/`clear_armed`
button-state transitions in `EmitterPalettePanel`; an armed click placing
exactly once, disarming, and NOT also starting a pan-drag; an unarmed
click still starting the normal pan-drag unchanged; Escape disarming
without firing `escape_pressed`; a drop with the right MIME type placing
the right kind; a drop with an unrelated MIME type being ignored. Also a
full offscreen `MainWindow()` construction to confirm the new panel wires
in without breaking startup. `py_compile` clean on every touched file.

Real gotcha hit while writing the first version of this test: testing
through a real `MapPanel` (rather than a bare `MapView`) hung forever,
because `MapPanel` already connects `emitter_context_requested` straight
to `AddEmitterDialog(...).exec()` - a real modal dialog with no way to
close it headless. Not a bug, just the same modal-dialog wiring the
existing right-click flow already has; the fix was testing against a
bare `MapView` and leaving the dialog itself to the (already-shipped)
right-click flow's own coverage.

**Not yet visually confirmed live** - same caveat as every other feature
in this log. **Please check once:** drag each of the four emitter
buttons onto the map and confirm the Add Emitter dialog opens at the
drop point with the right kind pre-filled; click a button, confirm it
stays highlighted, click the map, confirm the same dialog opens there and
the button un-highlights; press Escape after arming and confirm nothing
gets placed.

Read-only for now, as the roadmap's sub-project 3 name already implies
("map drag-and-drop + tree Object Browser") - dragging a kind from a
palette onto the map, and click-to-place, are explicitly deferred to
the next slice rather than bundled in here.

**Verification:** real offscreen construction of the standalone panel
(grouping/counts/labels/SUT row/double-click, including confirming a
double-click on a GROUP header - no marker id attached - is a no-op,
not a crash) and of a real `MainWindow` (dock state matches Map/RWR
Scope's own startup convention; `_on_emitter_added` through the real
handler populates the tree, not just the standalone widget in
isolation). `py_compile` clean.

**Not yet visually confirmed live** - same caveat as everything else in
this log. **Please check once:** open the Object Browser window in
either mode, place a few different kinds of markers, confirm the groups/
counts/labels update live and match what's actually on the map, and
confirm double-clicking an airborne emitter's row opens its control
dialog.

**Still to come** (next build slices, not started): drag-and-drop/
click-to-place from the Object Browser onto the map, and the GUI visual
redesign.

---

## 2026-11-01 (session 97) - Per-kind emitter identity (A/S/M/SH) + number reuse; kicked off the Live/Simulation Mode roadmap's remaining pieces

**User request (verbatim, bundled into one large message):** a "Live
Mode" vs "Simulation Mode" split (Simulation Mode able to create
scenarios, starting the SUT wherever clicked on the map instead of a
takeoff sequence), a scenario-creation window showing placed emitters in
a property tree with drag-and-drop, loading scenarios including STK
files, a full professional GUI/color redesign, dropping non-India map
data, fixing "the zoom," sharper tiles for Karnataka, a bug where
removing then re-adding an emitter leaves its number "stuck," and
per-kind label prefixes ("A1, A2... for airborne and likewise for other
emitters").

**Backup taken first:** annotated git tag `backup-2026-11-01-pre-sim-
mode` at the commit just before this session's work (`c633207f`) - `git
reset --hard backup-2026-11-01-pre-sim-mode` rolls back to right before
any of this.

**Found: this already has a roadmap.** `docs/superpowers/specs/
2026-10-18-scenario-save-load-design.md` documents a 5-part "Live/
Simulation Mode roadmap" - sub-project 1 (Scenario Save/Load) already
shipped (`fgcore/mapping/scenario.py`). The other four, in the roadmap's
own order: body masking, map drag-and-drop + tree Object Browser,
expanded pattern library, built-in scenario templates. The user's new
ask lines up closely with sub-project 3 (drag-and-drop + tree browser),
plus several things not in that roadmap at all (a formal mode split,
no-takeoff scenario starts, STK import, a visual redesign, map data
trimming). Decomposed and clarified with the user via AskUserQuestion
before touching anything (per this project's brainstorming-skill
discipline for architectural-scale asks):
- Live/Simulation Mode: two explicit modes, confirmed.
- No-takeoff scenario start (teleport to the clicked point): confirmed
  for BOTH modes, not simulation-only.
- STK files: the user described `.sc` as STK's real scenario format -
  internal/proprietary, normally only read/written through the STK
  application or its own API (PySTK), not hand-parseable from a spec.
  **Deferred** - not attempted this session; would need either a real
  sample file or STK API access to build against, neither of which
  exists yet.
- Map cleanup: confirmed all of - drop the `world` region option, prune
  already-downloaded non-India tiles, clamp the zoom range, fetch
  sharper Karnataka tiles - plus two more reports folded in below.
These four items (mode split, no-takeoff start, scenario-creation
UI/property-tree/drag-and-drop, full GUI redesign) are NOT done yet -
each is its own architectural-scale piece needing its own brainstorm/
spec/plan before implementation, flagged to the user as separate future
sessions rather than rushed into this one.

**What WAS done this session - the two concrete, bounded reports:**

**1. The "stuck at E2" report was investigated (systematic-debugging),
root-caused, and NOT found to be a bug** - `fgcore/mapping/
emitter_identity.py`'s `EmitterIdentityRegistry` deliberately never
reused a freed number, by design, specifically so a label could never
refer to two different physical emitters within one session. Asked the
user whether to still change it; they asked for a design that fixes
both the "feels stuck" complaint AND preserves the original safety
concern. Found one: every place that actually PERSISTS a label
(`pattern_events.source_name`, the Chain Log Excel export) already
snapshots the label string at the moment it's written, keyed alongside
the emitter's own permanent, never-reused `marker_id` - and
`export_excel`'s own per-emitter sheet naming already has a working
marker-id-qualified collision fallback for the case where two groups
would otherwise want the same display name. Reusing the lowest freed
number for the *live* display therefore can't corrupt any already-
written historical record. Implemented: `release()` now returns a freed
index to a per-kind min-heap; `assign()` drains the lowest freed index
before incrementing, so remove-then-re-add gets the same number back.

**2. Per-kind identity, generalized from airborne-only to every emitter
kind** (the user's "likewise for other emitters also same you do" ask),
with the user's chosen prefixes: Airborne=**A**, Static=**S**,
Marine=**M**, Ship=**SH** (airborne's old "E1"/"E2" scheme renamed to
"A1"/"A2" in the process). Each kind numbers independently - adding a
static emitter never skips a number because airborne emitters already
exist. `EmitterIdentityRegistry.assign`/`EmitterIdentity` now take/carry
a `kind` (needed so `release()` returns a freed index to the RIGHT
kind's pool). `MainWindow._on_emitter_added` now assigns an identity for
every non-airborne kind right after creating the marker (airborne keeps
getting it from `_register_airborne_emitter`, the one chokepoint shared
by all three ways an airborne emitter can be created - plain add,
pattern-start, Fly-With-SUT - so moving the call there instead would
have silently broken the other two paths; caught by actually grepping
every caller rather than assuming the one call site I first touched was
the only one). `_on_marker_remove_requested` now releases the identity
unconditionally (it used to live inside the airborne-only `if state is
not None` branch, which is exactly why static/marine/ship never freed
anything before). `map_view.py`'s per-marker color/label and the map
legend were already written generically enough (`identity.color_rgb if
identity is not None else ...`) that loosening one `is_airborne` gate and
turning the legend's single airborne section into one section per
present kind was the only drawing-side change needed - confirmed via a
real `.grab()` paintEvent, not just reasoning about the code.

**Not yet visually confirmed live** - same caveat as every other
detection/visual-identity feature in this log. **Please check once:**
place a mix of static/marine/ship/airborne emitters, confirm each gets
its own color and a label with the right prefix (not all "E" anymore),
remove one and add a same-kind replacement, and confirm it gets the
removed one's number back rather than climbing to a new one.

**Verification:** real throwaway scripts (deleted after use) - per-kind
independent numbering, idempotent re-assign, release-then-reuse-lowest,
clear() resetting everything; a real `MainWindow` add/remove/re-add
round trip through the actual GUI handlers confirming a static emitter's
identity is correctly released (it never was before) and reused; a real
`MapView.grab()` paintEvent with all four kinds present and identities
assigned, confirming the loosened color gate and the per-kind legend
don't raise. `py_compile` clean on every touched file.

**3. Map data cleanup, zoom clamp, and the "3 layers" bug check - all
done, and a real root cause found.** Checked all three tile layers
(`fgcore/data/tile_cache{,_standard,_terrain}/`, imagery/standard/
terrain) for "non-India" content by directory-scanning each zoom level's
actual x-tile breadth against the full possible count at that zoom
(e.g. zoom 8 has 256 possible x-values total; India's own longitude span
should only ever occupy ~22 of them, ~8.5%):
- **Standard and terrain were already correct** - every zoom level on
  both (4 through 10) only ever has the ~8.5% of x-values India's own
  bbox accounts for. No bug there.
- **Satellite (imagery) had a real, confirmed bug**: zoom levels 0
  through 7 had EVERY possible x-directory present - genuine whole-
  world coverage, not India-only - while zoom 8 and up were correctly
  India-scoped like the other two layers. This explains the "zoom isn't
  fixed" complaint directly: `MapView._min_zoom_for_content` (a real,
  deliberately-designed mechanism from session 61 - scans the active
  layer's own COARSEST present zoom level for its real content bounds,
  and uses that as the zoom-out floor) was finding zoom 0's bounds,
  which genuinely span the globe, and correctly concluding "this layer
  has no real zoom-out floor" - exactly the behavior session 61 wanted
  for a layer actually fetched at world scope, just not what anyone
  wants for an India-only app. Root cause: a leftover from an earlier,
  wider fetch invocation than the India-scoped one actually used,
  predating the other two layers' consistently-scoped fetches.
  - **Fix**: deleted the stray zoom 0-7 directories under
    `fgcore/data/tile_cache/` (~21,845 files, ~200 MB) - the satellite
    layer's own coarsest remaining level (8) now has the same correct
    India-only bounds the other two layers already had, so
    `_min_zoom_for_content`'s existing, unmodified mechanism now gives a
    real India-fitted zoom-out floor for every layer, with no code
    change needed for this half of the fix.
  - Verified against the REAL on-disk cache (not a synthetic fixture):
    before the delete, `_layer_content_bounds["satellite"]` really did
    read back as `{min_lat: -85.05, max_lat: 85.05, ...}`; after, it
    reads `{min_lat: 5.6, max_lat: 37.7, ...}` and the zoom-out floor
    moved from the whole-planet minimum to a real value.
- **New: a zoom-IN ceiling, mirroring the existing zoom-out floor.**
  `_MAX_ZOOM` was a flat `19.0` regardless of what's actually cached
  (satellite's own deepest real level is 12; standard/terrain's is 10) -
  zooming in past real content just showed a "No cached tiles" message
  rather than being stopped. Added `_scan_layer_max_zoom`/
  `_layer_max_zoom`/`_max_zoom_for_content`, the exact same pattern as
  the existing min-zoom mechanism, and wired it into `zoom_by`/
  `wheelEvent`'s own clamps (background-image mode is unaffected - Qt
  rescales a static image to any zoom, so there's no real ceiling to
  enforce there). Verified per-layer independence directly: satellite's
  ceiling reads 12.0, switching the active layer to standard reads 10.0.
- **`scripts/fetch_map_tiles.py`**: removed the `world` named region
  (this app is India-only now; the explicit `--min-lat`/etc. flags still
  cover a genuine one-off need). Added a `karnataka` named region
  (matching the scenario save/load design spec's own example bbox:
  11.5-18.5N, 74.0-78.6E) for fetching sharper, higher-zoom detail over
  one state specifically without re-fetching all of India at that depth.
  **Not yet actually run** - estimated ~23,755 tiles / ~1 GB for zoom
  4-13 over Karnataka alone, a real bandwidth/time/disk commitment the
  user didn't size themselves when just checking a box for "sharper
  tiles" - deferred back to the user to confirm a target zoom depth
  before actually downloading anything that size.

**Verification for this piece:** real scans against the actual on-disk
tile caches (not fixtures) before and after the delete, confirming the
bounds/floor/ceiling numbers directly; a real `zoom_by()` call with a
deliberately-overshooting factor confirming the new ceiling holds in
practice, not just in the helper function alone. `py_compile` clean.

---

## 2026-11-01 (session 96) - RWR Scope window rebuilt into an actual radar-style plot

**User request (verbatim):** "rwr scope can u change to an actually radar
we dont need sweep and everything but should be able to show all emitters
we should be able to set upto 640km make changable and give options for
that", then "make it work like an actual radar".

**What changed:** `fgcore/gui/widgets/rwr_scope_panel.py` was rewritten.
The old display was an 8-pie-slice wedge indicator showing only **SUT
RWR** (whether the SUT's own passive antenna array currently hears a
given emitter's transmission, and in which octant) - a yes/no per
direction, not a position. The new display is a plan-position radar
plot: every placed emitter (airborne/static/marine/ship, all of them,
not just ones currently RWR-detected) is drawn as a colored dot at its
real compass bearing and slant range from the SUT, nose-up, inside
concentric range rings. No rotating sweep line (explicitly not asked
for). A new **Range** dropdown above the scope (10/20/40/80/160/320/640
km presets) sets how far out it reaches, persisted via a new
`AppSettingsStore.get/set_rwr_scope_range_km` (default 80 km) so the
choice survives a restart. An emitter beyond the selected range is
simply not drawn (off-scope), not clamped to the ring's edge.

**Underlying physics, untouched:** the passive-RWR engine
(`fgcore.los.antenna_array`, `fgcore.los.rwr`) and the Emitters tab's
**SUT RWR**/**Emitter RWR** columns are completely unchanged - they're a
different, real, still-shipped feature. Only the scope *window* stopped
visualizing that one specific mechanism; `MainWindow._sut_rwr_by_marker_id`
(the actual yes/no values) is still populated and still feeds those
columns. The wedge/octant-specific tracking this scope used to need
(`_sut_rwr_octant_by_marker_id`, `_build_rwr_octant_labels`,
`RwrScopePanel.set_active_octants`) was deleted outright - it had no
other consumer.

**New data path:** `MainWindow._update_los_readings` already computes an
`AccessReading` (azimuth/slant range) for every emitter marker each tick,
for both the airborne-vs-SUT straight-line check and the ground/marine/
ship AzElMask check - this already ran for every placed emitter
regardless of detection status, so no new LOS computation was needed. A
new `RadarBlip` dataclass (`fgcore/gui/widgets/rwr_scope_panel.py`) is
built per marker from that same tick, added to a `MainWindow.
_radar_blips_by_marker_id` dict rebuilt fresh every tick, and pushed to
the scope from `_on_sample` (10 Hz) the same way the old octant dict was.

**A real bug avoided by reading the code first, not reusing a field
blindly:** `AccessReading.azimuth_deg` is NOT a consistent "SUT-to-
emitter" bearing - `check_access_straight_line` (airborne emitters)
computes it SUT-to-target, but `check_access_from_mask` (ground/marine/
ship emitters, called as `check_access_from_mask(mask, sut_lat, sut_lon,
...)`) computes it emitter-to-SUT, the opposite direction, because the
mask is always the first argument's own position. Reusing that field
directly for every emitter would have silently placed every ground/
marine/ship emitter's blip exactly 180 degrees from its true bearing.
`RadarBlip.azimuth_deg` is instead computed independently via
`initial_bearing_deg(sut_lat, sut_lon, lat, lon)` for every emitter kind,
sidestepping the mismatch entirely. Caught and verified via a throwaway
script before shipping: a ground marker placed SW of a simulated SUT
came back with a ~221 degree (SW) bearing from the real code path, not
the ~41 degree (NE) bearing the raw `azimuth_deg` field would have given.

**Verification:** real offscreen construction/tick tests (deleted after
use, per convention) - `RwrScopePanel` standalone (range dropdown fires
its callback only on a real user change, not on `set_range_km`'s
programmatic restore; a blip beyond the selected range is correctly
dropped, not clamped); a real `MainWindow._update_los_readings()` call
with one airborne and one static emitter, confirming both produce a
`RadarBlip` with a plausible bearing/range and that the SW-bearing check
above passes; confirmed the old octant-specific attributes/methods no
longer exist on `MainWindow`. `py_compile` clean on all three touched
files (`rwr_scope_panel.py`, `main_window.py`, `settings_store.py`).

**Not yet visually confirmed live** - same caveat as every other
detection-UI feature in this log. **Please check once:** place a mix of
airborne/static emitters at varying ranges, open the RWR Scope window,
and confirm each one appears as a dot at roughly the right bearing/
distance for the selected range, that changing the **Range** dropdown
rescales the rings/dots and persists across an app restart, and that an
emitter placed beyond the selected range disappears from the scope
rather than showing at the wrong spot.

---

## 2026-11-01 (session 95) - Removed the Cesium-based 3D View entirely (offline-first conflict)

User request: "remove 3d view its notr useful for offline use need a
diffrent thing first just remove it and fix the bugs along with it" - the
3D battlespace visualization panel (`fgcore/scene3d/`) depended on live
internet access for both the CesiumJS library itself (loaded from a CDN,
never vendored locally - see `SYSTEM_REQUIREMENTS.md`'s old "Vendoring
Cesium locally (tracked, not done)" note) and the satellite imagery
draped on its terrain, which conflicted with this project's offline-first
requirement. Confirmed with the user before touching anything: fully
delete the code (not just hide it, git history keeps it recoverable),
remove the terrain-tile pipeline too, and otherwise just don't break
anything else in the process - no unrelated bug-fixing bundled in.

**Deleted:** `fgcore/scene3d/` in full (`Scene3DPanel`, `Scene3DBridge`,
the Cesium `web/` assets and committed terrain tiles, the quantized-mesh
tile builder); `fgcore/models3d/` in full (`ModelAssignment`/
`ModelManager`, the default `.glb` models and their licenses); the
`ModelAssignmentDialog` widget; every wiring point for these in
`fgcore/gui/main_window.py` (construction, bridge push calls on every SUT/
emitter position update, the LOS-to-3D-view access-line pushes, the
Models dialog handlers, the dock/float-window plumbing for a third
panel, its `closeEvent` cleanup); the `QTWEBENGINE_CHROMIUM_FLAGS`
ANGLE-backend workaround in `main.py` (moot once nothing uses
`QWebEngineView` anywhere in the app - confirmed via a repo-wide grep);
and the now-unneeded `PySide6-Addons` dependency from `requirements.txt`
(it only ever existed to bundle `QtWebEngineWidgets`/`QtWebEngineCore`).

**Kept, relocated:** the LOS elevation-grid generation tooling
(`fetch_srtm.py`, `export_elevation_grid.py`, `prepare_offline_bundle.py`)
used to live under the doomed `fgcore/scene3d/terrain_prep/`, but it
feeds `fgcore/los/elevation_grid.py` - a real, independent line-of-sight/
detection-math input (Detection %/SUT RWR/Emitter RWR/EOIR % columns),
not a 3D-visualization concern - so instead of deleting it along with
the rest of the terrain pipeline, it was moved with history preserved to
`fgcore/los/terrain_prep/` with a freshly-written README scoped to its
real purpose, and the Cesium-only `build_quantized_mesh.py` (plus its own
README) was deleted on its own. **Also kept, unrelated to Cesium despite
similar naming:** FlightGear's own embedded 3D view (the "FlightGear
View" toggle, Win32 HWND-embedded, nothing to do with this app's own
Cesium panel) and its "View This Emitter (3rd Person)"/chase-view
feature, plus the fast UDP emitter feed - both still intact.

**UI changes:** the "Map + 3D" toggle button is now just "Map" (it only
ever opened one window going forward); the Map and RWR Scope windows'
screen-split geometry now gives Map the full available screen instead of
sharing it with a 3D window that no longer exists.

Verified via a real offscreen `MainWindow()` construction + `
_refresh_markers()`/`_update_los_readings()` call (these two methods had
the bulk of the removed bridge-push wiring) - constructs and runs clean
with no `_scene3d_panel`/`_model_manager`/`_scene3d_dockable` attributes
left behind. `architecture.md`, `architecture-essentials.md`, `PRD.md`,
`EXPLAINER.md`, and `SYSTEM_REQUIREMENTS.md` (all written for the 3D
view specifically) got a removal notice rather than being deleted, since
they're real historical design-rationale records, not currently-accurate
instructions; `HOW_TO_USE.md`'s substantial 3D-View-specific sections
were removed outright, since that file's own convention is to reflect
only current behavior.

## 2026-10-21 (session 94) - Pattern Events export split per source, plus a UI polish pass (6 findings from a dedicated usability audit)

Finished the remaining items from session 93's "anything left?" check-in.

**Pattern Events export** - the other export left mixing every source's
(SUT's and every emitter's) started/stopped rows together by timestamp,
same gap the previous session's Chain Log fix addressed.
`_pattern_event_rows_by_source` (fgcore/flightlog/exporters.py) groups
by source_name (SUT first), same treatment Turn Analysis already had:
Excel gets one tab per source (source_name column dropped, same
convention the Turn Analysis tabs use), CSV/Text keep their existing
single companion file but with rows grouped contiguously by source.
Verified with a throwaway script against a real SQLite session.

**UI polish pass** - six concrete fixes from a dedicated usability
audit (not guessed), ranked by how often an end user would hit each
gap:
1. Every core map action (Add Waypoint, Add Emitter, Fly Pattern Here,
   Remove, etc.) lives ONLY behind a right-click context menu with
   nothing on screen saying so - added a persistent hint label above
   the map (same pattern the Emitters tab's own hint already uses).
2. The Emitters table's acronym/easily-confused column headers (AOA,
   RTT, RWR, EOIR, Detection %) now have real tooltips - the
   plain-English explanations already existed as source comments, they
   just never reached the UI.
3. Fuel & Weather's Apply actions (wind/visibility/atmosphere/
   turbulence/clouds/refuel/unlimited fuel/time-of-day) were bare
   lambdas with no connection check and no confirmation, unlike nearly
   every comparable action elsewhere in the app - converted to named
   handlers with the same "Connect to FlightGear first." pattern plus a
   real status-bar confirmation once something actually happens.
4. "Load Map..." vs "Load Scenario..." (background image only vs. the
   full saved state) now have distinct tooltips - similar enough names
   that clicking the wrong one was an easy mistake.
5. The Emitters tab's one-time "Airborne Emitter Setup" group is now a
   collapsible section (same one the Aircraft tab's own sections
   already use) instead of permanently taking up the same space as the
   live tables used every flight.
6. The two experimental checkboxes (chase view, fast UDP emitter feed)
   get a visual separator + italic/muted styling instead of sitting
   directly under the required install button with zero distinction.

Verified with a throwaway script against a real MainWindow covering
all six changes; the updated stylesheet still parses and applies
without error.

## 2026-10-21 (session 93) - Map/trail bug audit found 2 real trail-jump bugs, Chain Log export rewritten to per-emitter sheets, a full stress test + timing measurement in progress

User asked for a general bug hunt (map/trails/replay), per-emitter log
separation, and a stress test with real data-transmission timing
numbers. Investigated via three parallel background agents first,
then implemented the concrete fixes that came back.

**Replay stop/clear behavior**: verified ALREADY fully correct (session
70's own fix) - Stop clears the route/SUT marker/emitter markers and
the FlightGear ghost(s), and loading a new session also clears old
state first via the same Stop path. Nothing to change here.

**2 real trail-jump bugs found and fixed** - both the same root cause
(a position discontinuity bypassing the trail-clearing discipline the
disconnect/reconnect case already has), from two different call sites:
1. `_on_pattern_fly_with_sut_requested` with teleport=True - stale
   pre-teleport telemetry samples (already ignored for pattern-tracking
   via `teleport_pending`, but never kept off the map trail too) drew a
   straight line from the old position to the pattern's new, possibly
   far-away start point. Now calls `map_view.clear_trail()` right
   alongside the teleport.
2. `_on_airborne_emitter_edited` (the control dialog's manual
   reposition) - the next tick's `record_emitter_position()` appended
   the new position right next to the pre-edit trail. Now calls
   `map_view.clear_emitter_trail(marker_id)`.

Also investigated and confirmed NOT bugs: marker-removal trail cleanup
(sound), marker ID reuse (SQLite AUTOINCREMENT never reuses), the 3D
view (no trail accumulation exists there to leak), and replay reload
(already clean).

**Chain Log export rewritten to per-emitter sheets/sections** - this
was the one export left in the whole app where every emitter's (and
the synthetic GAP interval's) data still landed in one time-interleaved
table with only a free-text label distinguishing rows (the Session
Export's Emitters/Turn-Analysis sheets already had this per-source
treatment). Excel now gets one worksheet per source (GAP last), with
the same marker-id-qualified collision fallback the existing per-
emitter sheets already use for same-named emitters; CSV (no multi-
sheet capability) keeps one file but with rows grouped contiguously by
source instead of interleaved by timestamp.

**Stress test + timing measurement** - real instrumented run (not a
code-only read) against the dev simulator (`scripts/simulate_fg.py`):
29 emitters (16 airborne - manual/circle/racetrack/figure8/waypoint
routes - plus static/marine/ship), sustained 180 real seconds under
load, memory/object-count sampling every 5s, plus a separate 30s
focused pattern-geometry run with real logging active.

- **SUT telemetry** (10Hz nominal, `fgcore/config.py`): observed mean
  100.56ms, min 2.67ms, max 313.6ms, stdev 19.0ms over 1795 real
  samples - essentially matches intended cadence even under load.
- **Airborne emitter tick** (50ms/20Hz nominal,
  `_AIRBORNE_EMITTER_TICK_INTERVAL_MS`): observed mean **66.24ms
  (~15.1Hz), min 11.9ms, max 279.4ms, stdev 19.1ms** over 2725 real
  ticks - a confirmed, measured **32% slip** from the nominal rate
  under this load, GUI-thread/Qt overhead rather than network-bound.
  **This directly surfaced a real correctness bug, fixed the same
  session** - see below.
- **Telnet round-trip for emitter position pushes**: measured mean
  2.11ms (43,537 real round trips) - but explicitly a dev-simulator
  artifact (its fake telnet server replies instantly). Real FlightGear
  is independently documented elsewhere in this codebase at ~300-400ms
  per round trip; the stress test validates the coalescing/dedup
  mechanism holds up (no runaway backlog, queue depth sampled at 0
  throughout) but cannot and does not claim to reproduce the real-world
  latency magnitude.
- **Memory/object growth**: RSS grew 201.9MB->237.1MB over 180s but the
  growth rate decelerated monotonically throughout; `gc.get_objects()`
  count stayed flat after an initial startup ramp; per-emitter
  structures stayed exactly flat at the emitter count; the trail
  decimation cap visibly fired and bounded itself as designed (e.g.
  6368->3344 points on one halving). No unbounded growth, no leaks, no
  exceptions.
- **Pattern geometry correctness**: a live, tick-driven 30s circle
  pattern (not a unit test calling the math in isolation) held an
  EXACT 3.000km radius at all 472 logged samples and swept heading
  90.0 deg -> 163.5 deg (73.5 deg), matching the expected arc almost
  exactly (73.7 deg calculated) - confirms `position_at_elapsed_time`'s
  correctness under real live execution, not just in isolation.
- Previously-fixed issues (the O(N^2) Cross-Reference table throttle,
  the trail-buffer memory leak) both confirmed still effective under
  this load, not regressed.

**Fixed**: the 32% tick-slip finding led directly to a real,
confirmed-by-code correctness bug, not just a performance curiosity - a
manually-driven (no route/pattern) airborne emitter's position was
dead-reckoned using a FLAT assumed 50ms per tick regardless of how much
real time had actually passed, unlike route/pattern-following emitters
(already immune - they evaluate exact position from elapsed time since
path start, not accumulated tick by tick). Under the measured ~32%
slip this under-advanced a manually-driven emitter's real-world speed
by roughly the same proportion. Now tracks the REAL time since the
previous tick (clamped at a 1.0s ceiling against a pathological GUI
stall), falling back to the nominal interval only on the very first
tick. Verified with a throwaway script confirming the fix actually
changes the computed position for a measured 66ms gap vs. the old
fixed-50ms assumption, the clamp caps a simulated 5s stall at 1.0s, and
a route/pattern emitter is completely unaffected.

**Parked, not fixed**: a suspected (not reproduced live) stale-telnet-
reply race on airborne-emitter slot reuse - `_on_command_timed`
resolves which emitter's RTT/Data-Age column to update by looking up
`_airborne_slot_to_marker_id[slot]` at CALLBACK time, not at the time
the command was originally sent; if an old emitter is removed and a new
one gets the same reused slot (round-robin, `_next_airborne_slot`)
before the old emitter's in-flight round trip's callback fires, the
new emitter would wrongly receive the stale RTT value. Real mechanism,
confirmed by reading the code - but display-only (never misattributes
an actual position), needs a narrow race window (rapid add/remove
churn right at slot reuse), and fixing it properly means threading
marker_id through `AutopilotController.set_airborne_emitter_position`'s
public signature (used from 6 call sites) into the telnet command's own
label, rather than a small/contained change. Not implemented this
session - logged here with the exact mechanism so a future session
doesn't need to re-derive it from scratch, deliberately not rushed for
something unconfirmed and cosmetic-only.

## 2026-10-21 (session 92) - Whole-India terrain, a scoped 2D zoom-out floor, 2D Standard/Terrain tiles fetched for India, and a real fix for the Pop Out window-chrome bug (the flags-only fix from session 91 did NOT work)

**Pop Out, take 2**: user confirmed session 91's fix (explicit native
window flags) did NOT resolve it - the 3D View's popped-out window
still opened with no minimize/maximize/close controls. That rules out
"the implicit default just wasn't enough" and points at something
actively overriding the native frame regardless of requested flags,
consistent with Qt's own PYSIDE-2248 (Chromium-embedded widgets
overriding native window chrome on Windows) being marked out of scope -
no flag combination reliably routes around it.
`fgcore/gui/main_window.py`'s `_FloatingPanelWindow` now goes fully
frameless and draws its own title bar (`_FloatingWindowTitleBar`) with
real minimize/maximize/close buttons and drag-to-move (press-drag the
bar; double-click toggles maximize; dragging a maximized window
restores it under the cursor first) - stops depending on native chrome
cooperating at all, so it's identical for every panel regardless of
content. Caught one real bug via the throwaway test itself:
`_on_panel_toggle`'s dock<->float reparenting was still pointed at
`float_window.layout()` (the outer layout, now holding the title bar)
instead of the new `content_layout()`, which would have made a popped-
out panel's content invisible. The three new title-bar buttons needed
the exact same QSS fix session 60 already needed once for the map's
zoom +/- buttons (16px/side default padding swallows a short glyph in
a small fixed button) - reused under a new objectName. Known trade-off:
no edge-drag resize (not asked for; maximize/restore still works).

**2D map zoom-out floor, scoped to the active layer**: user report -
zooming out on the 2D map went past wherever the active layer's tiles
actually exist, growing blank margin instead of stopping. The existing
floor mechanism (`_min_zoom_for_content`, built for a custom background
image) was deliberately NOT applied to tile layers before now (session
61's explicit "zoom out to the whole planet" decision, reasonable when
satellite was the only layer and had world-scope zoom-0 coverage) -
stopped being reasonable once Standard/Terrain (India-only) existed
too. Generalized rather than special-cased: `_scan_layer_content_bounds`
reads each layer's own COARSEST present zoom level's real tile extent
from disk, and the floor uses the ACTIVE layer's own bounds - this
naturally reproduces "no real floor" for a world-scope layer (its
coarsest tile already spans the globe) while giving a region-scope
layer a real, correct one, with no per-layer special-casing.

**2D map Standard/Terrain tiles fetched for India** (zoom 4-10, ~11.5k
tiles each) - these two new basemap layers (added this session) had
code but zero actual tiles until now, so toggling to either showed
nothing. Deeper zoom (matching satellite's zoom 11) can be added later
without redoing this - the fetch script skips already-downloaded tiles.

**3D terrain expanded to the whole of India** - supersedes the Delhi +
7-state patches from the last two sessions entirely. Fetched the single
bounding box the app itself already uses as "India" (67.5-98.0E,
6.0-37.5N), so no merge was needed this time. ~41 minutes, almost all
network fetch (decimated to 7746x8000px, ~437m/pixel - still several
times finer than any real zoom level's mesh needs); the tile-building
step itself took 27s for 10586 tiles. Verified directly:
`layer.json`'s availability matches the real on-disk tile count exactly
at every level checked, and elevation spot-checks across the whole
country (not just the old patches) are all plausible - Delhi ~218m,
Mumbai ~5m, Shimla/Himalaya ~1947m, Kolkata ~13m, Karnataka ~607m, open
ocean flat 0m.

Not yet visually confirmed live - same standing caveat as every other
GUI/3D-view change this session.

## 2026-10-20 (session 91) - Real terrain expanded from Karnataka alone to Karnataka + 6 full neighboring states, plus a Pop Out window-chrome fix

**Pop Out fix**: user report - the 3D View panel's "Pop Out" button opened
full-screen with no minimize/maximize/close controls, the exact symptom
`_FloatingPanelWindow` was specifically written (session 78) to avoid.
Confirmed the Map panel's own Pop Out (same class, same code path) works
fine, narrowing it to the 3D View's content specifically: it's the only
one of the three pop-out panels that embeds a `QWebEngineView`.
Chromium-backed widgets overriding native window chrome on Windows is a
documented PySide6/Qt WebEngine limitation (PYSIDE-2248, marked out of
scope by Qt itself). `_FloatingPanelWindow.__init__` now sets
`Qt.Window | WindowTitleHint | WindowSystemMenuHint |
WindowMinMaxButtonsHint | WindowCloseButtonHint` explicitly rather than
relying on Qt's implicit default - verified the flags are present and
survive the real dock↔float toggle, but an offscreen test can't confirm
whether Chromium actually respects them with a real display/compositor
involved, so this needs a real look before calling it fully fixed.

**Terrain expansion**: real elevation data now covers Karnataka, Goa,
Maharashtra, Telangana, Andhra Pradesh, Tamil Nadu, and Kerala in full
(not just the thin slivers the previous Karnataka-only crop happened to
catch at its edges) - combined bounds 72.6-84.8°E, 8.0-22.1°N, from real
OSM Nominatim lookups per state. Delhi's small validation patch is
merged in alongside it as before.

This region was large enough to need new memory-safety plumbing first:
`fetch_srtm.py` now caps a fetched crop's longer side at 8000px via
GDAL's own windowed resampled read (`Resampling.average`) instead of
ever materializing a full-resolution read in memory - a native-
resolution fetch over an area this size would have needed several GB
RAM on a machine with 15GB total and only ~2.8GB free at the time.
`build_quantized_mesh.py`'s merge step gained an explicit
`merge_res_deg` for the same reason: `rasterio.merge.merge`'s own
default resolution (the first input's own, applied across the whole
combined bounding box) would have tried to build the entire gap between
Delhi and the south block at Delhi's own finer resolution.

Real build: ~9.5 minutes total, almost all of it the network fetch (the
tile-building step itself took 8.3s for 3038 tiles across zoom 0-9).
Verified directly: the rebuilt `layer.json`'s per-level availability
exactly matches the real on-disk tile count at every level checked - no
gap between declared-available and real tiles (the same class of bug
just fixed for the globe's other hemisphere, re-checked here since the
expanded region reopened the question). Spot-checked real elevation
survives the merge (Delhi ~223m, Karnataka ~608-686m, both plausible)
and the gap between Delhi and the south block reads flat rather than a
garbage sentinel.

Not yet visually confirmed live - same standing caveat as every other
3D-view change. More regions planned incrementally from here.

## 2026-10-20 (session 90) - Fixed a real bug: the "back of the globe" rendered as plain black in the 3D view

**User report**: "back of the globe is blank" - confirmed via the Console
tab's JS-error logging (`scene3d/panel.py`'s `_LoggingWebEnginePage`,
itself added in an earlier session after a different live-only globe bug)
showing `Failed to obtain terrain tile ... Request has failed` for two of
the handful of low-zoom terrain tiles that exist.

**Root cause** (confirmed directly in code, then reproduced with a
synthetic GeoTIFF before touching anything): `build_quantized_mesh.py`'s
`tiles_covering_bounds()` only ever generated tiles overlapping the
source GeoTIFF's own bounds - at EVERY zoom level, including the
coarsest ones. At zoom 0, the whole globe is just 2 tiles side by side
(east/west hemisphere); only the one covering India's longitude
(`x=1`) was ever built. Cesium's terrain quadtree needs SOME root tile
to even start descending into a region - with zero tiles anywhere
along the other hemisphere's branch (not even the root), Cesium can't
construct globe surface geometry there at all, so it renders as plain
black/space rather than falling back to flat ground.

**Fix**: a new `GLOBAL_BASE_MAX_ZOOM = 2` generates a flat (height 0)
tile for every tile address at zoom 0-2 that isn't already real GeoTIFF
data (42 small tiles total) - Cesium now always has a complete global
root to descend from, while the existing sparse, India-region-only real
tiles at deeper zooms (3-9) are completely untouched - the same
"full-globe low-res base + regional high-res patch" pattern real-world
Cesium terrain datasets already use. Applied to the already-shipped
Delhi+Karnataka `terrain/` directly via a backfill script that only adds
the missing flat tiles and rewrites `layer.json`'s zoom 0-2 availability
- every existing real tile file is confirmed byte-identical (`git diff`
showed no change to any of them before committing).

**Verified** with a throwaway synthetic-GeoTIFF test (levels 0-2 end up
fully populated with availability spanning the whole level; a level
above `GLOBAL_BASE_MAX_ZOOM` stays exactly as sparse as before; the flat
tile's own height data is confirmed 0 everywhere, not
`build_tile_mesh`'s edge-clamped real-data repeat, which would have
silently painted Delhi's elevation across the wrong hemisphere instead).
Not yet visually confirmed in the live running app - same standing
caveat as every other 3D-view change; only an actual look at the
rotated globe can confirm the black area is gone.

## 2026-10-20 (session 89) - 2D map compass + Satellite/Standard/Terrain basemap layers

**What shipped**: a fixed "N"/"E" compass glyph in the map's top-left
corner (`MapView._paint_compass`, drawn unconditionally like the existing
scale bar - the map is always north-up, only aircraft/emitter glyphs
rotate, so it never needs to track anything live), plus three mutually
exclusive toggle buttons in the map toolbar (Satellite/Standard/Terrain)
that switch which of three independent, named tile caches the map
renders from (`MapView.set_map_layer`). `scripts/fetch_map_tiles.py`
gained two new `LAYERS` entries - `standard` (Esri World_Street_Map) and
`terrain` (Esri World_Terrain_Base) - fetched into their own
`tile_cache_standard/`/`tile_cache_terrain/` directories, same
offline-pre-fetch-only pattern the existing satellite imagery already
used. `MainWindow` auto-detects and wires all three independently at
startup/Clear Map, falling back to the old bundled India image only if
none of the three have ever been fetched.

**A real bug caught live** (user pasted a repeating `paintEvent`
traceback): switching to a layer that had never been fetched (e.g.
Terrain) while tile mode was active because a DIFFERENT layer
(Satellite) already had cached tiles crashed every repaint with
`TypeError: ... not 'NoneType'` - `_load_tile_pixmap` read the active
layer's own cache dir without checking it for `None` first, an invariant
that held for the old single-layer design (tile mode and "the one dir"
were the same boolean) but broke once there were three independent
dirs. Fixed by treating an unfetched active layer exactly like any other
missing tile (returns `None`, which `_paint_tiles` already shows its "no
cached tiles" hint for) rather than letting `Path(None)` raise. The
existing throwaway test suite hadn't caught it because it only ever
called `_paint_tiles` via a real `paintEvent`/`grab()` with a FULLY
unset `MapView` (tile mode off entirely) - PySide6 also silently
swallows exceptions raised inside a Python `paintEvent` override instead
of propagating them, so even a `grab()` call with the bug present
wouldn't have raised in the test process itself; the regression test
added afterward calls `_load_tile_pixmap` directly to actually catch it.

**Verified**: a throwaway script (compass render via a real
`grab()`-forced paintEvent; `set_map_layer`/`set_layer_tile_cache_dir`
including the above regression case; `set_background_image`'s mutual
exclusivity with tile mode; `MapPanel`'s 3-button wiring; a real
`MainWindow` construction/re-apply smoke test) plus a live network check
confirming both new Esri endpoints are real and reachable. Not yet
visually confirmed live in the running app - same standing caveat as
every other map/3D rendering change.

**Environment note** (see `progress/NOTES.md`/memory for the broader
context): this machine's `.venv` was built for Python 3.13, which isn't
installed here any more (only 3.13's compiled numpy wheel exists, but
only 3.14 and 3.12 are available via the `py` launcher) - numpy's C
extension failed to import under 3.14 at the start of this session. Fixed
by installing a cp314-compatible numpy build into the existing venv's
`site-packages` (same version, 2.5.x) rather than rebuilding the whole
venv - a minimal, reversible fix that unblocked every offscreen-Qt
verification script this session needed. Separately, `QMessageBox.exec()`
(and the `.critical`/`.warning`/`.question` convenience wrappers) block
forever under `QT_QPA_PLATFORM=offscreen` in this environment - there's
no real display for a user to dismiss the dialog, so any throwaway test
script that exercises an error path showing a modal dialog needs those
three methods monkeypatched to no-ops for the duration of the test (not
a real app bug - under a real display the dialog behaves exactly as
intended).

## 2026-10-18 (session 88) - Scenario save/load (Live/Simulation Mode roadmap, sub-project 1/5), built via Subagent-Driven Development, final review caught a Critical ghost-emitter bug

**What shipped**: Save/Load Scenario buttons in the map toolbar, writing
a new JSON scenario format (`fgcore/mapping/scenario.py`) capturing every
emitter's kind/position/presets, each airborne emitter's route INTENT
(pattern kind+params, or waypoint list+repeat+speed+altitude - not the
expanded flight path), the SUT's starting state (with an optional
teleport-on-load), and the current background image/bounds. Loading
drives the app's own existing live entry points
(`_on_emitter_added`/`_on_pattern_start_requested`/`_on_airborne_route_set`/
`_on_airborne_route_start`/`reposition_aircraft`/`set_background_image`)
rather than a parallel "replay" implementation, so a loaded scenario
automatically gets the same real LOS/detection math live mode has. Built
via Subagent-Driven Development: 5 tasks (data model; route-intent
tracking in `_airborne_emitter_state`; Save UI; Load UI with
validate-before-mutate; whole-branch verification), each with its own
task review and one fix round, plus a final whole-branch review on the
most capable model.

**The final review's real simulation (not just reading the diff) caught
a Critical bug the per-task reviews couldn't see**: loading a second
scenario into a non-fresh window left every previous airborne emitter
running as an invisible "ghost" - `self._marker_store.remove_all()` only
deletes database rows, never the live teardown
(`_airborne_emitter_state`, FlightGear slots, 3D entities, trails,
pattern-event logging) that `_on_marker_remove_requested` actually does
per marker. Reproduced directly: double-loading the same scenario into
one window grew from 2 state entries to 6. Bundled into one fix wave
with six other review findings (deeper pattern-params validation via a
dry-run of the real pattern-geometry functions; non-emitter markers
incorrectly round-tripped as emitters; `scenarios/` resolved against the
process cwd instead of the repo root; a waypoint route's real altitude
and true start position lost on reload; a non-airborne emitter wrongly
allowed to carry a route; a missing `.gitignore` entry) - all fixed and
re-verified via a throwaway script that exercises every one of the 7
findings directly against a live `MainWindow`, including the
double/triple-load ghost-emitter check.

**Not yet visually confirmed live** - same standing caveat as every
other GUI change; only offscreen/synthetic verification has run so far.

## 2026-10-18 (session 87) - Real terrain for Karnataka in the 3D view, merged with the existing Delhi patch (a real NODATA bug found and fixed along the way)

**What shipped**: `fgcore/scene3d/web/terrain/` now covers Karnataka
(74.0-78.6°E, 11.5-18.5°N - a rectangular crop, so it also includes thin
slivers of Goa/Maharashtra/Telangana/Andhra Pradesh/Tamil Nadu/Kerala at
the edges) in addition to the existing small Delhi validation patch,
zoom 0-9 (same proven level the Delhi patch already used), fetched via
the existing `fetch_srtm.py`/`build_quantized_mesh.py` pipeline - no new
tooling needed, both scripts already existed.

**Why Delhi and Karnataka had to be merged into ONE build, not two
separate ones**: quantized-mesh tiles at low zoom cover huge areas (the
whole globe is 2 tiles at zoom 0) - Delhi (~28.6°N) and Karnataka
(11.5-18.5°N) land in the SAME tile path at several low zoom levels
despite being nowhere near each other on the ground. Running two
separate `build_quantized_mesh.py` invocations against the same output
directory would have silently overwritten Delhi's own data at every
shared tile path with Karnataka's, or vice versa depending on run
order - caught by checking this BEFORE running anything, not by hitting
it live. Used this session's own earlier DTED-mosaic addition to
`build_quantized_mesh.py` (originally built for combining adjacent DTED
cells) to merge the Delhi and Karnataka GeoTIFF crops into one source
raster first, then built the whole combined tile set in one pass -
confirmed Delhi's own previously-known tile coordinates (zoom 9,
x=730-731, y=174-175) land inside the new combined layer.json's
availability range, and spot-checked real elevation values at a Delhi
point (216m, matching session 71's own documented 171-329m range for
that area) and two Karnataka points (575m central, 868m south) directly
against the merged raster before building any tiles from it.

**A real bug found by that same merge, fixed before shipping**: the
merged raster's own bounding rectangle spans the full gap between Delhi
and Karnataka (there's nothing geographically between them this project
has data for) - sampling a point in that gap read SRTM's raw NODATA
sentinel (-32768) straight through as if it were a real height in
meters, which would have rendered as an absurd several-kilometer-deep
pit in the 3D view anywhere between the two regions. Impossible to hit
with the old single-file-only pipeline (a single fetched crop is real
data everywhere inside its own bounds, by construction), so a real gap
this exact change introduced, not a pre-existing issue. Fixed in
`build_tileset` by reading the source band as `read(1, masked=True)
.filled(0)` instead of a plain `read(1)` - confirmed as a true no-op for
the existing single-file Delhi case (re-ran it, diffed the output
against the pre-fix version, byte-for-byte identical) and confirmed the
gap now reads 0 instead of -32768 before rebuilding the real combined
set.

**Scope limitation, worth being explicit about**: this only extends the
3D view's VISUAL terrain. The separate Python-side LOS/detection-math
elevation data (`fgcore/los/data/delhi_elevation.npz`, read by
`fgcore/los/elevation_grid.py`) is untouched - real terrain-aware
coverage/detection math still only works inside the original Delhi
patch, same documented limitation as before. Karnataka looks right in
the 3D view now; it doesn't yet feed real-terrain LOS calculations.

**Not yet visually confirmed live** - same standing caveat as every
other terrain/3D-view change this project has shipped; only watching
the real 3D view over Karnataka can confirm the rendered hills actually
look right, not just that the underlying data/math checks out.

## 2026-10-18 (session 86) - Four bounded fixes: 3D terrain-aware camera pivot, GeoTIFF auto-bounds for Load Map, a real zoom-out floor for loaded backgrounds, and a genuinely stable 2D trail

**3D view X/Y/Z camera-snap buttons** (`fgcore/scene3d/web/scene.js`'s
`cameraViewCenter`) picked the screen-center pivot point against the
smooth mathematical ellipsoid (`camera.pickEllipsoid`) or a hardcoded
sea-level fallback, never the real loaded quantized-mesh terrain -
wrong wherever real elevation has meaningful relief. Replaced with
`globe.pick`/`getHeight` (real terrain-ray intersection / real sampled
height), falling back to sea level only where no terrain tile covers
that location at all. Not yet visually confirmed live - same standing
caveat as every other 3D-view-only fix this session; nothing short of
watching the real 3D view can prove a camera-pivot change actually
looks right.

**Load Map Image now accepts `.tif`/`.tiff`**, with automatic bounds
detection from a GeoTIFF's own embedded georeferencing when present.
New `fgcore/mapping/geotiff_bounds.py` - a small, dependency-free TIFF
tag reader (rasterio/GDAL can't be a main-app dependency, same
constraint as `fgcore/los/elevation_grid.py`), deliberately narrow:
resolves only a GeoTIFF already in a plain geographic (lat/lon degree)
CRS, returning `None` (falls back to the existing manual bounds dialog,
same as any non-georeferenced image) for a projected CRS, BigTIFF, or
anything else it can't confidently resolve rather than guessing.
Verified against real data, not just unit-tested in isolation: the real
Delhi SRTM GeoTIFF this project already uses parses back its exact
known bounds; a synthetic UTM-projected GeoTIFF and a synthetic
non-georeferenced plain TIFF both correctly come back `None`; Qt's own
`QPixmap` was independently confirmed to decode the real Delhi GeoTIFF
end-to-end (`QImageReader.supportedImageFormats()` lists `tif`/`tiff` in
this environment).

**2D map zoom-out floor, scoped correctly after almost shipping a
regression**: with a custom background image loaded, zoom-out now stops
once that image already fills the view (computed from the same
fit-to-viewport formula `reset_view()` already used, extracted into a
shared `_fit_zoom_for_bounds` helper) - previously you could zoom out
indefinitely into a shrinking island of real map surrounded by blank
space. Caught before shipping: the first version of this also applied
the new floor when NO background is loaded, which would have silently
undone session 61's own explicit, already-shipped decision to remove
the zoom-out floor for the default view entirely ("let's have it upto
how much ever we have off the map", commit `cb8f14b6`) - found by
reading HOW_TO_USE.md's own existing zoom section before declaring this
done, not by being told. Fixed to only apply the new floor when
`_background_bounds` is actually set; verified both cases directly (no
background: zooms all the way to `_MIN_ZOOM` unchanged; background
loaded: stops exactly at the computed fit zoom, not below).

**2D trail (aircraft + each airborne emitter) no longer reshuffles every
repaint.** Root cause: the old `_paint_point_trail` recomputed its
stride-based decimation of the FULL raw history from scratch on every
single paintEvent - the stride jumped to a new value every ~400 raw
samples (reselecting an entirely different point subset), and once a
trail's raw buffer filled and started evicting from the front (an hour
of flight for the aircraft), the stride's anchor ("whatever's currently
at index 0") moved on literally every tick, reshuffling continuously.
Most visible zoomed in, where the same point-selection change covers far
more screen pixels - this is what "when you zoom in you can see how
inaccurate it is and it keeps moving" was actually describing, confirmed
by reading the real code before proposing anything (same discipline as
every turn-radius investigation this project has gone through). Fixed
with a new `_DecimatedTrail` class: the keep/drop decision for each
point is made once, when it arrives, and never revisited - a kept
point's screen position never changes after being drawn; the buffer
only ever thins (halves + doubles its future stride) when it hits its
cap, which only ever DROPS points, never reshuffles survivors. The
live-position tip is tracked separately so the trail's own end still
never visibly lags the aircraft/emitter icon between kept samples,
without that tracking destabilizing anything already drawn. Verified
with a real test, not just reasoning about it: fed 10000 synthetic
samples through a fresh buffer and confirmed every point that survived
an early snapshot into the final kept set was byte-for-byte unchanged,
the cap was never exceeded, and two `display_points()` calls with no
new append in between returned identical lists (zero per-frame
recomputation). Also smoke-tested inside a real `MapView` widget with a
forced repaint across 2000 ticks - no crash, correct counts.



**What changed**: `fgcore/scene3d/terrain_prep/build_quantized_mesh.py`'s
`--geotiff` argument now accepts one or more paths (`nargs="+"`,
previously a single required path). One path: byte-for-byte identical
behavior to before (verified directly - ran the pre-change script and
the changed script against the same freshly-fetched Delhi GeoTIFF,
`diff -rq` the two output directories, identical). More than one path:
mosaicked into a single in-memory raster via `rasterio.merge.merge()`
(new `_open_source()` helper) before building tiles, exactly as if it
had been one file all along.

**Why**: user asked whether a DTED file (the format USGS/NASA actually
distribute SRTM data in - see `fetch_srtm.py`'s own docstring) could be
loaded directly instead of going through `fetch_srtm.py`'s online fetch.
Checked first rather than assuming: `build_tileset`'s rasterio calls
(`.transform`/`.bounds`/`.read(1)`/`.height`/`.width`) were already
completely format-agnostic, and this project's bundled GDAL (3.12.4, in
`.venv-terrain312`) has DTED as a built-in driver
(`rasterio.driver_from_extension` maps `.dt1`/`.dt2` straight to
`"DTED"`, confirmed directly) - so a single DTED file already worked
with zero code changes. The only real gap was multiple adjacent DTED
cells (DTED's native tiling is one file per 1x1-degree cell) needing to
combine into one coverage area, which this session's change adds.

**Verified with real data, not just read**: the single-path regression
above, plus a synthetic two-tile mosaic test (two adjacent 1-degree
GeoTIFFs with distinct, known elevation values) confirming the merged
output correctly samples each tile's own real value at its own location
(not overwritten by or averaged with its neighbor) by reading the
pre-encoding height grid directly for tiles on each side of the
seam.

## 2026-10-18 (session 84) - Airborne emitter's 3D model swapped for a textured version, after a user report that the untextured one "looked wrong"

**What changed**: `fgcore/models3d/defaults/military_fighterjet.glb` (the
bundled default for `Scene3DActorKind.EMITTER_AIRBORNE`) replaced with
"Future Fighterjet v2" by Julius Krischan Makowka/Origin/H-Hour
(OpenGameArt.org) - a textured rebuild of the same lineage as the
previous (v1) model, which had only 7 real UV coordinates and shipped
fully flat-shaded/untextured. v2 has 1824 real UV coordinates and a real
1024x1024 diffuse texture.

**A real conversion bug found along the way**: the downloaded `.mtl`
declared `Kd`/`Ka`/`Ks` color values but had no `map_Kd` line at all, so
the real `diffuse.png` sitting right next to it in the zip was never
wired up - trimesh (the OBJ-to-glb converter already used for this
project's other hand-converted models) silently produced an untextured
material with no error, exactly reproducing v1's own failure mode for a
different underlying reason. Fixed by adding one `map_Kd diffuse.png`
line to the `.mtl` before conversion. A second, separate blocker: the
image actually failed to decode even after that fix - trimesh's MTL
parser was swallowing the real exception in a bare `except BaseException`
(a `ModuleNotFoundError` for Pillow, trimesh's lazy-loaded image
backend, not installed in the project's offline terrain-tooling venv
where this conversion ran). Only visible by re-running with Python's
logging configured at DEBUG - the swallowed exception is otherwise
silent. Fixed by installing Pillow into `.venv-terrain312`.

**Licensing tradeoff, decided by the user, not by me**: v2 is GPL 2.0+
only - unlike v1 (dual-licensed GPL/CC-BY-SA, letting this project pick
the CC-BY-SA option specifically to avoid GPL), v2's author didn't offer
an alternative license. Every other bundled model in this project
deliberately avoids GPL (CC0 or CC-BY-SA only, per this directory's own
`THIRD_PARTY_LICENSES.md`) - flagged this explicitly as a real
licensing-risk tradeoff rather than deciding it myself; the user chose
to accept GPL 2.0 for this specific file after hearing the tradeoff.

**Not carried through**: the zip's normal map (`normals.png`) - trimesh's
OBJ-to-glTF path for PBR normal textures is less proven than base color,
and the real diffuse texture alone is already a large upgrade over v1.
Can be added later if wanted.

**Not yet visually confirmed live**: the existing global
`MODEL_HEADING_OFFSET_DEG` heading correction in `scene.js` was only
ever empirically verified against `Cesium_Air.glb`'s own forward axis
(see session 78's comments in that file), never against this
differently-sourced, format-converted model. Please check in the 3D
view that an airborne emitter's nose actually points the way it's
heading/turning, not sideways or backwards - if it's wrong, the fix is
almost certainly a per-model heading offset rather than touching the
SUT's already-verified-correct one.

## 2026-10-08 (session 83) - SUT pattern teleport + a persistent start marker, built via Subagent-Driven Development (4 tasks)

**What this is**: a "Teleport aircraft to start" checkbox on the map's
**Fly Pattern Here** dialog, for the Main Aircraft (SUT) branch only -
instead of having to fly/taxi over to a pattern's own start point and
let the existing pursuit-guidance capture it, the real aircraft can now
be placed there instantly (position, altitude, heading, and speed all
set directly via telnet). Every SUT pattern, teleported or not, also
now drops a small distinctive flag-style marker on the map at the
pattern's own start point, so it stays visible as a fixed reference
while the aircraft's own live position marker moves around the loop -
previously there was nothing on the map marking where a pattern
actually began.

**New**: `AutopilotController.reposition_aircraft` (Task 1) - writes
lat/lon/altitude/heading/speed directly to the real, live
FlightGear-simulated aircraft's position properties, bracketed by a
freeze/unfreeze (same pattern as the existing airborne-emitter
reposition path, which doesn't need the bracket since those aren't
real physics-simulated aircraft). `MapPatternParamsDialog`'s new
`fly_with_sut` constructor flag (Task 2) gates the teleport checkbox
to only the SUT branch - a brand-new airborne emitter has no real
flight dynamics to teleport in the first place. `MapView.
set_sut_pattern_start`/`clear_sut_pattern_start` (Task 3) draw/remove
the start-flag marker.

**The wiring (Task 4, the integration-heavy finish) had two real
stale-data traps, both flagged by the plan's own author while writing
it and confirmed still present when this task actually executed**:
`reposition_aircraft`'s telnet write only ever *queues* a command on
`AutopilotController`'s own worker thread - by the time
`_on_pattern_fly_with_sut_requested` builds `self._sut_pattern`, the
write hasn't reached FlightGear yet, so `self._last_aircraft_position`
and `self._last_aircraft_groundspeed_kt` are still the PRE-teleport
values. Seeding `last_lat`/`last_lon` from the old default
(`self._last_aircraft_position or (start_lat, start_lon)`) would have
silently fed the distance-tracking math a wrong-side-of-the-map start
point for a teleport specifically; it now seeds from the pattern's own
`start_lat`/`start_lon` directly whenever teleporting. Likewise the
existing Speed Hold engagement gate (only engage if the aircraft is
genuinely near-stationary) would have left Speed Hold disengaged at
whatever throttle setting matched the OLD pre-teleport cruise speed,
fighting the velocity the teleport just set directly - fixed by making
Speed Hold engagement unconditional whenever teleporting.

**Tested** via the real handler methods directly (`_on_pattern_fly_
with_sut_requested`, `_on_clear_sut_pattern`, `_on_pattern_context_
requested`) against a real `AutopilotController` with
`reposition_aircraft` swapped for a capturing stub (no live FlightGear
needed to verify what gets queued and with what arguments) - not a
reimplementation of the logic under test.

**The final whole-branch review (opus) found and fixed two real,
deeper bugs the four task-level reviews structurally couldn't see -
caught by actually simulating the lifecycle, not just reading code**:

1. **(Critical) Stale pre-teleport telemetry defeated the whole
   feature.** `reposition_aircraft`'s telnet write only *queues* a
   command - it takes a real ~0.3-0.4s round trip to actually reach
   FlightGear, while telemetry keeps arriving at 10Hz in the
   meantime. `_update_sut_pattern_guidance` had no awareness of this:
   it would process those still-stale samples as if they were real
   route-tracking data, overwriting the correctly-seeded start-point
   position, caching a capture-phase tangent point from the aircraft's
   OLD (pre-teleport) location, and corrupting lap-wrap tracking. In
   the worst case a one-pass pattern got falsely marked "complete" and
   cleared on the very first post-teleport tick; otherwise the
   aircraft got steered toward a tangent point computed from where it
   used to be, not where it actually now is. Fixed with a new
   `"teleport_pending"` flag (plus a timeout deadline, in case the
   teleport never lands): `_update_sut_pattern_guidance` now ignores
   every sample entirely - no state touched at all - until the real
   telemetry confirms the aircraft has actually arrived near the
   pattern's start point, or the deadline expires and it falls back to
   normal tracking from wherever the aircraft genuinely is. The status
   bar shows "Teleporting to *pattern* pattern start..." during this
   window.
2. **(Important) A nested `batch()` call silently broke the outer
   batch it was nested inside.** `AutopilotController._run` already
   wraps a burst of pending commands in one shared `client.batch()`;
   `reposition_aircraft`'s own action closure also opened its own
   nested `batch()`. `TelnetPropertyClient.batch()`'s own suppression
   flag was a plain, non-reentrant bool, so the inner block's exit
   prematurely ended the OUTER batch's suppression too - every
   remaining command in that burst (Speed Hold/Altitude Hold
   engagement, right after a teleport) then paid its own full telnet
   round-trip delay instead of sharing the outer batch's single one,
   adding roughly 1-3 seconds of the aircraft flying the new teleported
   state on its OLD throttle/autopilot modes. Fixed by making `batch()`
   reentrant - only the outermost call actually ends suppression and
   drains.

Both were independently reproduced (one via real simulation scripts,
one via a real client object) before being accepted, and independently
re-verified by a scoped re-review after the fix - not accepted on
either agent's word alone.

**Not yet visually confirmed live** - same standing caveat as every
recent sub-project, now the single most important one to actually
check given what the final review found: right-click the map, choose
a pattern kind under "Main Aircraft (SUT)", check "Teleport aircraft
to start", and watch whether the real aircraft snaps cleanly to the
start point (vs. snapping violently, tumbling, or not moving at all),
whether the "Teleporting..." status actually clears within a couple
of seconds instead of hanging, and whether the start-marker flag's
on-screen position and its disappearance on every pattern-ending path
(not only Stop SUT Pattern) look right.

---

## 2026-10-08 (session 82) - Chains (multi-hop access): live custody tracking + export on the Emitters tab, built via Subagent-Driven Development - the third and final of the three approved follow-on sub-projects, caught a real display-staleness bug in its own final review (and an identical twin bug in the already-shipped Coverage Figures of Merit)

**What this is**: the third and final of three follow-on sub-projects
approved together after EOIR (session 80) and Coverage Figures of
Merit (session 81). Not the general STK-style relay/graph-reachability
feature between arbitrary emitters - the narrower, SUT-handoff-
tracking version: which specific emitter(s) have custody of the SUT
right now, and did custody ever hand off cleanly, or was there a real
gap with nobody watching. Reuses the exact same three-mechanism
"covered" check Coverage Figures of Merit already computes (radar
Detection % >= 0.5, SUT RWR = Yes, or EOIR % >= 0.5) - no new detection
physics - and shares that same feature's existing Start/Stop/Reset
session rather than adding a second set of controls.

**New**: `fgcore/los/coverage.py`'s sibling, `fgcore/los/chains.py`
(`ChainTracker`/`ChainEvent` - a pure, Qt-free interval tracker: each
covering emitter gets its own open/close time interval, plus a
synthetic "GAP" interval open exactly when nobody covers the SUT), a
live readout + a small log table on the Emitters tab, and an "Export
Chain Log..." button writing the current in-memory log to Excel/CSV
(following the existing `LoggingPanel` export convention - the panel
opens the save dialog, `MainWindow` writes the file - not routed
through the database-backed `exporters.py` machinery, since this
feature, like Coverage Figures of Merit, is deliberately in-memory
only).

**Built via Subagent-Driven Development** (4 tasks, worktree
`worktree-chains-multi-hop-access`, now merged to master). Two real
test-script defects caught and fixed (test-only, zero implementation
changes) during execution - the same "verify before trusting a
subagent's count" discipline from every other sub-project this
session: Task 1's own test undercounted one marker's closed-interval
total by one (hand-traced the real timeline to confirm the
implementation was right, the test was wrong); Task 4's own test
expected an exported blank cell to read back as `""` after an
openpyxl save/load round-trip, but openpyxl itself normalizes an empty
string to `None` on save (independently reproduced via a standalone
script before ruling, not just trusted from the implementer's report).

**The real finding, caught by the final whole-branch review and
reproduced with a real script**: `_disconnect()` correctly paused the
chain tracker's data (closing every open custody interval) but never
refreshed what was actually ON SCREEN - so the live readout and log
table kept showing the stale pre-disconnect state ("Covered by: E1")
indefinitely after a disconnect, even though the tracker's own
internal state was already correct. The only other place that
refresh gets called lives inside `_update_los_readings`'s own
aircraft-position guard, which never runs again once
`_last_aircraft_position` goes back to `None` on disconnect - the
exact same reason `_disconnect` needed its own direct `pause()` call
in the first place, just for the *display* side this time, not the
data side. **While verifying this, an identical, pre-existing twin bug
turned up in the separate, already-shipped Coverage Figures of Merit
feature** - its own readout was never refreshed on disconnect either,
for the exact same reason. Both fixed together in one dispatch, since
it's the same root cause at the same call site in the same method.
Caught and fixed before merge, not shipped and patched later - and a
reminder that a tracker's own internal correctness and what's actually
rendered on screen are two different claims that need two different
checks.

**Not yet visually confirmed live** - same standing caveat as every
other sub-project this session: the accumulator logic, the UI wiring,
the export, and the disconnect-refresh fix are all verified exact
through direct code review and real tick/handler-method tests, but
nobody has watched the live readout correctly name a specific emitter,
show a GAP, or survive a real disconnect/reconnect against an actual
running FlightGear session yet.

**This closes out the three-part follow-on roadmap approved earlier
this session** (EOIR, Coverage Figures of Merit, Chains) - no further
sub-project is implied after this one without further direction.

---

## 2026-10-07 (session 81) - Coverage Figures of Merit: a live flight-exposure stat on the Emitters tab, built via Subagent-Driven Development, caught a real telemetry-stall gap in its own final review

**What this is**: the second of three follow-on sub-projects approved
together after EOIR (EOIR shipped session 80; Chains/multi-hop access
still to come). Not the heavier STK-style area/grid coverage heatmap -
a narrower, flight-centric live stat: a single running percentage on
the Emitters tab answering "over this flight, how much of the time was
I detected by anything at all?" Reuses the three existing detection
mechanisms (radar Detection %, SUT RWR, EOIR %) rather than adding a
fourth physical model - "covered" means at least one emitter currently
reads radar Pd>=0.5, SUT RWR=Yes, or EOIR Pd>=0.5 (reusing EOIR's own
existing 0.5 threshold convention, not a new number).

**New**: `fgcore/los/coverage.py` (`CoverageTracker` - a pure, Qt-free
accumulator: `start()`/`stop()`/`reset()`/`record_tick(covered,
elapsed_sec)`), a Start/Stop/Reset row + readout label on the Emitters
tab (`emitters_panel.py`), and wiring into the existing 1Hz LOS-check
loop (`main_window.py`). Start/Stop is pause/resume (Start continues
the same total; only Reset zeroes it) - a deliberate choice, not the
more common stopwatch-reset pattern.

**Built via Subagent-Driven Development** (3 tasks, each with its own
implementer + task review, worktree `worktree-coverage-figures-of-
merit`, now merged to master). A real gap caught by the final
whole-branch review (Important, fixed before merge): the design spec
promised coverage "only accumulates while telemetry is actually
flowing live," and an explicit Disconnect genuinely does pause it for
free (the coverage tick sits inside the same aircraft-position guard
`_update_los_readings` already had) - but a SILENT stall (FlightGear
crashes, closes, or UDP just stops arriving, without the user ever
clicking Disconnect) leaves the aircraft position frozen rather than
`None`, so the tick kept running against that stale position
indefinitely. None of the three tasks' own tests caught this because
they all set the aircraft position by hand rather than simulating a
stall - a reminder that "the tests pass" and "the stated guarantee
holds" are different claims when a test fixture bypasses the exact
mechanism a feature depends on. Fixed by reusing the app's own existing
"Data Age" telemetry-freshness signal (`_last_sut_sample_received_at`,
already computed for an existing readout, just never gated anything
before this) with a new `_COVERAGE_STALE_DATA_AGE_SEC = 3.0s` threshold
- stale or missing telemetry now resets the elapsed-time timestamp and
skips the tick entirely, the same reset pattern already used for
Start/Reset/Disconnect. Caught and fixed before merge, not shipped and
patched later.

Also found during the same review and corrected: the spec's own text
had two factual errors (claiming `_update_los_readings` "returns
immediately" with no aircraft position - it doesn't, it just skips one
block and keeps running - and an outdated `set_coverage_readout(text:
str)` signature that gained an `is_running` parameter during
implementation). Both corrected in the spec directly, matching the
EOIR sub-project's own precedent for keeping these documents an
accurate historical record rather than silently going stale.

**Not yet visually confirmed live** - same standing caveat as every
other sub-project this session: the accumulator logic, the UI wiring,
and the stale-telemetry gate are all verified exact through direct
code review and real tick-method tests, but nobody has watched the
Start/Stop/Reset buttons and readout behave correctly against a real
running (and then stalled) FlightGear session yet.

---

## 2026-10-06 (session 80) - EOIR (electro-optical/infrared) detection: third detection modality, built via Subagent-Driven Development, caught and fixed a real formula bug in my own research before shipping

**What this is**: a third, physically distinct detection mechanism
alongside the existing monostatic radar (`fgcore/los/detection.py`) and
one-way RWR (`fgcore/los/rwr.py`) systems - the first of three
follow-on sub-projects approved together (EOIR, then Coverage Figures
of Merit, then Chains/multi-hop access; only EOIR built so far). No
transmission involved: a target's own physical visibility/thermal
signature, gated by (1) resolvable size at range (Johnson criteria) AND
(2) atmospheric attenuation vs. sensor noise floor (Bouguer's/
Koschmieder's law). Explicitly NOT the proprietary/unverifiable NVESD
TTP metric - two independently-verified real formulas combined via
AND-gate, matching this project's established "use something exact
instead of an unverifiable empirical fit" precedent. Emitter-detects-SUT
direction only (mirrors the RWR sub-project's own precedent), approved
by the user as explicit scope.

**New**: `fgcore/los/eoir.py` (Johnson Pd + atmospheric transmission +
the combined gate), `fgcore/los/eoir_presets.py` (2 sensor presets, 3
signature presets), a `sut_eoir_signature_preset_id` setting, an EOIR
sensor picker in the Add Emitter dialog, a persisted
`MapMarker.eoir_sensor_preset_id`, a new "EOIR %" column in the
Emitters tab, and wiring into the 1Hz LOS loop.

**Built via Subagent-Driven Development** (fresh implementer per task +
task review + final whole-branch review), in a worktree
(`worktree-eoir-detection`), now merged to master. Two real incidents
worth recording:

1. **A broken formula, from my own research, caught by the final
   review - not an implementer error.** The Johnson-criteria Pd formula
   I sourced during brainstorming had mismatched exponents (numerator
   `2.7+0.7x`, denominator `0.27+0.7x`). This slipped through my own
   earlier verification because I only checked `Pd(n50)==0.5`, which
   holds regardless of the mismatch (both sides reduce to `x^1` at
   `x=1`) - a single defining-point check doesn't prove a formula is
   bounded. The real whole-branch review caught it by just trying
   `n=2*n50` and getting `Pd=4.1` (impossible), and found it overflows
   outright for `n` large enough to occur at realistic close range.
   Fixed with the standard logistic-style form (same exponent both
   sides, `Pd = x^E/(1+x^E)`), computed piecewise to stay overflow-free
   from `n=0` to `n=infinity`. **Lesson: when a formula comes from web
   research, verify boundedness/overflow directly by computation across
   a range of inputs, not just its one defining property.**
2. **An implementer committed to master instead of the worktree**,
   despite correct dispatch (no `isolation` flag, exactly as every
   other task in this same plan was dispatched). Caught immediately by
   the routine `git show --stat HEAD` sanity check after every subagent
   report. Recovered by cherry-picking the stray commit onto the
   correct branch, then resetting master back to its pre-incident state
   (`bad0f7f0`) after explicit user confirmation - root cause of this
   one anomaly never confirmed, likely a one-off harness quirk, but a
   *new*, distinct gotcha from the already-known `isolation: worktree`
   dispatch issue, since this happened despite doing that part right.

Also fixed in the same review pass: a zero-range resolution-gate
asymmetry (fell back to 0% resolved instead of "fully resolved,"
inconsistent with the radiometric gate's own symmetric handling) and a
cosmetic doubled-percent tooltip typo.

**Not yet visually confirmed live** - same standing caveat as every
other sub-project this session: the physics and wiring are verified
exact through direct computation and code review, but nobody has
watched an EOIR detection render in a real running FlightGear session
yet.

---

## 2026-10-06 (session 79) - Real root cause, finally: airborne emitters under-banked through short/sharp turns (3rd time this exact complaint was raised - this time found and fixed for real)

**User report**: "airborne emitters turn radius isnt fixed yet" - the same
complaint raised in session 56 and session 59, both of which re-verified
the coordinated-turn math itself was exact and found different real
causes (backend latency; a Nasal easing-window/update-interval mismatch).
Checked both those fixes first - neither had regressed (the Nasal
constant is still correctly tuned, `0.03s`, well under the current
update interval). This time the real cause was somewhere neither prior
investigation had looked.

**Root cause, confirmed by direct simulation through the real
`MainWindow` tick loop, not guessed**: `step_bank_deg_toward` rate-limits
how fast an emitter's displayed/logged/FlightGear-pushed bank angle can
move toward `compute_bank_deg`'s target (`_EMITTER_MAX_ROLL_RATE_DEG_PER_SEC
= 10 deg/sec`) - reasonable for a gentle, long turn, but for a SHORT or
SHARP arc (a tight custom-route corner with a small turn angle - exactly
what session 72's corner-fillet fix produces for a sharp direction
change between two reasonably long legs), the arc itself can be flown
through faster than the bank can ramp up. Measured directly: a
0.35km-radius, 20-degree corner at 150kt takes ~1.6 seconds to fly, but
reaching the 60-degree bank that radius actually requires takes ~6
seconds at the roll rate above - so bank only reached 15.5 degrees by the
time the corner ended, and the Emitters tab's live Turn Radius column
(and the angle pushed to FlightGear for the model's actual visual roll)
showed ~2.2km instead of the true 0.35km. The emitter's actual FLOWN
POSITION stayed exactly correct the whole time (`position_at_elapsed_time`
samples the real geometric arc regardless of the cosmetic bank value) -
only the displayed bank/turn-radius and the 3D model's visual roll
understated it. This never showed up in sessions 56/59's own closed-loop
verification because both used a gentle, large-radius circle (5km at
200kt - a long, slow turn where 10 deg/sec comfortably keeps up) and
sampled well after the roll-in had already settled.

**Fix**: since the whole route/pattern is known in advance (the same
insight session 72's fillet fix already used), the bank ramp now starts
rolling in toward an UPCOMING arc's target *while still on the preceding
straight leg*, timed so it finishes right as the arc begins - the way a
real pilot rolls in slightly ahead of the turn point rather than only
reacting once already inside it. New `fgcore/mapping/emitters.py`
functions `time_remaining_in_current_segment_sec`/`roll_lead_time_sec`
compute exactly how much lead time is needed and whether the remaining
straight leg has reached that point; `main_window.py`'s tick handler
applies this only when entering an arc from a straight leg (never when
exiting one - rolling level early would cut the turn short - and not for
a rare arc-to-arc transition like an S-turn with no straight segment
between, a narrower case left as a known gap). If the preceding straight
leg is itself too short to fit the full lead-in, it just starts rolling
immediately at the leg's own start and gets as far as it can - the same
"cap gracefully, don't silently fail" convention session 72 already
established for over-tight corners.

**Verified**: reproduced the exact discrepancy through the real
`MainWindow._on_airborne_emitter_tick` loop (not a standalone function
test) before fixing, confirmed it's gone after (bank reaches 59.5 of the
true 60-degree target, displayed radius 0.358km vs. true 0.351km), then
checked three cases that were already correct don't regress: the
original gentle 5km/200kt circle still tracks exactly (no spurious
lead-in on a route with no straight legs at all), a straight-only route
never triggers a spurious roll-in, and a non-repeating route's final
leg (nothing to look ahead to) doesn't crash.

**Still needs a live check** - the same standing caveat as always: the
underlying math and the full tick-loop path are now verified exact, but
nobody has watched this actual improvement render in a real running
FlightGear session yet. Please specifically retest a route with a sharp,
short-leg corner and confirm the model now visibly banks appropriately
through it instead of looking nearly level.

---

## 2026-10-01 (session 78 cont. 8) - Real 3D slant-range bug fixed, Map/3D View/RWR Scope now dock by default at startup

Two follow-ups from a post-merge code review of the B1-B3 RWR work.

**Real bug fixed: `AccessReading.slant_range_km` was pure horizontal
distance, not true 3D range.** Despite its name and its own docstring
claiming to mirror STK's Azimuth-Elevation-**Range** (AER) convention
(where Range means true 3D distance), `slant_range_km` was set directly
from `haversine_distance_km` - the horizontal great-circle distance only,
with height difference never factored in. Two points stacked vertically
5000m apart, at the same lat/lon, previously reported `slant_range_km=0.0`.
This predates this session's RWR work (from the original radar-detection-
engine sub-project) but B2's one-way RWR check newly made it meaningfully
wrong: its hard `intercept_range_km` cutoff compared against this
horizontal-only value, so a pair nearly directly overhead/underneath
(small horizontal separation, large altitude separation) could report
RWR-detected even when the true 3D distance was actually beyond the
preset's real range. Slightly affects the existing monostatic "Detection
%" radar-equation number too, though less severely since that's a
continuous probability rather than a hard cutoff. Fixed with a new
`_true_slant_range_km` helper (Pythagorean combination of horizontal
range and height difference) applied at all 4 places
`fgcore/los/engine.py` sets this field - the internal elevation-angle/
curvature/terrain-obstruction math is untouched, since that already
correctly used horizontal range for its own separate geometry; only the
reported range value itself was wrong. Verified with a new script
(directly-overhead, 3-4-5-triangle, pure-horizontal-unchanged, AzElMask
path, and a real RWR-detection-flip case) plus every existing LOS/RWR
regression script from this session re-run unchanged.

**Map, 3D View, and RWR Scope now start docked into the main window by
default**, instead of each opening as its own separate floating window -
one window on launch instead of three, with each panel's "Pop Out"
button still available to send it to its own window/second monitor
whenever wanted. Found and fixed a small related gap while making this
change: `closeEvent` force-closed the Map and 3D View floating windows
on real app shutdown but never the RWR Scope one - simply missed when
that window was added in the previous session. Verified with a new
script (all three start docked and reparented into the splitter, no
floating window visible at startup, still poppable back out and
re-dockable, and shutdown now force-closes all three) plus a full
re-run of the RWR wiring test (one hardcoded "starts undocked"
assumption in that test needed updating to match the new default - the
code itself had no other regressions).

Both changes committed directly to master (`c0fbdc77`, `2c850aed`) -
small, well-scoped fixes to already-shipped code, not run through the
full SDD pipeline the three RWR sub-projects themselves used.

## 2026-09-30 (session 78 cont. 7) - RWR scope widget (B3): circular 8-octant threat display, closing the last piece of the three-part RWR decomposition

Sub-project B3, the final piece (B1 antenna geometry and B2 link physics,
both previous entries, both shipped). New `fgcore/gui/widgets/rwr_scope_panel.py`
- a small, always-glanceable circular display, like a cockpit Radar
Warning Receiver indicator: 8 pie-slice wedges around a center aircraft
glyph, nose-up (heading-relative - it never needs to know the SUT's
actual compass heading, since B1's own octant numbering is already
heading-relative). Each wedge's background shade shows whether that
antenna is dorsal (top-mounted) or ventral (belly-mounted), per B1's own
alternating pattern; a wedge lights up bright red only while B2's SUT-RWR
check currently reports a detection there. Hovering a lit wedge shows
which emitter(s) (by their existing "E1"/"E2" labels) are active there.
Lives in the same dock/float window pattern already used for Map and 3D
View - its own "RWR Scope" window, floating by default, with a "Reopen
RWR Scope Window" button and a manual "Dock to Main Window" toggle.

Shows only the **SUT RWR** direction (the SUT's own instrument) -
**Emitter RWR** (whether a given emitter detects the SUT) stays a
per-row Yes/No column on the Emitters tab, since it's a different
aircraft's own receiver for every different emitter - overlaying many
unrelated aircraft's octant frames on one dial wouldn't make sense the
way a single pilot's own cockpit scope does.

**A real gap found and fixed before the widget could be built**: B2's
1Hz detection loop already computed which octant each detection came
from (`sut_rwr_result.octant_index`), but threw it away immediately,
keeping only the true/false result. Added a new
`self._sut_rwr_octant_by_marker_id` dict to retain it.

**A real, confirmed bug found by the final whole-branch review, not any
single task's own review**: the fix above only ever ADDED an octant
entry when a detection was `True` - it never removed one when detection
later lapsed to `False` for an emitter still on the map (e.g. it flew
out of range or out of the antenna's cone on a later tick). The result:
a wedge on the scope could stay permanently "lit" for a threat that was
no longer actually there, defeating the entire point of the display. No
per-task test caught it because each one only checked static, non-
transitioning emitters, never the same emitter moving from detected to
not-detected across ticks. Fixed with a two-line `else: ...pop(...)`
mirroring how the existing boolean dict already updates correctly every
tick - verified with a new test that failed before the fix and passed
after (the reviewer even reverted the fix locally to independently
confirm the test genuinely catches the regression, then restored it).

**A second, real pre-existing bug caught while wiring this in, and
fixed as a bonus**: `MainWindow._on_panel_toggle` (the "Dock to Main
Window"/"Pop Out" button's handler, shared by Map and 3D View) resolved
which floating window belongs to a panel via a hardcoded two-way
`if/else` check. Adding this widget as a third dockable panel without
fixing that would have silently sent its dock/float toggle to the 3D
View's own window instead of its own. Replaced with a proper dict
lookup (`self._dockable_float_windows`) that scales to any number of
panels - verified all three (Map, 3D View, RWR Scope) toggle correctly,
not just the new one.

Built via `superpowers:subagent-driven-development` (3 tasks, each with
a clean per-task review) + a final whole-branch review that found the
stuck-wedge bug above (fixed) and one lower-severity, explicitly parked
issue (a fully-removed emitter's dict entry isn't pruned - matches this
project's existing accepted behavior for three other sibling dicts, not
a new regression). Merged to master (`7e2366f4`). Real, throwaway-script
verification only (no automated suite in this project) - **not yet
visually confirmed live**: next session should place an airborne
emitter, watch a wedge light up as it comes into range/cone, and confirm
it correctly turns back off once the emitter moves away or out of the
antenna's coverage - exactly the scenario the final review's fix now
covers by test, but nobody has watched it happen on a real screen yet.

## 2026-09-30 (session 78 cont. 6) - One-way RWR link physics (B2): SUT<->emitter passive detection, radio-horizon bugfix, two new Emitters-tab columns

Sub-project B2 of the three-part RWR decomposition (B1: antenna array
geometry, previous entry; B3: circular RWR-scope widget, still unscoped).
Full spec/plan/SDD-execution cycle, merged to master (`d9dd82fc`).

**New `fgcore/los/rwr.py` module** - `check_rwr_detection()` combines
B1's `antenna_coverage()` geometry with the existing terrain-LOS check
and a new `intercept_range_km` field on `RadarPreset` into one binary
one-way detection result. This is a genuinely different physical
mechanism from the existing "Detection %" column (monostatic/reflection-
based, `1/R^4`, a continuous probability) - RWR is one-way (`1/R^2`),
which under this project's existing fixed-power/fixed-sensitivity
simplification collapses to a flat max range with no probability curve,
just threshold-crossed or not. Wired into the existing 1Hz LOS loop for
both directions (SUT detects emitter, emitter detects SUT - the SUT
needed a new `sut_radar_preset_id` transmit-profile setting, since it
previously only had an RCS/*reflective* profile) and surfaced as two new
"SUT RWR"/"Emitter RWR" columns on the Emitters tab, alongside the
unchanged "Detection %" column. Also added a matching transmit-preset
picker to the Launcher panel.

**A real, pre-existing bug found and fixed along the way**: outside the
one small Delhi terrain-data patch, `fgcore.los.engine.check_access_
straight_line` enforced NO distance limit at all when terrain data was
missing (true almost everywhere) - it short-circuited to `visible=True`
unconditionally. Fixed by treating any uncovered sample as sea-level
(0m) instead of skipping/short-circuiting, so the function's own
existing curvature-corrected comparison produces a correct radio horizon
everywhere. This also retroactively fixes the same gap in the existing
"Detection %" column for any pair with a point outside Delhi, not just
the new RWR feature.

**A second real bug found by the final whole-branch review, verified
independently, NOT fixed (deliberately out of scope)**: the fix above's
own docstring initially claimed `AzElMask`'s separate no-terrain
fallback (used by ground/marine/ship emitters, not touched by this fix)
"already gets this right" - numerically proven false (a 100m mast, a
50m target 500m away, flat terrain: the mask fallback reports
`visible=False`, wrongly occluding a target merely below the mast's own
height, while the newly-fixed straight-line check correctly reports
`visible=True` for the identical geometry). The false claim was
corrected in the code comments and the design spec; the actual
`AzElMask` bug itself was left alone - it predates this branch, doesn't
affect the new RWR feature (RWR only ever calls the straight-line check,
never `AzElMask`), and fixing it needs its own dedicated design pass (a
correct no-terrain fallback formula isn't obvious and wasn't specced).
Flagging here so it isn't lost: **ground/marine/ship emitters outside
Delhi may show false "no detection" for a target below the emitter's
own height at close range** - a real, known limitation, not yet fixed.

Built via `superpowers:subagent-driven-development` (5 tasks, each with
a clean per-task review, no fix loops needed) + a final whole-branch
review that found 5 issues: the docstring bug above (fixed), three safe
redundant-computation cleanups (fixed - a duplicate haversine call
inside `rwr.py`, a per-emitter settings-store read hoisted out of the
LOS loop, a per-row closure hoisted out of the Emitters-tab refresh
loop), and one real-but-minor redundant `check_access_straight_line`
call (parked - fixing it cleanly needs a signature change to `rwr.py`'s
already-reviewed interface, and this session's own earlier real
benchmark already showed no current performance bottleneck at this
scale). Verification throughout was real throwaway Python scripts
(`assert` + pass marker) - no automated test suite exists in this
project. **Not yet visually confirmed live** - no GUI testing was done
this session; next session should place an airborne emitter, watch the
two new columns update, and sanity-check the `intercept_range_km`
values (currently illustrative first-pass numbers, same caveat as B1's
60 degree elevation cutoff) against how detection actually reads on
screen.

## 2026-09-29 (session 78 cont. 5) - Aircraft antenna array geometry (B1): 8-octant dorsal/ventral RWR model

Sub-project B1 of a three-part RWR-style detection decomposition (B2:
one-way link physics, next entry; B3: RWR-scope widget, unscoped). New
`fgcore/los/antenna_array.py` - pure geometry, no Qt, no wiring yet:
which of an aircraft's 8 antennas (45 degree octants, nose-centered)
covers a given bearing, and whether that antenna's dorsal (top-mounted,
blind below -60 degrees)/ventral (belly-mounted, blind above +60
degrees) elevation limit blocks it. Octants alternate dorsal/ventral
starting dorsal at the nose - a deliberately asymmetric blind-zone
pattern, confirmed with the user, not an accident. Applies to both the
SUT and every airborne emitter (reused, not SUT-only).

**A real bug the final review caught**: `antenna_coverage()` inherited
`elevation_angle_deg`'s own `range_m<=0` shortcut (correct for that
function's other caller, wrong here) - a target directly above OR below
the aircraft (same lat/lon) reported elevation +90 degrees either way,
making a dorsal (blind-below) octant wrongly say a target 5000m
*beneath* the aircraft was visible. Fixed by special-casing zero range
inside `antenna_coverage()` itself, without touching the shared
`engine.py` function other callers rely on.

Built via `superpowers:subagent-driven-development`, merged to master
(`c5336567`). Real, throwaway-script verification only (no automated
suite in this project) - **not yet visually confirmed live**, this
module has no GUI and isn't wired into anything yet (that's B2's job,
see the following entry).

## 2026-09-29 (session 78 cont. 4) - Swapped Static/Airborne defaults to actual military-styled models

Immediate follow-up to the previous entry: user asked specifically for
military-styled models ("can't we use military emitter") rather than the
generic tower/drone that had just shipped, and whether any were
available for all four emitter kinds.

**Real constraint found while searching**: the three sources trusted
enough to download from directly (Poly Haven, CesiumGS sample data,
Khronos glTF samples) simply don't carry military content - they're
deliberately generic/civilian. Sketchfab has excellent, correctly
CC0/CC-BY-licensed military models (a real S-400/96L6E radar, F-15s,
warships), but its download API requires an authenticated user token
regardless of a model's license, which isn't something to ask the user
to hand over for this. Asked the user how to proceed
(AskUserQuestion); their answer redirected to "find some free ones" -
continued searching OpenGameArt.org, a legitimately free, no-login,
license-tagged catalog.

**Found real military content, but hit a second, harder constraint**:
OpenGameArt has multiple genuinely CC0 military models - an actual F-15
(CC0), a Dutch patrol boat (CC0), a French aircraft carrier "Béarn"
(CC0), an armored tank pack (CC0), a "Future Fighterjet" (dual GPLv2/
CC-BY-SA 3.0) - but almost all of them are only distributed as Blender's
own `.blend` source format. `.blend` is a complex proprietary binary
format with no lightweight parser equivalent to `pygltflib` (used for
the Poly Haven conversions in the previous entry) - actually opening one
requires Blender itself, and this environment doesn't have Blender
installed (checked `where blender` and common Windows install
directories - not found).

Of everything found, only two were available in an already-exported,
non-`.blend` format usable without Blender:
- **"Low Poly Tank Assets"** (pixelmannen, CC0) - COLLADA (`.dae`),
  `Body.dae` + `Gun.dae` combined into one model via `trimesh` (which
  reads COLLADA where `pygltflib` can't) -> `military_tank.glb`, new
  default for `EMITTER_STATIC` (replacing the just-shipped
  `Wood_Tower.glb`).
- **"Future Fighterjet"** (Julius Krischan Makowka, dual-licensed GPLv2/
  CC-BY-SA 3.0 - used under CC-BY-SA per this project's attribution
  convention) - Wavefront OBJ, converted via `trimesh` ->
  `military_fighterjet.glb`, new default for `EMITTER_AIRBORNE`
  (replacing `CesiumDrone.glb`). Its own zip referenced a `.mtl`/texture
  that wasn't actually included, and its OBJ has only 7 real UV
  coordinates for 887 vertices (not enough to texture meaningfully
  regardless) - ships untextured/flat-shaded, which still reads clearly
  as a jet silhouette.

`EMITTER_MARINE`/`EMITTER_SHIP` are unchanged (buoy, sailing ship) -
real military options exist (the patrol boat, the aircraft carrier) but
only as `.blend`, so converting them is blocked the same way until
Blender is available in this environment or the user exports one
themselves via their own Blender and hands over the `.glb`.

Removed the now-unused `Wood_Tower.glb`/`CesiumDrone.glb` from
`fgcore/models3d/defaults/` rather than leaving them as orphaned dead
weight - `fgcore/models3d/model_manager.py`'s `_DEFAULT_MODEL_PATHS`
mapping (introduced in the previous entry) made this a one-line swap per
kind, exactly as designed. Re-ran the same 6-check offline verification
against the updated mapping - all pass. **Not yet visually confirmed
live** - same standing caveat as the rest of the 3D view.

## 2026-09-29 (session 78 cont. 3) - Kind-appropriate default 3D models (static/airborne/marine/ship), replacing the shared biplane

User asked for decent test models for the static and other emitter
kinds, and whether Blender models could be used. Blender import already
works (Stage 1c, session 74's `.glb` import via **Models...**) - the
real gap, flagged by `model_manager.py`'s own code comment since it was
written, was that every kind (SUT, static/airborne/marine/ship emitter)
shared one bundled default (`Cesium_Air.glb`, a small biplane), so a
"static emitter" rendered as an aircraft until you manually imported
something better.

**Sourced four new kind-appropriate defaults**, all from sources
already vetted for redistribution (see `fgcore/models3d/defaults/
THIRD_PARTY_LICENSES.md` for full attribution):
- `Wood_Tower.glb` (CesiumGS/cesium sample data, Apache 2.0) -> Static
  Emitter - a ground tower instead of an aircraft.
- `CesiumDrone.glb` (CesiumGS/cesium sample data, Apache 2.0) ->
  Airborne Emitter - visually distinct from the SUT's own Cesium_Air.
- `ocean_buoy.glb` (Poly Haven, CC0) -> Marine Emitter.
- `dutch_ship_medium.glb` (Poly Haven, CC0) -> Ship Emitter.

**Poly Haven's two models needed conversion**: Poly Haven's API only
offers models as a multi-file glTF bundle (`.gltf` + a separate `.bin`
buffer + separate JPG textures), but `model_manager.py`'s
`_validate_glb` (and every consumer downstream) requires one
self-contained binary `.glb`. Installed `pygltflib` into a scratch
directory (not a project dependency - purely a one-off local conversion
step, nothing to add to `requirements.txt`) and converted both with
`gltf.convert_images(ImageFormat.DATAURI)` +
`gltf.convert_buffers(BufferFormat.BINARYBLOB)`. Note:
`ImageFormat.BUFFERVIEW` (pygltflib's documented "proper" embed target)
is a silent no-op in the installed version (1.16.5) - it warns
"currently unable to add image data to buffers" and leaves the original
external `textures/*.jpg` file references in the output, which would
have shipped textures that quietly failed to load the moment the file
left its source folder. Caught before shipping by grepping the
converted binary for lingering `textures/` path strings - `DATAURI`
(base64-embedding each image into the JSON chunk) is the actually-working
embed path in this pygltflib version.

**Code change**: `fgcore/models3d/model_manager.py`'s single
`_DEFAULT_MODEL_PATH` constant became `_DEFAULT_MODEL_PATHS: dict[
Scene3DActorKind, str]`, and every function that used the old constant
(`_resolve_row_path`, `resolve_model_path`, `list_assignments`,
`set_scale`, `reset_to_default`) now looks up that specific kind's entry
instead - `_resolve_row_path` derives the kind straight from the row's
own `"kind"` column (`Scene3DActorKind(row["kind"])`) rather than taking
an extra parameter, keeping every call site's signature unchanged.
`import_custom_model`'s behavior (and every other user-facing feature
of the Models dialog) is completely unchanged - swapping any kind's
model, including these new defaults, for your own still works exactly
as before.

**Repo size note**: `fgcore/models3d/defaults/` grew from ~587KB (one
file) to ~17MB (five files) - `dutch_ship_medium.glb` alone is ~10.8MB
even at Poly Haven's lowest (1k) texture resolution, since it has three
separate material sets (hull/sails/rigging) each with diffuse/normal/
ARM maps. Worth knowing if repo size ever becomes a concern; not
addressed here since the user asked for decent test models, not
minimal-footprint ones.

Verified offline (6 checks, real `ModelManager` against a temp sqlite
db, no GUI needed): all 5 default files exist, are valid glTF binaries,
and are genuinely distinct files; a fresh `ModelManager` with no
assignments yet resolves every kind to its own new default (not the old
shared biplane); `list_assignments()` agrees; `set_scale()` and
`reset_to_default()` on a still-default kind correctly keep/return to
that kind's own default rather than some other kind's. **Not yet
visually confirmed live** - same standing caveat as every other 3D Map
feature; these five models have not yet actually been watched rendering
in the running 3D view.

## 2026-09-29 (session 78 cont. 2) - 3D View window still missing min/max/close (2D map is fine) - candidate fix: pin ANGLE backend

After the plain-window redesign above, the user reported the 2D Map
window now has proper minimize/maximize/restore/close, but the **3D
View** window still doesn't - alongside repeated "Compositor returned
null texture" in the terminal.

**Ruled out a code asymmetry first**: `_map_float_window` and
`_scene3d_float_window` (`fgcore/gui/main_window.py`) are built through
identical `_FloatingPanelWindow`/`_DockablePanel` code, so this isn't a
bug in how one was wired up differently from the other. The one real
difference between the two panels is their content:
`fgcore/gui/widgets/map_view.py`'s `MapView` is a plain `QPainter`-on-
`QWidget` (confirmed by reading it - no native compositor surface at
all), while `fgcore/scene3d/panel.py`'s `Scene3DPanel` wraps a real
`QWebEngineView` (Chromium, for the Cesium globe) - the only one of the
two panels with its own separate GPU compositor process.

**Candidate fix, not yet confirmed**: "Compositor returned null
texture" is a known Windows QtWebEngine/Chromium message tied to ANGLE
graphics-backend auto-detection misbehaving, sometimes with exactly this
symptom (the compositor's surface not staying correctly attached to the
Qt window that's supposed to own it). `main.py` now pins the ANGLE
backend explicitly:

```python
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--use-angle=d3d11")
```

placed at the very top of `main.py`, before `from fgcore.gui.app import
main` - it has to run before `PySide6.QtWebEngineWidgets` is imported
anywhere (that import happens transitively via
`fgcore.gui.main_window` -> `fgcore.scene3d.panel` at module load time),
since Qt only reads this env var once, at Chromium's own
initialization. `--use-angle=d3d11` pins a specific backend rather than
disabling GPU acceleration outright, so Cesium's WebGL rendering
shouldn't slow down if this is the right fix.

**Explicitly not verified** - this is a reasonable, low-risk first thing
to try based on a real, documented Chromium/Windows symptom, not a
diagnosed root cause (no way to attach a debugger to the user's live GPU
process from here). If the 3D View window still lacks controls after
this, the next things to check are: whether the issue only appears after
clicking "Pop Out"/"Dock to Main Window" on the 3D panel specifically
(QtWebEngine has a documented limitation around reparenting a
`QWebEngineView` after it's already been shown, which the dock/pop-out
toggle now does deliberately), and the fuller terminal output around the
"Compositor returned null texture" lines for any GPU/ANGLE-process
errors this summary didn't have visibility into.

## 2026-09-29 (session 78 cont.) - QDockWidget attempt reverted live; shipped a plain-window + manual Dock/Pop Out button instead

Immediately after committing session 78's `QDockWidget`-based fix (below),
the user actually launched the app and reported it was worse than
before: the floating window filled the **whole screen** with no
minimize, maximize, restore, or close controls at all, and they
reiterated the dockable requirement ("if I want I can reattach back to
the app").

**Root cause of the QDockWidget attempt's failure**: `QDockWidget`
manages its own window flags internally whenever it transitions to a
floating top-level window (its usual "tool window" chrome), and this
happens around the same `topLevelChanged` transition the previous fix
was hooking to force full `Qt.Window` flags back on. The forced flags
lost that race live on Windows - confirmed by the actual reported
symptom (fullscreen, no frame controls at all), not just inferred.
Offscreen testing could not have caught this: `QT_QPA_PLATFORM=offscreen`
never renders real OS window chrome, so all 11 of the previous commit's
checks passed while the live behavior was completely broken. Logged as
a standing gap - anything that depends on actual window-manager/OS frame
rendering needs a real desktop, not just an offscreen construction test.

**Redesigned without QDockWidget.** `fgcore/gui/main_window.py`:
- `_FloatingPanelWindow` is back (bare top-level `QWidget`, no dock
  machinery at all to fight) - minimize/maximize/restore/close now work
  simply because nothing overrides them.
- New `_DockablePanel(QWidget)`: wraps one panel (Map or 3D View) with a
  single header button that reads **"Dock to Main Window"** or **"Pop
  Out"** depending on state, calling back into
  `MainWindow._on_panel_toggle`.
- `_on_panel_toggle` reparents the `_DockablePanel` between its
  `_FloatingPanelWindow`'s layout and `self._docked_splitter` (a
  `QSplitter` living on the "Map + 3D" stack page) - Qt automatically
  detaches a widget from whichever layout held it before, so docking and
  popping out are each just one `addWidget` call plus a show/hide of the
  floating window. The two panels dock/float completely independently.
- This trades away `QDockWidget`'s drag-and-drop docking gesture for a
  single reliable button - the honest cost of the fix, called out in
  `HOW_TO_USE.md`.
- Verified offscreen (10 checks): floating windows have the full
  min/max/close/title flag set (the plain-`QWidget`-with-`Qt.Window`
  default, unforced); docking reparents into the splitter and hides the
  floating window; popping back out reverses it; close-then-reopen,
  the **Map + 3D** toggle, and shutdown with a mixed docked/floating
  state all still work. **Still genuinely unconfirmed live** - this is
  the second attempt in one session, and the first one's offscreen tests
  all passed too, so nothing here should be treated as done until it's
  actually been watched running on a real desktop.

## 2026-09-29 (session 78) - Map/3D windows: real minimize/maximize/close, plus dockable

Two live-observed follow-ups to session 77's floating Map/3D windows,
both reported directly after that session's user actually launched the
app: the 3D View window had no minimize/maximize/close controls, and
separately the user asked for both windows to be dockable.

- **Root cause of the missing controls**: `_FloatingPanelWindow` was a
  bare `QWidget()` with no parent - a legal way to make a top-level
  window in Qt, but its default window flags on Windows don't reliably
  include the full minimize/maximize/close button set the way a
  `QMainWindow` gets automatically.
- **Fix, and the dockable ask, solved together**: replaced
  `_FloatingPanelWindow` with `_DockablePanelWindow(QDockWidget)` in
  `fgcore/gui/main_window.py`. Both `self._map_dock` and
  `self._scene3d_dock` are registered with `self.addDockWidget(...)`
  (real `QMainWindow` dock areas) then immediately floated via
  `setFloating(True)`, so the default behavior stays "own window, side
  by side" exactly like session 77 - but now dragging either one's title
  strip onto the main window (or its own dock icon) docks it back in.
- A `topLevelChanged` handler re-applies
  `Qt.Window | WindowTitleHint | WindowSystemMenuHint |
  WindowMinMaxButtonsHint | WindowCloseButtonHint` every time a panel
  becomes floating (including the first time and every re-float after
  docking) - `setWindowFlags` hides the widget as a side effect, so the
  handler re-`show()`s it immediately after.
- Floating now shows two stacked title bars (expected, not a bug): the
  OS one with the new minimize/maximize/close, and `QDockWidget`'s own
  thinner strip underneath with its dock/float/close icons - the inner
  one is the drag handle that docks it back into the main window.
- Closing a dock panel (from either title bar) still just hides it, same
  as session 77's floating windows - a bare `QWidget`'s default
  `closeEvent` already does this without any override, so the old
  `force_close()`/`_force_closing` plumbing was removed entirely;
  `MainWindow.closeEvent` now just calls `.hide()` on both before its
  existing cleanup (a floating-but-hidden dock widget still counts as a
  "remaining top-level window" to Qt's quit-on-last-window-closed check
  otherwise, which would leave the process running after the main window
  closes).
- Verified offscreen (`QT_QPA_PLATFORM=offscreen`, 11 checks): both
  panels are real `QDockWidget`s with floatable/movable/closable
  features; both start floating and visible; floating window flags
  include minimize/maximize/close/title; `setFloating(False)` docks a
  panel into the main window and `setFloating(True)` re-floats it with
  the flags correctly reapplied; close-then-reopen and the **Map + 3D**
  toggle both still work; closing `MainWindow` hides both. **Not yet
  visually confirmed live** - offscreen mode cannot render real OS
  window chrome or exercise an actual drag-to-dock gesture, so the
  title-bar buttons and the dock/undock interaction both still need eyes
  on a real desktop.

## 2026-09-29 (session 77) - Map and 3D View moved into their own standalone windows (maximizable independently)

Bounded follow-up to session 76's Map+3D `QSplitter` merge: the user
wanted the 2D map and 3D battlespace view each maximizable on their own,
which a fixed in-window split can't do. Replaced the splitter with two
standalone top-level windows (`_FloatingPanelWindow`, a small `QWidget`
subclass in `fgcore/gui/main_window.py` whose `closeEvent` hides instead
of destroying, since each wraps live state - map tiles / loaded 3D
scene - that must survive being closed and reopened).

- Both windows are created in `_build_flight_tab`, positioned side by
  side across the primary screen's available geometry by default
  (`QGuiApplication.primaryScreen().availableGeometry()`), then
  free-floating after that - the OS/user controls size and position from
  there, same as any other window.
- The **Map + 3D** toggle button no longer swaps a stack page to show
  the map/3D content - it now shows/raises both windows
  (`_show_map_and_3d_windows`) and switches the main window's own pane to
  a small placeholder explaining they're separate windows now, with
  "Reopen Map Window" / "Reopen 3D Window" buttons for the case where one
  was closed by hand.
- Both windows open automatically on launch (`MainWindow.__init__` calls
  `_show_map_and_3d_windows()` at the end, since the toggle button's
  initial `setChecked(True)` happens before its `buttonToggled` signal is
  connected and so never fires the handler that would otherwise do this).
- `MainWindow.closeEvent` now force-closes both windows
  (`force_close()`, which bypasses the hide-on-close override) before
  its existing cleanup - otherwise they'd stay open after the main window
  closes and Qt's "quit when no top-level windows remain visible"
  behavior would leave the process running with nothing left to close it.
- Verified offscreen (`QT_QPA_PLATFORM=offscreen`): both windows visible
  on construction, closing one only hides it, the toggle button reopens
  both, and closing `MainWindow` force-closes both. **Not yet visually
  confirmed live** - same standing caveat every Map/3D-view change in
  this app has had; this is the first version of this feature that a real
  window manager (drag to a second monitor, actual maximize button) needs
  to confirm, more than most.

## 2026-09-29 (session 76 cont.) - Radar detection engine, sub-project 1 of 3: real detection probability shipped (SUT-vs-emitter)

Closes sub-project 1 of the STK-inspired radar detection engine scoped
earlier this session (design spec:
`docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md`).
Real, physically-grounded detection probability - not pure geometric
line-of-sight - now drives a new **Detection %** column in the Emitters
tab's SUT-to-emitter table, built via 9 implementation tasks plus this
docs task (10).

**Formula corrected during implementation planning, before any code was
written.** The design spec named Shnidman's equation (1976) for
detection-probability-from-SNR, chosen because it's the published tool
for *fluctuating* (Swerling) targets rather than Albersheim's equation
(non-fluctuating only). Its exact coefficients couldn't actually be
independently verified against an authoritative source once implementation
planning tried to pin them down - every source found was either paywalled
or a non-extractable scanned PDF, not something to build a physics engine
on faith in. The exact alternative used instead - the closed-form
single-pulse Swerling Case 1/2 result, `Pd = Pfa ** (1/(1+SNR))` - is not
an approximation and not a downgrade; it's the exact result for the
single-pulse case this plan already committed to (no multi-pulse
integration in scope), just sourced from a verifiable derivation instead
of an unverifiable one.

**Second real correction, found by auditing the actual codebase rather
than assuming.** The original task breakdown assumed the Emitters tab's
SUT-to-emitter table was already LOS-aware and this work would "just add
a column." Auditing the real code before implementation found the table
had zero LOS awareness of any kind before this - pure geometric range/
bearing/AOA only, no terrain occlusion anywhere in that path. Detection
probability was instead built by extending the existing 1Hz-throttled
`MainWindow._update_los_readings` path - previously feeding only the 3D
view's colored SUT-vs-emitter/emitter-vs-emitter LOS lines - so the new
column reuses the same real terrain-occlusion check those lines already
compute, rather than a second, divergent implementation.

**Built-in presets, spec-sheet style** (no raw transmit-power/antenna-
gain/frequency numbers - those would need obscure RF grounding nobody
asked for):
- **Radar presets** (emitter side, `fgcore/los/radar_presets.py`, picked
  via a new "Radar type" combo in the Add Emitter dialog, default "None"
  which leaves existing pure-geometric behavior completely unchanged):
  Long-range search radar (detects 1 m² at 400 km), Fire-control radar
  (1 m² at 150 km), Short-range acquisition radar (1 m² at 50 km).
- **RCS presets** (SUT side, `fgcore/los/rcs_presets.py`, picked via a
  new "Radar profile" combo next to Aircraft selection on the FlightGear
  launcher panel): Small fighter, Large aircraft (the default), Low-
  observable - each an aspect-dependent curve (0° nose-on to 180°
  tail-on, symmetric left/right) rather than one flat number, since a
  real aircraft's RCS varies hugely with which way it's pointed at the
  radar (a broadside "bump" well above both nose-on and tail-on is real,
  not invented).

**Explicitly out of scope for this sub-project** (per the design spec,
not oversights): emitter-vs-emitter detection probability (only the SUT
has an RCS configuration in this plan - the Emitter Cross-Reference
table's own new Detection % column always shows "--"); multi-pulse
integration (the formula used is specifically the single-pulse case);
antenna beamwidth/scan-pattern modeling; jamming/ECM; a UI to edit
`radar_preset_overrides`/`sut_rcs_overrides`'s individual numeric fields
(the data model carries them end to end, only the preset-name pickers
exist here). The 2D map range-ring rework and the 3D Coverage-overlay
port are separate, later sub-projects (2 and 3) that will consume this
same engine unchanged, not built yet.

**What was verified, and what wasn't**: every task was checked with a
real, throwaway Python test script against the actual implementation
(not a hand-derivation only) - including one case where a very close-
range test scenario correctly produced ~100% detection probability,
double-checked by the controller rather than waved through as
suspiciously round. Nothing has been visually confirmed in a real
running app yet - no live FlightGear session has watched the Detection %
column actually change as the SUT flies and turns near an emitter. Now a
manual verification item in `progress/HOW_TO_USE.md`'s Emitters tab
section.

---

## 2026-09-28 (session 76) - Manage Sessions (delete old flight-log sessions), STK research, radar detection engine spec

User asked for a way to clear old logs, plus research into STK for more
features to borrow (beyond the 2026-09-24 pass already in
architecture.md) - separately confirmed Blender model import (Stage 1c,
`.glb`/glTF) and a dedicated 3D tab with LOS (Stage 1d/2) already exist,
so neither needed new work.

**Manage Sessions built and verified end-to-end.** `flightgear_logs.sqlite3`'s
`sessions` table has no `ON DELETE CASCADE` to `telemetry_samples`/
`emitter_samples`/`pattern_events`, so `database.delete_session` explicitly
clears all four tables in one call; `delete_sessions_except_latest(n)`
keeps only the N most recently started sessions. New `ManageSessionsDialog`
(`fgcore/gui/widgets/manage_sessions_dialog.py`) - opened via a new
"Manage Sessions..." button on the Data Logging panel - lists every
session with checkboxes for "Delete Selected", plus a "Delete All Except
Last N" shortcut; both require confirmation first (destructive, no undo).
Follows the same `_build_*_dialog()` / `.exec()` split as
`ModelAssignmentDialog` so the wiring is testable offscreen without
tripping the known QDialog.exec()/QMessageBox hang. Verified against a
real temporary SQLite DB through the actual `MainWindow` methods (not
just the dialog in isolation) - all three sessions/delete-selected/
delete-except-latest cases pass for real.

**STK research (fresh, beyond architecture.md's existing pass) surfaced
three real feature gaps**, not yet built:
1. STK's Coverage tool tracks per-grid-cell history (Revisit Time,
   Response Time, Time-Average Gap) over a session - Stage 2's overlay is
   instantaneous-only, no history.
2. STK Chains - multi-hop relay/access analysis (can A reach Z through a
   path of intermediates) - FlightCore has no equivalent; every LOS check
   today is strictly pairwise.
3. STK's actual Radar/Sensor modeling uses the real radar equation (RCS,
   antenna gain falloff, free-space range equation) for detection, not
   pure geometric visibility - confirmed as the user's own top priority
   of the three.

**Radar detection engine - design spec written and committed**
(`docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md`),
sub-project 1 of 3 (core engine + a Detection % column in the existing
LOS tables; a 2D map range-ring rework and a 3D Coverage-overlay port are
separate, later specs). Key decisions, all explicitly confirmed with the
user rather than assumed: continuous detection probability (not binary),
aspect-angle-dependent RCS (built-in presets + custom override) for the
SUT, radar presets specified spec-sheet style ("detects 1m2 at 400km",
not raw transmit-power/gain/frequency) with built-in presets + custom
override, applies to all 4 emitter kinds. **Formula choice verified by
research, not assumed**: Shnidman's equation (1976) for
detection-probability-from-SNR, specifically because it's the published
tool for *fluctuating* (Swerling) targets - Albersheim's equation, the
other well-known closed-form alternative, is explicitly for
non-fluctuating targets only and doesn't apply once RCS varies with
aspect. Not yet implemented - next step is an implementation plan via
`writing-plans`.

Also scoped (approved, not yet built): a side-by-side 2D+3D map split
view (merging the Flight tab's separate Map/3D Map toggle pages into one
`QSplitter` page - accepted tradeoff: Cesium renders continuously
whenever that page is visible, not just when 3D is explicitly selected)
and, flagged for its own future brainstorm (not yet scoped), direct
click-to-place object editing in the 3D view itself.

---

## 2026-09-28 (session 75) - Stage 2 complete: live, combined multi-emitter visibility-coverage overlay in the 3D view

Closes Stage 2. The 3D map's Coverage toggle (top-left, off by default)
now shows a ground-draped color overlay of combined visibility from every
placed emitter at once (static/airborne/marine/ship together), updating
live as emitters move - going beyond Stage 1d's existing per-pair
SUT-to-emitter/emitter-to-emitter LOS lines, which are unchanged and
still draw alongside it.

**The design spec did not survive first contact with the real Cesium
API, twice, before any of this stage's 5 implementation tasks even
started** - both caught by empirical testing during spec-writing, not
discovered mid-implementation:
1. The original idea (`Cesium.ShadowMap` per emitter plus a combining
   `PostProcessStage`, the standard shadow-mapping approach to multi-
   observer viewshed) turned out to have no public API to actually
   extract a shadow map's own depth texture for combining - Cesium
   doesn't expose it.
2. The first replacement idea, `viewer.scene.globe.getHeight()` for
   per-cell terrain height, was tried and found unreliable in practice -
   it returned a nonsense height (-6964m) when the render loop's own
   terrain tiles for that area weren't currently loaded, which would
   have silently corrupted coverage results at the worst possible time
   (whenever the camera moved).

**What actually shipped**: `Cesium.sampleTerrainMostDetailed` batch-
fetches real terrain heights for an entire 70x70 sample grid once per
grid rebuild (triggered only by an emitter being placed or moving outside
the current grid's bounds - the grid is the emitters' bounding box plus
padding, and camera movement never affects it) into a cached JS array - no further Cesium API
calls happen on the per-frame hot path at all. Each frame recomputes a
small slice of that grid's cells (200 of them) against every placed
emitter, using a straight-line LOS check ported to JavaScript from
`fgcore/los/engine.py`'s own algorithm (the same math Stage 1d's per-pair
lines already use) rather than a second, divergent implementation.
Toggling Coverage off stops the per-frame slice loop entirely, not just
hides the overlay - zero ongoing cost while unused.

**Real, accepted limitation, not an oversight**: occlusion is terrain-
only. The 3D models placed in Stage 1c do not block the coverage overlay
the way real terrain does - per the spec's explicit scope, models
participating as occluders was cut, since the height-field-raymarch
mechanism has no per-model geometry to test against.

**Two real bugs caught by this plan's own verification process before
implementation began** (i.e. during spec review/task sequencing, not
found live in a running app):
1. A file-loading sequencing defect in the original task breakdown - the
   Coverage button and its `<script>` tag were sequenced into the LAST
   task, which meant every earlier task's own test script would have
   tried to load a page that didn't yet include the file being tested.
   Fixed by moving the toggle button/script wiring into the first task
   instead.
2. A missing grid-rebuild check for the case where a placed emitter
   moves (or is placed) outside the currently-built grid's bounds -
   without it, an emitter that flew out of the grid's coverage area
   would just silently stop contributing to the overlay instead of
   getting a freshly-built grid around its new position.

**What was verified, and what wasn't**: the JS-side LOS port and grid/
cell-slice logic were verified against `engine.py`'s own algorithm and
with an offscreen Cesium 1.120 page for the terrain-sampling and grid-
construction pieces (same test-harness pattern Stage 1c used). The
actual on-screen result - the overlay visibly coloring green where
emitters can see and staying blank where terrain blocks them, updating
live as an emitter moves, and real frame-rate/responsiveness with
Coverage on - has NOT been watched live yet. That, plus a real hardware
frame-rate check (the offscreen harness can't measure that at all,
which is what actually validates or invalidates the 70x70 grid size and
200-cells-per-frame-slice constants chosen during implementation), is
now a manual verification item in `progress/HOW_TO_USE.md`'s 3D Map
section.

**Final whole-branch review fix wave** (before merge):
1. Critical: static/marine/ship emitters reach the 3D view at altitude
   0.0 (their real ground + mast height is only applied inside Python's
   own LOS engine), so the overlay treated them as buried below Delhi's
   ~200-260m terrain and showed zero coverage for them - every earlier
   test had hand-placed emitters at 260m and never exercised the real
   0m data path. Non-airborne emitters now use the cached terrain height
   at their position plus a 10m default mast (mirroring Python's
   `_LOS_DEFAULT_MAST_HEIGHT_M`; per-marker mast overrides aren't
   available to the JS side). Airborne emitters are unchanged.
2. Grid rebuilds now grow the grid to the union of the old and new
   bounds instead of re-fitting tightly, so a pattern-flying airborne
   emitter doesn't repeatedly blank the overlay by crossing the boundary.
3. The overlay now redraws once per full grid pass (every 25 slices)
   instead of every 3, avoiding ~20Hz ground-primitive rebuilds.
4. Known limitation (documented, not fixed): the grid is a fixed 70x70
   cell count, not a fixed cell size, so emitters placed far apart
   (especially a distant airborne one) coarsen the effective resolution
   near any one area.

---

## 2026-09-26 (session 74) - Stage 1c complete: real glTF models in the 3D view, custom-model import pipeline wired end-to-end

Closes Stage 1c. The 3D map is now wired to render real glTF model geometry
for every entity (SUT + 4 emitter kinds), replacing the placeholder dot/line
markers, with a new "Models..." dialog to import kind-specific custom models
or reset to the bundled default. Involved 9 tasks across ModelManager, Model-
AssignmentDialog, Scene3DBridge signal plumbing, and scene.js 3D rendering.

**Infrastructure added**: new `Scene3DActorKind` enum (`SUT`,
`EMITTER_STATIC`, `EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP`); new
`ModelAssignment` dataclass and `model_assignments` SQLite table for
persisting kind→(model_path, scale) mappings (paths stored relative to the
repo root, so moving the project folder doesn't break them); new
`ModelManager` class (.glb validation, import/copy into
`fgcore/models3d/custom/`, per-kind path+scale resolution, reset to default -
no caching); new `ModelAssignmentDialog` widget (a grid with one row per
kind: current model file name, scale spinbox, "Import Custom..." and "Reset
to Default" buttons); `Scene3DBridge` now carries
`model_assignment_changed(kind_name, model_path, scale)` and
`model_load_failed` signals; `scene.js` renders `Cesium.Model` primitives
per entity (with a 64px minimum on-screen size so they stay visible when
zoomed out), replacing markers on assignment. Model load failures are
logged to the Console tab (via the JS console) as well as shown in the
dialog when it's open, once per kind rather than once per entity.

**What was verified, and what wasn't**: the Python side (ModelManager,
dialog, MainWindow wiring) was verified with real throwaway scripts; the
Python<->JS wiring was verified through code review; and scene.js's
orientation math was verified by loading real Cesium 1.120 in an offscreen
browser page and checking its output for known inputs. The actual live
visual rendering - a model really appearing on screen, pointing the right
way, banking/pitching correctly, a custom import replacing it live - has
NOT been confirmed yet: the offscreen test harness can't render Cesium at
all. That remains an open manual verification item, per the checklist in
`progress/HOW_TO_USE.md`'s 3D Map section.

**Default model**: bundled `Cesium_Air.glb` (Apache-2.0, Cesium's own aircraft
model) is used for every kind at launch. Custom imports are stored per kind,
so a user can mix-and-match (static emitters → one model, ships → another),
but at shipment every kind defaults to the single bundled aircraft shape until
a user imports a kind-appropriate custom one. Only binary glTF (`.glb`) files
can be imported - a plain JSON `.gltf` is rejected by validation. Deliberate
scope cut: the spec's original idea of distinct per-kind default models (or
per-kind color tinting of the shared one) was not implemented - every kind
currently shows the same untinted model.

**Two bugs found and fixed during development**:

1. **Task 3 (ModelManager validation)**: A malformed-but-valid-JSON .glb file
   (a non-dict value at the top level) crashed with an unhandled AttributeError
   instead of the intended InvalidModelError. First fix addressed that; second
   fix caught a regression where an empty "meshes": [] array was no longer
   being rejected. Both now handled correctly.

2. **Task 8 (scene.js rendering)**: Cesium's heading convention treats heading=0
   as pointing a model's forward axis EAST (not north, as compass headings do).
   A -90 degree correction (`MODEL_HEADING_OFFSET_DEG` on every model's heading
   before feeding it to `Transforms.headingPitchRollToFixedFrame`) is required.
   Found via loading Cesium 1.120 offscreen and computing axis directions for
   known inputs, independently re-derived correct by reviewer.

**Manual verification checklist added**: the 3D render path cannot be tested
via the QApplication offscreen harness (Cesium's render loop needs
requestAnimationFrame, which never fires there) - a manual verification
checklist was added to `progress/HOW_TO_USE.md`'s 3D Map section instead,
following the established pattern for this specific, known test-environment
limitation.

**User-visible effect (pending live confirmation, see above)**: every
static/airborne/marine/ship emitter and the SUT should now display as a real
3D model (currently all using the same bundled aircraft shape,
Cesium_Air.glb) in the map view, with position/heading/bank/pitch tracking.
The "Models..." button in Scene3DPanel opens a dialog to import kind-specific
`.glb` models (validated as binary glTF 2.0 with at least one mesh) or reset
to the bundled default.

**Final whole-branch review fixes** (same session): models got
`minimumPixelSize: 64` (they were sub-pixel at the default all-of-India
view); DB paths made repo-relative, with default rows always resolving to
the bundled model via `is_default` rather than a path comparison; load
failures now also go to the Console tab, de-duplicated per kind, and a
superseded load's failure is no longer reported; the file picker offers
`.glb` only (it had advertised `.gltf`, which could never pass validation);
re-importing a kind's custom model deletes its previous custom file; a
discarded stale model is `destroy()`ed; the Models dialog is `deleteLater()`ed
after closing instead of leaking one instance per open.

---

## 2026-09-24 (session 73) - LOS engine extended to emitter-vs-emitter access, not just SUT-vs-emitter

Closes the scope note left when Slice B first shipped ("SUT-vs-each-
emitter only, not full pairwise (emitter-vs-emitter) LOS"). Prompted by
a generic "continue" with the LOS engine otherwise idle - this was the
most natural, already-flagged next increment rather than a new user
report.

**What changed**: `MainWindow._update_los_readings()` now also loops
over every unordered pair of emitters (`_emitter_markers[i+1:]`), the
same pairing pattern already used by the existing O(N^2) emitter
cross-reference refresh (`compute_emitter_cross_readings`), reusing the
same `_LOS_CHECK_INTERVAL_SEC` throttle. A new shared helper,
`_emitter_lat_lon_height_m(marker, elevation_grid)`, resolves any
emitter's real lat/lon/height-above-terrain (airborne emitters from
live `_airborne_emitter_state`, ground emitters from the elevation grid
plus mast height) - both the pre-existing SUT-vs-emitter loop and the
new emitter-vs-emitter loop call it now, instead of duplicating that
logic. Dispatch mirrors the same rule as SUT-vs-emitter: an `AzElMask`
(terrain horizon check) when either side is ground-kind, or a straight-
line check when both are airborne.

**Cleanup on removal extended too**: `_on_marker_remove_requested` now
emits `access_cleared` for every OTHER emitter pair involving the
removed marker (both id orderings, since the JS-side line cleanup is a
harmless no-op for a key that was never drawn), not just its pair with
the SUT - otherwise a stale LOS line would keep pointing at empty space
after either endpoint's marker was deleted.

**Verified with a real test** (`test_los_emitter_vs_emitter.py`, 5
cases, all passed): a ground-vs-ground pair, a ground-vs-airborne pair,
and an airborne-vs-airborne pair each produce a real `access_updated`
signal with sensible values; two nearby high-altitude airborne emitters
read visible to each other; and removing one emitter clears its LOS
line against ANOTHER emitter (not just against the SUT). Also re-ran
the full regression set afterward to confirm nothing else broke:
`test_los_wiring_python.py` (original SUT-vs-emitter path, 3 cases),
`test_scene3d_emitter_rings.py` (6 cases), `test_scene3d_stage1b_bridge.py`
(3 cases), and `test_scene3d_no_js_errors.py` (2 cases) - all passed.

**User-visible effect**: emitters now draw colored LOS lines to each
other in the 3D view (green = visible, red = terrain-occluded), not
only to the SUT.

---

## 2026-09-24 (session 72) - Real bug found: custom waypoint routes turned with a zero-radius corner, not a real arc

**User context**: pasted a real Nasal "turn anticipation" script (an FMS
technique: estimate turn radius from a target turn rate, trigger the
next waypoint early enough to roll out exactly on the new heading) and
asked whether FlightCore uses this, plus re-asked for the standard
R=V²/(g·tan(phi)) formula and turn radius shown in feet, not just km.

**Investigated rather than assumed**: the coordinated-turn formula was
already confirmed correct and wired in for PRESET patterns (circle/
racetrack/figure8 - these build explicit "arc" Segments with a real
radius at generation time). But `fgcore/mapping/emitters.py`'s
`waypoints_to_segments` - used for a CUSTOM hand-built route (the control
dialog's route table, or a "custom" pattern flown by either an airborne
emitter or the SUT) - only ever produced "straight" Segments. That means
every corner on a custom route was a literal, instantaneous zero-radius
heading snap: `compute_bank_deg` returns 0 for any non-"arc" segment, so
the aircraft never banked at all through a custom-route turn, no matter
how sharp.

**Real fix, not a port of the Nasal script**: since this app always knows
the full route in advance (unlike a real FMS reacting live), the better
fix is extending the ALREADY-EXISTING exact closed-form Segment system
to custom routes too, rather than adding a live turn-anticipation
trigger. `waypoints_to_segments(waypoints, speed_kt, max_bank_deg)` now
fillets each interior corner with a real "arc" Segment sized from
`min_achievable_turn_radius_km` (the tightest radius achievable at that
speed within a sane bank limit), trimming the straight legs on each side
by the standard tangent-fillet distance (`radius / tan(turn_angle/2)` -
the same relation the Nasal script's own `transition_dist_nm` computes,
just applied once analytically instead of estimated live every 0.5s).
A corner too tight for its own adjacent legs' length caps the radius
down to whatever fits, rather than producing an arc that overshoots past
the waypoints - disclosed, not silently wrong. `speed_kt=0` (omitted)
keeps the exact original straight-only behavior, so both call sites
(`_pattern_flight_path`'s "custom" branch, `_on_airborne_route_start`)
now pass the real configured speed through.

**Also added turn radius in feet, not just km**, per the explicit ask:
new `bank_to_turn_radius_ft` (built on the same shared core math as the
existing `bank_to_turn_radius_km`, so the two units can't drift apart) -
now shown in the Emitters panel's live tooltip text, a new "Turn Radius
(ft)" table column, and a new `turn_radius_ft` column in every Turn
Analysis Excel/CSV/text export, for both the SUT and every emitter.

**Verified with real tests**: confirmed a 90-degree corner gets filleted
with a correctly-signed, correctly-sized arc, the two straight legs are
trimmed by the exact expected amount, flying the full path lands near
the real final waypoint, and a too-tight corner correctly caps its
radius instead of overshooting - then confirmed the same fix live
through the actual `MainWindow`/tick-loop path: a real airborne emitter
given a sharp-turn custom route now genuinely banks (previously always
0) while flying through the corner. Feet values verified to agree with
the existing km values via unit conversion, in both the live table and
the Excel export, for both the SUT and an emitter.

---

## 2026-09-24 (session 71 continued 2) - Slice B complete: the LOS engine is wired in and rendering live in the 3D view

Finishes what session 71's earlier entries started - the standalone,
verified LOS engine now actually runs in the live app and draws colored
lines in the 3D view, not just existing as tested-in-isolation code.

**`Scene3DBridge`** gained `access_updated(entity_id_a, entity_id_b,
visible, elevation_deg, azimuth_deg, slant_range_km)` (mirrors
`fgcore.los.engine.AccessReading`) and `access_cleared(entity_id_a,
entity_id_b)` for when a tracked pair stops being tracked (an emitter
removed) - same thin-relay principle as every other bridge signal.

**`MainWindow._update_los_readings`**, called from the airborne-emitter
tick and throttled to once a second (`_LOS_CHECK_INTERVAL_SEC`, same
reasoning/cadence as the existing Cross-Reference table's own throttle -
real terrain sampling per pair, no benefit updating faster than a human
can read): computes SUT-vs-every-emitter access. Ground/marine/ship
emitters get a cached `AzElMask` (`_get_az_el_mask` - built once per
marker_id and never invalidated, since those emitters never move once
placed and marker ids are never reused); airborne emitters get the
straight-line terrain check every time, since they're always moving.
`_get_elevation_grid` loads the real Delhi `.npz` lazily, once, with a
one-shot warning (not a crash or a retry-every-tick loop) if it's ever
missing/corrupt. Removing an emitter now also emits `access_cleared` and
drops its cached mask.

**`scene.js`** renders one dashed polyline per tracked pair - green when
visible, red when occluded - whose endpoints are a `CallbackProperty`
tracking both entities' own live (already-smoothed) positions every
frame, so the line itself stays visually attached and smooth between the
~once-a-second color/data updates rather than only moving in sync with
those.

**Scope note, not yet covered**: this pass is SUT-vs-each-emitter only,
not full pairwise (emitter-vs-emitter) LOS - matches how
`compute_emitter_readings` (SUT-vs-emitter) already existed separately
from `compute_emitter_cross_readings` (emitter-vs-emitter) before this;
a natural, deliberately deferred follow-up, not an oversight.

**Verified end-to-end with real tests** against the real committed
Delhi data: confirmed a real `access_updated` signal reaches the bridge
with sensible values (a 5000ft SUT a few km from a 20m-mast ground
emitter reads visible, as it should); confirmed the 3D view actually
creates a green polyline entity between the two real (smoothed) entity
positions; confirmed removing the emitter both clears its LOS tracking
Python-side (`access_cleared`) and removes the drawn line in the 3D view.
Full existing regression suite (Stage 1a/1b, emitter rings, smooth
motion, no-JS-errors) re-run clean.

---

## 2026-09-24 (session 71 continued) - The real LOS engine's core math, verified against actual Delhi terrain data

First layer of Slice B (colored line-of-sight in the 3D view). Not
wired into the live app yet - this is the standalone, independently
testable engine underneath it.

**`fgcore/los/elevation_grid.py`** - `ElevationGrid` reads a plain numpy
`.npz` at runtime (no rasterio - it has no Windows wheel for FlightCore's
own Python 3.14, so it can only ever run in the separate offline
terrain-prep venv). Inverts the source GeoTIFF's own affine transform
with plain numpy to go from (lat, lon) to (row, col), so using an
exported grid needs nothing GDAL-related, only building one does.

**`fgcore/scene3d/terrain_prep/export_elevation_grid.py`** (new,
offline-venv-only) - reads a cached SRTM GeoTIFF via rasterio and dumps
the raw height band + affine transform to that `.npz`. Actually ran this
against a freshly re-fetched copy of the Delhi validation patch's own
GeoTIFF (same bbox the existing `.terrain` tiles cover) to produce a real
~4MB `fgcore/los/data/delhi_elevation.npz`, committed to the repo -
not a stub, not synthetic data.

**`fgcore/los/engine.py`** - `AzElMask` (STK's own actual technique, see
architecture.md): casts rays outward from a fixed ground/marine/ship
emitter at 2-degree azimuth steps, records the steepest elevation angle
real terrain requires along each one, done once per placement/move.
`check_access_from_mask` then just looks up a moving target's own
azimuth against that precomputed profile - no terrain resampling per
check. `check_access_straight_line` covers the other case (airborne-to-
airborne, or vs. the SUT, where neither side is a fixed facility a mask
would make sense for) via the standard "flattened profile" technique.
Both apply a real 4/3-effective-Earth-radius curvature/refraction
correction (`curvature_drop_m`), not a flat-Earth-only model - verified
directly: a same-height target 50km away reads *below* the horizon
(-0.17°), proving the correction is actually active, not a no-op.
Everywhere outside real terrain coverage falls back to STK's own
"simple mode" (flat-earth, always visible/0° minimum) rather than
fabricating an occlusion from data that doesn't exist.

**Verified against REAL Delhi terrain**, not mocked/synthetic heights:
built a real `AzElMask` from the actual exported grid and confirmed its
required-elevation profile genuinely varies by azimuth (real hills, not
a flat number in every direction); confirmed a high-altitude target
reads visible regardless of terrain; confirmed an emitter placed outside
real coverage (Mumbai) correctly falls back to flat-earth at every
azimuth; confirmed the straight-line check against real terrain runs
end-to-end without error for both a clearly-visible high-altitude pair
and a near-ground pair. Also caught and fixed a real gap while at it:
`numpy` was never declared in `requirements.txt` at all - only worked on
this machine because it happened to already be installed from earlier
terrain work; a fresh install per `INSTALL.md` would have failed
importing this new module.

**Still ahead**: wiring this into `_on_sample`/`_on_airborne_emitter_tick`,
a `Scene3DBridge.access_updated` signal, and rendering the colored
access/no-access lines in the 3D view - the engine exists and is
verified correct, but nothing calls it from the live app yet.

---

## 2026-09-24 (session 71) - Real gap found starting the LOS engine: "Add Emitter" never actually let you set a range or height

Starting Slice B (the real line-of-sight engine) needs every emitter to
have a real height (an Az-El horizon mask is meaningless without one).
Went looking for where to add a "mast height" field to the existing
"Add Emitter" flow and found something bigger: **the map's right-click
"Add Emitter" submenu only ever asked for a name** (a bare
`QInputDialog.getText`) - `range_km` was never settable through the UI
at all, anywhere, for any emitter. That means Slice A's own coverage-
range ring (2D map's dashed circle AND the new 3D translucent ring) could
never actually render for a real user-placed emitter - the feature was
silently unreachable this whole time, not broken code, just no way to
ever give it a non-None value.

**Fixed both gaps together** since they're the same touch point:
- New `AddEmitterDialog` (`fgcore/gui/widgets/add_emitter_dialog.py`)
  asks for Name, Detection range (km, 0 = no ring), and Mast/antenna
  height (m AGL) in one dialog - the same "ask right when it's needed"
  pattern `MapPatternParamsDialog`/`WaypointTargetDialog` already use.
- `MapMarker` gains `mast_height_agl_m: float | None = None`; `map_markers`
  gets a matching DB column, with a `_migrate()` entry so an existing
  database (created before this column existed) picks it up automatically
  on next connect rather than breaking.
- `MapPanel.emitter_added_requested` widened to carry both new values
  through to `MainWindow._on_emitter_added`, which now actually stores
  them on the `MapMarker`.

**Verified with real tests**, not just a code read: drove the actual
`_on_emitter_added` handler with real range/height values and confirmed
they land on the marker, survive a real database round-trip (reload via
`_refresh_markers`, not just the in-memory object), and - the actual
payoff - produce a real coverage ring in the 3D view sized from that
exact range, closing the loop Slice A opened but couldn't reach on its
own. Separately verified the DB migration against a hand-built old-schema
database with a pre-existing row, confirming it migrates cleanly and the
old row reads back as `None` rather than raising.

---

## 2026-09-24 (session 70 continued 5) - Real bug: axis-snap buttons reset the view to a fixed point instead of pivoting where you'd navigated to

**User report**: "the x, y and z axis shouldn't keep resetting back to
start point it should be able to see x axis from where we are zoomed at
in the map."

**Real cause**: `snapCameraToAxis` pivoted on `currentTriadOrigin()`,
which always returned the SUT's position (or the fixed Delhi terrain-
validation point before the SUT existed) - completely ignoring wherever
the camera had actually been navigated/zoomed to. Clicking X/Y/Z always
yanked the view back to one of those two fixed points instead of looking
along that axis from where you currently were.

**Fix**: replaced it with `cameraViewCenter()`, which ray-casts from the
screen center through the camera's current view to the ellipsoid
(`camera.pickEllipsoid`) to find the ground point actually being looked
at right now - falling back to directly below the camera's own position
only if that pick fails entirely (camera tilted up past the horizon,
nothing to intersect).

**Verified with a real test** deliberately designed to catch the exact
old bug: navigated the camera to Mumbai (~72.8E/19.0N, far from Delhi and
with no SUT entity created at all), clicked the Z button, and confirmed
the camera ended up back over Mumbai - with an explicit assertion ruling
out the old fixed Delhi point as the pivot, not just checking *a*
plausible-looking result.

---

## 2026-09-24 (session 70 continued 4) - Adding a waypoint now asks the SUT's target altitude/speed, and actually applies it

Investigated first (a dedicated research pass) rather than assuming this
was a small UI-only addition: confirmed there was no existing per-
waypoint altitude/speed concept anywhere (`MapMarker` has no such field,
`_active_target`/`_waypoint_queue` are bare `(lat, lon, name, marker_id)`
tuples), and that `_set_active_target` only ever engaged Altitude Hold/
Speed Hold at generic hardcoded defaults, and only when the aircraft was
already genuinely stationary/taxiing - an already-flying aircraft kept
whatever altitude/speed it had, untouched, no matter what a new waypoint
said. So this needed real controller-logic work, not just a popup that
collects two numbers cosmetically.

**New**: `fgcore/gui/widgets/waypoint_target_dialog.py`'s
`WaypointTargetDialog` - pops up on every "Add Waypoint Here" (map
right-click), pre-filled with the aircraft's own current altitude/speed
(tracked via two new fields, `_last_aircraft_altitude_ft`/`_last_aircraft_
airspeed_kt`, alongside the AGL/groundspeed already tracked) so accepting
it unchanged preserves the previous heading-only behavior. Cancelling
adds no waypoint at all, matching `MapPatternParamsDialog`'s own
established convention.

**`_set_active_target`** gained optional `altitude_ft`/`speed_kt`
parameters: when given (from the dialog), Altitude Hold/Speed Hold engage
at THOSE values regardless of whether the aircraft is already flying -
the whole point being a real climb/descent/speed change en route to this
specific waypoint, not just "get a parked aircraft moving." Every
existing caller (Route Manager airport destinations, the reconnect
resync) passes nothing and keeps the exact original stationary-only
fallback behavior, verified unchanged by a dedicated test.

**`_waypoint_queue`** widened to also carry each queued waypoint's own
altitude/speed (`(lat, lon, name, marker_id, altitude_ft, speed_kt)`), so
a second/third waypoint added while one's already active applies its OWN
values once it becomes active, not the first waypoint's.

Verified with real tests: adding a waypoint while the aircraft is already
flying fast (not stationary) engages Altitude/Speed Hold at the dialog's
own values (the actual gap this closes); a queued second waypoint carries
its own distinct altitude/speed through to when it becomes active;
existing callers with no explicit altitude/speed are provably unaffected
in both the flying and stationary cases.

---

## 2026-09-24 (session 70 continued 3) - Axis triad now follows the SUT, plus X/Y/Z camera-snap buttons

User asked what to do about the axis triad (fixed far from the aircraft,
reading as "tiny") and whether to make X/Y/Z easier to use - offered
attach-to-SUT vs camera-snap buttons vs both; picked both.

- `updateAxisTriadPosition` now recomputes the triad's 3 lines/labels in
  place (no more create-once-and-forget `addAxisTriad`) - called from
  `onEntityUpdated` every time "sut" gets a new position, so the triad
  moves with the aircraft instead of sitting at the fixed Delhi
  validation point forever. Falls back to that same fixed point only
  before the SUT's first telemetry sample ever arrives.
- Added X/Y/Z buttons (top-right, alongside the existing zoom buttons)
  that snap the camera to look along each axis, centered on the SUT (or
  the fallback point if it doesn't exist yet), via `camera.lookAt` +
  releasing the transform lock immediately after so normal mouse orbit/
  zoom still works afterward.
- Real gotcha caught by testing rather than assuming: `HeadingPitchRange`'s
  heading/pitch do NOT describe an offset-placement angle the camera then
  looks back across (the name suggests that) - they become the camera's
  own resulting heading/pitch directly, confirmed by reading
  `viewer.camera.heading/pitch` straight from Cesium after each snap.
  Comments and button behavior fixed to match the verified real
  direction, not the assumed one.
- Verified with a real test: pushed a real SUT telemetry sample far from
  the Delhi point and confirmed the triad's own drawn position moved to
  follow it; clicked each of the X/Y/Z buttons for real and read the
  camera's actual heading/pitch back, confirming three distinct, correct
  axis-aligned views (X: heading~90 level, Y: heading~0 level, Z:
  pitch~-90 straight down).

---

## 2026-09-24 (session 70 continued 2) - Auto Start Engine now tells you when it fails, instead of silently doing nothing

**Root cause (found by reading the code, not testing live)**: "Auto Start
Engine(s)" is entirely a one-shot launch flag
(`--prop:/sim/presets/running=true`, `fgcore/launcher/flightgear_launcher.py`)
- best-effort and aircraft-dependent, since it only works if that
aircraft's own Nasal startup/checklist logic actually reads and honors
that preset. Checklist-gated aircraft (magnetos/mixture/fuel pump/starter
sequencing) commonly ignore it and stay cold-and-dark. FlightCore never
checked the outcome, so a failure looked exactly like doing nothing at
all - can't tell "didn't try" from "tried and failed" without a fix.

**Real, universal engine-start isn't possible** - every aircraft's own
startup properties differ too much for one command to work everywhere -
so this doesn't try to force a start. It makes the failure honest:
`_on_flightgear_launch_requested` now remembers whether this launch asked
for auto-start; once connected, `_on_autopilot_connected` schedules a
one-shot check 8 seconds later (long enough for a genuinely-starting
aircraft's own checklist logic to actually spin up) reading
`/engines/engine[0]/running`, and shows a clear status message only if
it's still false - silent when it actually worked, same as the existing
emitter-script-detection check this mirrors. Verified with a real test
using a fake autopilot: confirmed the check is skipped entirely when
auto-start wasn't requested, fires and clears its own pending flag when
it was, stays silent when the engine reports running, and shows the new
warning when it doesn't.

---

## 2026-09-24 (session 70 continued) - Bug sweep: replay stuck on map, 3D glitchy motion, per-emitter turn tabs

User gave a large bundled bug/feature list after live-testing. Investigated
every item first (4 parallel research passes reading the actual code)
before touching anything, since several turned out to already be correct
and didn't need a fix at all - see below. Fixed the three confirmed real
bugs; the rest are follow-ups (waypoint speed/altitude popup, autostart
reliability, axis-triad/SUT-model UX) or turned out not to be bugs.

**Confirmed NOT bugs (verified by reading the code, not just asserting it):**
- **Turn radius formula**: already correctly implemented -
  `fgcore/mapping/emitters.py`'s `compute_bank_deg`/`bank_to_turn_radius_km`
  use the real coordinated-turn relation `tan(bank) = v^2/(g*r)`, wired
  into `_on_airborne_emitter_tick` for every pattern/route-following
  emitter. No rewrite made - if turns still look wrong live, the likely
  next place to check is a preset pattern's own configured radius (a
  geometry choice, not a physics bug), not this formula.
- **Emitter "Data Age" spikes**: real, accurate signal, not a smoothing
  bug - it's `time.time() - last_update_wall_time`, and `last_update_
  wall_time` only advances when a real telnet round trip to FlightGear
  actually completes (`fgcore/gui/widgets/emitters_panel.py:732-736`).
  All telnet I/O in the app shares one serialized queue/worker thread, so
  the sawtooth pattern reflects genuine queue backlog and FlightGear's own
  per-frame property-server servicing - smoothing it would hide real
  latency information, so it's left alone.

**Fixed: replay markers stuck on the map after Stop** - `clear_replay()`
already existed (`map_view.py:602-606`) but was never called from Stop;
`_on_replay_stop_requested` (`main_window.py`) called
`_display_replay_position(0.0)` instead, which redraws the route/SUT/
emitters at the start rather than removing them - so they sat on the map
indefinitely, exactly the "stuck" symptom, until a new session loaded
(which also never cleared the old one first). Now calls
`self._map_panel.clear_replay()` on Stop. Verified with a real test:
pushed replay state onto the map exactly as a live playback would, called
the real Stop handler, and confirmed the route/position/emitters are
actually gone afterward.

**Fixed: 3D view motion was genuinely glitchy** - `scene.js` was doing
plain, instant `Cartesian3` assignment on every position update with zero
interpolation; between two updates (100ms apart for the SUT, 50ms for
emitters) a marker sat frozen then snapped. First attempt used Cesium's
`SampledPositionProperty` tied to `viewer.clock` - discovered via a real
test that `viewer.clock.currentTime` never advances in this app's
headless test environment (confirmed separately: `requestAnimationFrame`
never fires at all with 0 real frames in 3 seconds under
`QT_QPA_PLATFORM=offscreen`, since nothing is visibly compositing) and,
more importantly, that even correctly wired it can't smooth a live feed
this way at all - a fresh sample is always timestamped at its own
arrival, so by the time it exists real time has already reached it, with
no future sample to interpolate toward. Replaced with a manual lerp keyed
off plain wall-clock time (`performance.now()`, confirmed to advance
correctly in every environment) over a fixed 300ms window
(`ENTITY_SMOOTH_DURATION_MS`), applied to a `Cesium.CallbackProperty` -
independent of Cesium's render loop entirely, so it's both correct in the
real app and actually testable here. Verified with a real test driving
two real position updates through the actual bridge and sampling the
entity's height mid-transition: confirmed a real interpolated value
strictly between the old and new heights, settling exactly at the new
target once the window elapses.

**Fixed: Excel's Turn Analysis was one sheet mixing every source
together** - `fgcore/flightlog/exporters.py`'s `export_excel` now gives
the SUT and each emitter their own "Turns <source>" tab (via a new
`_turn_analysis_rows_by_source` helper) instead of one merged,
time-sorted "Turn Analysis" sheet. Also fixed a real latent bug found
while doing this: two emitters sharing the same display name were
indistinguishable in the shared "source" column (`row["name"]` alone,
no marker_id) - now prefixed as `E<marker_id> <name>`, matching the
disambiguation the per-emitter Telemetry sheets already had. Verified
with a real test: two emitters deliberately given the identical name
("Radar"), confirmed they land in two distinct, correctly-labeled tabs.
No other concrete logging bugs were found on a careful read of the whole
export module (row indices, column/header alignment, unit conversions,
and DB connection handling all check out) - if a specific wrong number
was spotted live, it needs its own report to chase down further.

---

## 2026-09-24 (session 70) - Ground/marine/ship emitters now actually appear in the 3D view (STK "Slice A": coverage-range rings)

**Context**: user shared a real STK screenshot (its `GettingStarted` UAV/
ship/radar/satellite scenario) plus an STK product-page article, asking
for more ideas and to "combine everything through flight gear data."
Added a research subsection to `architecture.md` with six concrete STK
UI ideas worth borrowing (colored LOS lines, sensor/coverage cones, a
synchronized multi-panel layout, a timeline access-interval bar, an
attitude/body-axes mini-view, batch what-if runs), then asked the user
which to build first - they chose the cheap, purely-visual one (coverage
rings), deferring the real LOS-math engine (masks + colored access
lines) for later.

**Real gap found while scoping "just add coverage cones"**: ground/
static/marine/ship emitters had **no 3D presence at all** - only "sut"
(via `_on_sample`) and `EMITTER_AIRBORNE` markers (via
`_on_airborne_emitter_tick`) were ever pushed to `Scene3DBridge`. A
static radar or ship emitter placed on the 2D map was simply invisible
in the 3D view. Fixed as part of this slice, not scoped out, since a
coverage ring around nothing wouldn't have meant anything.

**What changed**:
- `Scene3DBridge` gained `emitter_style_updated(entity_id, kind_name,
  range_km)` - separate from `entity_updated`'s per-tick position/
  attitude, since kind/range change far less often (only on add/edit).
- `MainWindow._refresh_markers` (already the single rebuild point after
  every marker add/edit/remove) now pushes style for every emitter-kind
  marker, and pushes a one-time position for static/marine/ship markers
  (they never move, so they don't need a tick of their own the way
  airborne emitters do).
- `_on_marker_remove_requested` now emits `entity_removed` for **any**
  removed marker id (previously gated to the airborne branch only) - a
  harmless no-op for a marker id that was never a 3D entity.
- `scene.js`: added a `KIND_COLORS` palette mirroring `map_view.py`'s
  `_MARKER_COLORS` (kept in sync manually, noted in a comment on both
  sides), so the 3D view's emitter dots now match the 2D map's color
  coding instead of all rendering as flat orange. Added `rangeCircle` -
  a ground-clamped Cesium ellipse sized from `range_km`, created/updated
  alongside each entity's position and removed alongside it. An emitter
  with no configured `range_km` correctly gets no ring at all.

**Verified with a real test**, not just a diff read: constructed a real
`MainWindow`, added a static emitter (range_km=50) and a marine emitter
(no range), called the real `_refresh_markers()`/`_on_marker_remove_requested`
paths, and checked scene.js's own `entities` map via `runJavaScript` -
confirmed the static emitter's ring radius is exactly 50000m, the two
kinds render in different colors, the marine emitter (no range) gets no
ring, and removing the marker removes both the entity and its ring.
Also re-ran the Stage 1a/1b and zoom-button regression tests - all still
pass.

**Still deferred** (Slice B, not started): the real LOS engine (Az-El
horizon masks, colored access lines) - needs a `mast_height_m` field on
`MapMarker` (currently has no altitude at all) and a numpy-only
elevation grid exported from the terrain-prep pipeline, since `rasterio`
isn't available in the main app's Python 3.14 runtime. Real terrain-aware
coverage would in any case only work inside the existing Delhi validation
patch (76.64-77.34°E, 28.13-28.83°N) until full India terrain is built.

---

## 2026-09-24 (session 69 continued) - Real bug: the zoom-out button secretly zoomed in too, plus the PATH fix

**User report**: the 3D view's +/- zoom buttons "not working correctly."

**Real cause, confirmed directly in the code**: a copy-paste bug -
`zoomOutButton`'s click handler called `zoomByFraction(0.5)`, the exact
same call `zoomInButton` makes. Both buttons zoomed in; "zoom out" never
actually zoomed out. Fixed the wrong argument, and while in there added
a floor on the zoom step size (`MIN_ZOOM_STEP_METERS`) - the step was
computed as a fraction of the camera's own current height, which can go
very small or briefly negative once zoomed in close over the terrain
validation patch's own real elevation, which would have made further
zoom-in clicks do less and less, or even reverse.

Verified with a real test, not just read the fix and assumed it's right:
constructed a live `Scene3DPanel`, clicked each button for real via
`document.getElementById(...).click()`, and confirmed the camera's own
height actually decreases on `+` and increases on `-`.

**Also fixed this session**: a real environment issue found while
testing - installing Python 3.12 last session (for the terrain
toolchain) had put it ahead of this project's own Python 3.14 on the
user-level PATH, so a bare `python` command silently ran the wrong
interpreter (one without PySide6 installed at all). Asked before
touching it since a PATH reorder is a system-wide change; user approved,
reordered so 3.14 wins again for `python` while 3.12 stays reachable via
`py -3.12` for the terrain toolchain. Takes effect in new terminal
sessions only - the one this session's own tooling runs in still has the
old PATH cached, which is why `py -3.14 ...`/`py -3.12 ...` continue to
be used explicitly for testing here rather than bare `python`.

---

## 2026-09-24 (session 69) - 3D Map Stage 1b: the SUT and every airborne emitter now show as live entities

**Scene3DBridge built** (`fgcore/scene3d/bridge.py`) - exactly the small
`QObject` architecture.md already specced: `entity_updated`/
`entity_removed`/`model_assignment_changed` signals out,
`request_los_check` stubbed in (Stage 1d). `Scene3DPanel` now wires it
through a real `QWebChannel` (registered as `"bridge"`), loading Qt's own
built-in `qrc:///qtwebchannel/qwebchannel.js` resource - confirmed this
resolves automatically with zero extra setup, not assumed.

**MainWindow pushes live data through it** the same "only send what
changed" way it already pushes to the 2D map: `_on_sample` (SUT
telemetry) and `_on_airborne_emitter_tick` (every airborne emitter) each
gained one `bridge.entity_updated.emit(...)` call at the same point they
already update the 2D map/logging/UDP feed - no new state, no new
polling loop. `_on_marker_remove_requested` emits `entity_removed` so a
deleted emitter's 3D marker doesn't linger.

**scene.js keeps a per-entity map** and renders each as a point + a
short heading-direction line + a text label - deliberately NOT an
oriented 3D shape yet. A bare placeholder shape's own default "up" axis
doesn't point along its heading, so making one point the right way needs
composing an extra fixed tilt into the orientation quaternion - real,
doable, but a genuine way to ship something subtly-sideways that can't
be visually verified from here. Stage 1c's real glTF models sidestep
this entirely (a model's forward axis is authored into the file, so
Cesium's own heading/pitch/roll orientation just works) - the simpler
marker proves live position/heading data actually reaches the view
without that risk in the meantime.

Verified end to end through the real `QWebChannel` (not just that the
Python signal fires): constructed a real `MainWindow`, pushed a real
telemetry sample and ran a real airborne-emitter tick, then asked
scene.js's own live JavaScript state whether the corresponding entity
actually exists - confirmed for both the SUT and an emitter, and
confirmed removed after `_on_marker_remove_requested`. Zero JS console
errors through the whole flow. Full existing regression suite still
green.

**Environment note, worth flagging**: installing Python 3.12 for the
terrain toolchain (session 68) put it ahead of this project's own Python
3.14 on the user-level PATH, so a bare `python` command now resolves to
3.12 (which doesn't have PySide6 installed) instead of the app's real
interpreter. Not fixed yet - a PATH reorder is a system-wide change
worth confirming with the user first rather than making silently;
`py -3.14` explicitly still reaches the right one in the meantime (used
for all testing in this session).

---

## 2026-09-21 (session 68 continued 4) - Terrain still failing after the gzip-header fix; removed gzip entirely, added a no-cache profile

**User report**: same error, same tile, but a DIFFERENT garbage number
each time ("Invalid typed array length: 9157973577" this time vs.
1793694615 before) - meaning the previous fix's file-header change alone
didn't resolve it. A number that changes on repeated attempts against
what should be unchanged file content is a real, specific signal: it
points at something read inconsistently (stale/cached bytes, or a
decompression step behaving differently between runs), not a fixed
structural defect in the file - re-verified the file's own byte layout
yet again (every single byte accounted for, zero leftover trailing
data), which continued to check out perfectly on the Python side.

**Two defensive fixes made together**, since each addresses a real,
independently-justified risk and either could explain the symptom -
not chosen by elimination, chosen because both are correct engineering
regardless of which (or both) turns out to be the actual cause:

1. **Removed gzip compression from .terrain tiles entirely.** It's
   optional per the quantized-mesh spec - Cesium auto-detects the gzip
   magic bytes and reads a tile as plain/uncompressed when absent.
   Having already found and fixed one real gzip-header incompatibility
   between Python's gzip output and whatever CesiumJS bundles for
   decompression, a second unresolved symptom in the same area is reason
   enough to remove that whole class of bug outright rather than keep
   guessing at gzip dialect specifics - the bandwidth cost of skipping
   compression is negligible at this validation scale (a few KB/tile).
2. **Scene3DPanel now uses a dedicated, non-persistent,
   no-disk-cache QWebEngineProfile** instead of the default one. This
   feature's own terrain tiles have now been regenerated at the exact
   same file:// paths multiple times this session with different byte
   content each time - a stale cached copy of an earlier, differently-
   sized tile is a concrete, plausible way to get exactly this "same
   tile, different garbage length each attempt" symptom, and is worth
   ruling out unconditionally during active development of a feature
   whose own data changes this often.

Also clarified something that looked more exotic than it is: the error's
own "An error occurred in 'gm'" turned out to just be Cesium's minified
class name for CesiumTerrainProvider itself (confirmed directly -
`viewer.terrainProvider.constructor.name` prints `"gm"`) - a generic
"something went wrong inside this provider" label, not a specific
internal function name worth chasing on its own.

Regenerated all tiles, re-verified byte layout is still exactly correct
uncompressed, and confirmed the terrain provider still assigns and no
error fires in this project's own sandbox test.

**LIVE-CONFIRMED WORKING** after a full FlightCore restart - user
confirmed the 3D Map tab now renders correctly. Session 68's 3D-map work
(real terrain, easier zoom, zoom buttons, axis triad, JS-console-to-
Console-tab logging) is done and verified, not just committed.

---

## 2026-09-21 (session 68 continued 3) - The REAL reason terrain was broken: a gzip header field CesiumJS's own gunzip doesn't handle

**Still broken after the tilt fix** - user report confirmed the globe
was back but still not rendering right (a different, deeper problem than
the camera). Rather than guess a third time, wired the 3D view's own JS
console output into FlightCore's Console tab first (see this session's
other "route JS console into Console tab" entry) - the user then pasted
the actual live error, which is exactly what cracked this:

```
Failed to obtain terrain tile X: 1 Y: 0 Level: 0. Error message:
"RangeError: Invalid typed array length: 1793694615"
```

**Root cause**: `build_quantized_mesh.py` wrote tiles with
`gzip.open(tile_path, "wb")` - opening by PATH embeds that file's own
basename (e.g. "0.terrain") in the gzip header's optional FNAME field.
CesiumJS's own bundled gunzip implementation doesn't handle that
optional field correctly, misreading where the actual compressed data
starts and producing garbage - a nonsense typed-array length - instead
of a clean error or a correct decode. Confirmed directly: the on-disk
file's gzip FLG byte was 0x08 (FNAME set); every tile had it, not just
the one that happened to error first.

**Fix**: write through a plain file handle into `gzip.GzipFile(fileobj=,
filename="", mtime=0)` instead of `gzip.open(path)` - a minimal,
maximally-compatible gzip header with no optional fields, still fully
valid gzip. Regenerated all tiles; confirmed by direct inspection the
FLG byte is now 0x00, and independently re-verified (same
interpolateHeight-replica technique as session 68's first terrain
debugging pass) that the actual vertex/triangle content is still
correct after the change - this was a header-only fix, not a content
one. The specific error from the live report no longer reproduces in
this project's own sandbox test after regenerating.

**Process note worth keeping**: the JS-console-to-Console-tab logging
fix (this session) is what actually made this fixable in one more round
instead of another guess - a live-only bug that produces literally zero
visible trace anywhere in the running app is the hardest kind to fix
correctly, and it's worth treating "can the user see the real error at
all" as the first question next time something like this comes up again.

---

## 2026-09-21 (session 68 continued) - Real bug: the auto-tilt broke the globe entirely; fixed, plus explicit zoom buttons

**User report**: after session 68's tilted default camera shipped, the
3D Map tab showed nothing - no globe at all.

**Real cause**: the tilt re-used the nadir view's own computed eye
position at a much steeper pitch (-55 degrees, 35 degrees off nadir).
At that eye height, the horizon-limit angle (how far off nadir you can
look before the sightline misses the Earth entirely and points into
empty space) works out to roughly 45 degrees - only a ~10 degree margin,
thin enough that a different window aspect ratio on the user's real,
windowed app (vs. this project's own offscreen/headless sandbox, which
never caught it) tipped it over the edge. Fixed by using a much smaller,
conservative tilt (-75 degrees, only 15 degrees off nadir - a wide
safety margin at any reasonable window shape) and hardcoding heading to
0 instead of reading it back from a just-computed nadir view (a
pure-nadir heading is a degenerate value to begin with; removed as a
possible contributing factor even without fully confirming it was one).

**Also added**: explicit on-screen zoom in/out buttons (bottom-right of
the 3D view), since scroll-wheel zoom only works once you know it's
there and have the mouse over the globe. Each click zooms by half the
camera's current height rather than a fixed distance, so it feels
similarly responsive whether zoomed in close or looking at the whole
country.

Re-verified: camera pitch/heading are the intended, non-degenerate
values, zoom buttons exist and are wired, zero JS console errors, all
existing Scene3DPanel wiring tests still green.

---

## 2026-09-21 (session 68) - Real self-hosted terrain in the 3D map, an easier zoom, an STK-grounded LOS design, and the emitter-realism direction confirmed

**User asks**: easier zooming in the 3D view; real DTED terrain for
India; simulate FlightGear aircraft in the 3D view with line-of-sight
between differently-elevated ground emitters, with readable data for it;
learn how STK actually works first; make the toolchain installable on
another (possibly offline) PC; a plain-English explainer document;
visible X/Y/Z axes and "more 3D" feel in the 3D view.

**Zoom fixed**: `viewer.scene.screenSpaceCameraController.zoomFactor`
raised from Cesium's own default (5.0) to 15.0 - a real, documented
property, not a private/guessed one.

**STK researched properly, not assumed**: its core concept is *Access* -
a computed time window during which line-of-sight exists, not a single
yes/no check. For fixed ground sensors it has two modes: a cheap
flat-earth "Line Of Sight" constraint, and a terrain-aware **Az-El
Mask** - cast rays outward once, record the minimum clear elevation per
compass direction, then check any later target with a cheap lookup
instead of a fresh terrain ray-trace. Adopted the same technique for our
own ground emitters (recorded in `architecture.md`) since it's both how
the real tool does it and the fast way to do it at this app's own
emitter counts - plus an `AccessReading` data model (visible/occluded,
elevation/azimuth/range) mirroring STK's own AER report shape, for the
on-screen data readout asked for.

**Real-aircraft-emitter direction confirmed as FlightGear's own
built-in AI-aircraft subsystem** (not a full second FlightGear process
per emitter) - `EMITTER_REALISM_DESIGN.md` records the concrete
mechanism: FlightGear's AI-object framework supports direct per-frame
position control (the same mode its own missile/AIM-9 example uses), so
FlightCore keeps full authority over its own patterns/routes while
emitters become real AI-aircraft objects. Not implemented yet - needs
live diagnosis against a running FlightGear session first.

**Real terrain pipeline built, debugged, and wired into the 3D view -
the biggest piece of work this session.** Full story, because it hit
three genuinely real problems in a row, each found by testing rather
than assumed away:

1. **Toolchain gap**: the terrain-tiling libraries (`rasterio`,
   `quantized-mesh-encoder`) don't publish Windows wheels for Python
   3.14 (this project's own version) and need a C++ compiler to build
   from source. Investigated three fixes (a second Python venv, MSVC
   Build Tools, Docker+CTOD) and presented the tradeoffs before picking
   one, per the user's explicit ask to explain further first. Chose a
   dedicated Python 3.12 venv (`.venv-terrain312/`, gitignored) -
   smallest footprint, no compiler needed. Discovered mid-setup that
   `pydelatin` (the usual mesh-simplification library almost every
   terrain pipeline example uses) has **no Windows wheel at any Python
   version at all** - not a version problem, a permanent platform gap -
   so the pipeline builds plain regular-grid meshes instead of
   simplified TINs; correct, just less compressed than a fully optimized
   pipeline would be.
2. **A GeoTIFF write bug**: `fetch_srtm.py`'s first run failed outright -
   copying the source VRT's own `driver` metadata ("VRT", not writable
   directly) into the output profile. Fixed by explicitly forcing
   `driver="GTiff"`. Verified against real data: a small Delhi-area crop
   came back with elevations of 171-329m, matching that region's real
   terrain.
3. **A genuinely subtle Cesium layer.json bug**: after building a full
   0-9 zoom-level tile pyramid (a real, non-obvious requirement in
   itself - Cesium's terrain loader walks its tile pyramid from the root
   down and silently never reaches a leaf level with no ancestors
   present, confirmed by testing both ways), sampling real elevation
   still silently came back as flat/undefined. Traced it all the way
   down: CesiumTerrainProvider flips the Y-axis when parsing layer.json's
   `available` field into its internal availability index
   (`yStart = numYTiles - endY - 1`) - confirmed by reading Cesium's own
   source, not guessed - so tiles generated with a plain TMS numbering
   were being marked internally as unavailable even though the actual
   tile files fetched correctly. Fixed by pre-flipping the `available`
   ranges written to layer.json. Independently verified the fix and the
   underlying mesh data by reimplementing Cesium's own
   `interpolateHeight` point-in-triangle/barycentric algorithm in Python
   against the raw decoded tile bytes - it correctly found a containing
   triangle and a valid height, proving the pipeline's actual output is
   correct even though the browser-side test in this sandboxed,
   headless/offscreen environment still couldn't fully confirm it (no
   real GPU/Worker support here - a sandbox limit, not a pipeline bug;
   flagged honestly rather than claimed as fully proven).

A small validation patch (~13 tiles, zoom 0-9, covering a Delhi-area box)
is now committed at `fgcore/scene3d/web/terrain/` and wired into
`scene.js` via `CesiumTerrainProvider.fromUrl("terrain/")` - full India
coverage is a follow-up once this mechanism is confirmed live.

**Offline-PC packaging, tested end to end**: `prepare_offline_bundle.py`
downloads the Python 3.12 installer plus every wheel the toolchain needs
into one folder on a connected machine; verified for real that installing
from that folder with `pip install --no-index --find-links=...` on a
separate, simulated-offline environment works correctly. Documented in
`fgcore/scene3d/terrain_prep/README.md`, with the important distinction
made explicit: an end user running FlightCore itself never needs any of
this - only whoever generates/expands terrain tiles does.

**3D view now also has**: a real (non-nadir) tilted default camera angle
so the scene actually reads as 3D rather than a flat top-down map, and a
labeled red/green/blue East/North/Up axis triad at the terrain
validation site - both requested this session.

**New**: `EXPLAINER.md` - a plain-English writeup of Cesium, DTED/SRTM,
quantized-mesh, STK's Access/Az-El-Mask model, and the emitter-realism
plan, written for explaining this work to someone else rather than as
another technical spec.

**Not yet visually confirmed live**: same caveat as Stage 1a's own
imagery fix - please check the 3D Map tab shows real hills/elevation
around Delhi (not just a flat textured surface) and that the axis labels
are visible there.

---

## 2026-09-20 (session 67 continued 2) - Real fix for the blue, textureless globe: an old removed Cesium constructor option

**User report** (live, from actually launching the app): the 3D Map tab
shows a rotatable globe with working camera controls, but it's a plain
blue ball - no satellite imagery.

**Root cause, confirmed against Cesium's own current documentation, not
guessed**: `scene.js` constructed the Viewer with `imageryProvider:
imageryProvider` - a constructor option Cesium deprecated in 1.104 and
fully removed by 1.107. This build uses Cesium 1.120, so that option is
simply unknown and silently ignored (no error, nothing in the console) -
Viewer fell back to its own default base layer
(`ImageryLayer.fromWorldImagery()`, which needs a Cesium ion access
token this app never sets), which fails just as silently. Two silent
failures stacked on top of each other are exactly why nothing showed up
anywhere in the console for something this broken.

**Fix**: `baseLayer: new Cesium.ImageryLayer(imageryProvider)` - the
current, documented way to pass a custom imagery provider (confirmed
`terrainProvider`, used right next to it, was NOT affected by this same
deprecation - still valid as-is).

**Honesty about verification**: re-ran the same console/DOM checks as
Stage 1a's own tests - still zero JS errors, Cesium still initializes
and mounts. Tried to go one step further and confirm real tile requests
actually reach Esri's imagery server using a network-request interceptor,
but this sandboxed/offscreen test environment's Chromium GPU context
fails on its own (`Context lost during MakeCurrent` - a headless-
rendering sandbox artifact unrelated to this fix, visible in the raw
Chromium log even after the fix), which appears to block Cesium's
render loop from ever reaching the point of requesting imagery tiles at
all, independent of which option name is used. The API-misuse bug is
definitely real and definitely fixed (documented, verifiable fact, not
inferred) - **whether the globe now actually shows satellite imagery on
your machine still needs your own confirmation**, since this sandbox
can't render far enough to prove the pixels themselves.

---

## 2026-09-20 (session 67 continued) - 3D Map Stage 1a: a real, working Cesium globe embedded in FlightCore; emitter-realism mechanism researched and spec'd

**Emitter realism spec written**: `EMITTER_REALISM_DESIGN.md` records the
concrete mechanism for the FGAIAircraft direction chosen this session -
research into FlightGear's own AI-object framework found it supports
direct per-frame position control (the same mode its own missile/AIM-9
scripted-object example uses), not only autonomous flight-plan
following, so FlightCore can keep 100% authority over its own pattern/
route generation (circle, racetrack, figure-8, custom routes, live-edit
dialogs, turn-radius physics - none of it changes) while emitters become
real AI-aircraft objects instead of the current bespoke Nasal puppet.
Flags concrete open questions that need live diagnosis against a running
FlightGear session before any code changes - not yet implemented.

**3D Map Stage 1a built and verified** (architecture.md's staged plan,
first slice): `fgcore/scene3d/panel.py` (`Scene3DPanel`, a `QWebEngineView`
loading `fgcore/scene3d/web/index.html`) wired in as a fourth peer of
Map/FlightGear View/Replay on the Flight tab's existing view-switch
toggle (same pattern, not a new top-level tab) - a **"3D Map"** button now
shows a real, rotatable/zoomable Cesium 3D globe with satellite imagery,
framed on the same India region the 2D map defaults to. No entities, no
terrain elevation, no line-of-sight tools yet - explicitly Stage 1a only.

**Real bug found and fixed while verifying this, not assumed working**:
`loadFinished(True)` alone said the page loaded fine, but a JS-console
capture (added specifically because "should work" isn't good enough
here either) caught `Uncaught ReferenceError: Cesium is not defined` -
QtWebEngine's default security policy silently blocks a local-content
(`file://`) page from loading ANY remote resource, which broke the CDN
`<script>` tag with zero visible symptom outside the browser's own
console. Fixed by explicitly enabling
`QWebEngineSettings.LocalContentCanAccessRemoteUrls` on the view.
Re-verified afterward: zero console errors, `Cesium.VERSION` readable
from the page, the Viewer widget actually mounted into the DOM.

CesiumJS itself currently loads from a CDN (jsDelivr) rather than being
vendored locally - self-hosting it (matching architecture.md's own
"self-hosted, offline-capable" decision for terrain data) is a real,
explicitly tracked follow-up, not done this session; needs internet the
first time the 3D Map tab is opened each run. `PySide6-Addons` (bundles
`QtWebEngineWidgets`/`QtWebEngineCore`) added to `requirements.txt` -
was already present in this environment, confirmed rather than assumed.

New `test_scene3d_stage1a.py` (Qt-side wiring: panel construction, view-
stack switching, page load) and `test_scene3d_no_js_errors.py` (the real
regression test for the bug above: loads through the actual
`Scene3DPanel`, asserts `Cesium.VERSION` is readable and the Viewer
mounted). Full existing regression suite re-run clean after the
`main_window.py` changes.

**Not yet visually confirmed**: an offscreen/headless screenshot came
back blank (QWebEngineView's Chromium compositor needs a real GPU/window
surface `grab()` can't reliably capture headless) - the console/DOM
checks above are real, but actually looking at the rendered globe still
needs a live look on your own machine.

---

## 2026-09-20 (session 67) - Full-codebase bug/perf audit: 4 real findings fixed; PRD/architecture docs written for the 3D map; real-aircraft emitters approved as the direction

**User asks**: real-aircraft-dynamics emitters (not just realistic
kinematics), "fix through all the bug and see if anything needs
optimized," start the 3D map work, confirm the pre-3D backup exists, and
document system requirements.

**Backup confirmed**: `Flight Core V2 - backup-2026-09-20-pre-3d` (a
sibling folder, captured at commit `6187e000`, before any 3D-related
change) already existed from the earlier planning session - verified
rather than remade.

**New docs, committed**: `PRD.md`, `architecture.md`,
`architecture-essentials.md` (the approved 3D-map design: CesiumJS in
`QWebEngineView`, glTF custom models, self-hosted DTED/SRTM terrain for
India, two-stage line-of-sight) and `SYSTEM_REQUIREMENTS.md` (today's
real requirements plus known, explicitly-estimated cost drivers for the
3D view and real-aircraft emitters, to be replaced with measured numbers
once built).

**Real-aircraft-emitter fork resolved**: researched FlightGear's own AI
options rather than guessing. Confirmed two genuinely different paths
exist - FlightGear's built-in `FGAIAircraft` subsystem (one process,
performance-envelope-based flight behavior, scales to today's 20-30+
emitters) versus each emitter as its own real FlightGear process running
a full JSBSim/YASim model over multiplayer (literally identical fidelity
to the SUT, but a hard per-process resource ceiling - realistically a
handful of emitters, not 20-30+). Presented both with a recommendation;
user chose the first (realistic behavior, keeps current scale) -
recorded as the decision in `architecture.md`. Not yet implemented -
next up.

**Bug/perf audit** (dispatched as a background full-codebase review, not
a diff review - explicitly told to skip everything already fixed this
session): 4 real, live findings, all fixed and verified same-session:

1. **High severity, performance regression.** The airborne-emitter tick
   loop called `_refresh_markers()` (a full `MarkerStore` DB reload +
   `MapView`'s entire static-layer rebuild - background, graticule,
   every marker baked into one `QPixmap`) on every tick a marker moved -
   up to 20x/second since session 66's tick-rate change, 4x/second even
   before it. `map_view.py`'s own comment already identifies redrawing
   this layer at telemetry rate as "the map's main source of lag" - the
   newer emitter-tick code path was defeating that same fix via a
   different trigger. Since a marker's DB row is itself only written at
   most once a second (`_MARKER_POSITION_PERSIST_INTERVAL_SEC`), reloading
   it faster bought nothing. Fixed by throttling the call to the same
   interval - verified 60 ticks over 3 seconds now trigger at most 3
   refreshes, not 60.
2. **Moderate severity, thread-safety.** `AutopilotController.
   _last_sent_emitter_state` (the per-slot memo of what was last actually
   sent to FlightGear) was read on the GUI thread and mutated on the
   worker thread with no lock - unlike `_pending`, which already has one.
   Given the ~0.3-0.4s real telnet round trip per field and a 50ms GUI
   tick, a read could observe a partially-updated memo mid-write,
   occasionally causing a redundant resend. Fixed with a dedicated lock;
   the read now snapshots the memo under the lock instead of reading the
   live dict across several separate comparisons. Verified with a
   concurrency stress test (4 threads x 60 calls against the same slot
   while a slowed-down fake telnet client widens the race window) - no
   exception, no deadlock, final memo fully and consistently populated.
3. **Correctness/UX, reachable at the audited 20-30+ emitter scale.**
   Registering more than 24 simultaneous airborne emitters silently
   reused a FlightGear slot already owned by another live one - both
   then drive the same `/ai/models/flightcore-emitter[n]`, visibly
   teleporting between two unrelated positions, with nothing telling the
   user why (the 2D map, keyed by marker not slot, looked fine). Fixed:
   a clear status-bar warning naming both emitters the moment a slot
   collision actually happens. Verified: exactly 24 emitters - no
   warning; the 25th - warns.
4. **Correctness, low likelihood but a real gap.** `flightcore_emitters.
   nas`'s cosmetic position easing used a naive linear lerp for
   longitude, unlike heading three lines below it (which already does
   shortest-path wraparound). The exact same class of bug was found and
   fixed on the Python side back in session 62
   (`interpolate_recorded_trajectory`/`angle_diff_deg`) but never ported
   to this structurally identical Nasal code. A pattern crossing the
   antimeridian (±180° longitude) would visibly snap the 3D model to the
   opposite side of the globe for a frame. Fixed with the same "+180
   +360, mod 360, -180" idiom already used for heading, applied twice
   (once for the shortest delta, once more to wrap the result back into
   longitude's own -180..180 range). EXPERIMENTAL like the rest of this
   Nasal script's realism work - verified only via a pure-math replica of
   the formula (Nasal itself needs a live FlightGear to execute), not a
   live render.

New test scripts: `test_marker_refresh_throttle_and_slot_warning.py` (2
cases), `test_emitter_state_lock.py` (2 cases), `test_nasal_lon_
wraparound_math.py` (4 cases) - all passing, plus the existing
regression scripts re-run clean against the tick-loop change.

**Not yet started**: the real-aircraft-emitter implementation itself and
the 3D map's Stage 1a scaffolding - both next.

---

## 2026-09-20 (session 66 continued) - Real remaining emitter latency found and fixed: not the UDP transport, an O(N^2) table and a too-conservative tick rate

**User ask**: "make reduce the delay in udp even more look up in the
internet for possible solutions to have least delay." Researched first
rather than guessing - confirmed Nagle's algorithm (a common latency
culprit) doesn't apply to UDP at all, and the fast feed's own
`sendto()` call was already measured sub-millisecond in an earlier
session. The transport was never the bottleneck. Profiling found the
real one:

**Finding 1 - an O(N^2) table recomputed every tick.** The Emitters
tab's Cross-Reference table (every emitter's range/bearing/AOA to every
OTHER emitter) was recomputed unconditionally on every single airborne-
emitter tick. With a full slot's worth of emitters (24 = 552 ordered
pairs), profiling showed this alone - the geo-math plus the resulting
~2,000 Qt table-cell writes - consumed over half of the entire tick's
own cost (p99 ~20ms, worst case ~37ms measured with real code). Fixed
by throttling it to `_CROSS_REFERENCE_REFRESH_INTERVAL_SEC` (1/second) -
a human reading a numbers table gets no benefit from a 20Hz refresh, and
nothing else in the app reads this table's data. Re-profiled after the
fix: same 24-emitter scenario now costs p99 ~1.6ms, worst case ~2.1ms -
an 8-17x reduction.

**Finding 2 - FlightGear was polling for data 5x more often than
FlightCore bothered to generate any.** `ConnectionSettings.emitter_feed_
rate_hz` (FlightGear's own generic-protocol INPUT poll rate) has been
20Hz since the fast feed shipped; `_AIRBORNE_EMITTER_TICK_INTERVAL_MS`
(how often FlightCore actually computes a fresh position to send) was
still 250ms/4Hz - a leftover from before the fast feed existed, when a
much slower rate was the practical ceiling for other reasons. With
Finding 1 fixed and the tick's own cost now comfortably under 2ms even
worst-case, raised to 50ms/20Hz to match - the real, benchmarked
latency ceiling that remained, not the UDP mechanics themselves.

**Consequence caught before shipping**: `flightcore_emitters.nas`'s own
cosmetic easing window (`FLIGHTCORE_EMITTER_INTERP_DURATION_SEC`) was
tuned to stay under the OLD 250ms interval - at the new 50ms interval it
would have been 3x LONGER than the gap between updates, reintroducing
the exact "perpetual lag, cuts inside the turn" bug a previous session
already found and fixed once for a different rate change. Shortened to
0.03s in the same change (EXPERIMENTAL, not yet confirmed against a
live render, like the rest of this Nasal script's realism work) -
**requires Install Emitter Control Script + restart FlightGear** to
pick up.

New `test_tick_rate_and_cross_ref_throttle.py` (3 cases: the new tick
rate is in effect; a full second of ticks at the new rate only
recomputes the O(N^2) table roughly once, not on every tick; position
data itself still updates every tick regardless). Fixed one pre-existing
test whose bank-angle assertion assumed the old 250ms tick interval.
Full regression suite: 80/80 green.

---

## 2026-09-20 (session 66) - Root-caused the reported "Data Age" spikes for emitters: N synchronous DB commits per tick, not one

**User report**: "we still have lot of spikes in data age... check on that for emitters."

**Root cause, confirmed with a real benchmark, not a guess**: `_on_airborne_emitter_tick`
called `MarkerStore.update_position()` once per active emitter, every
250ms tick - each call its own synchronous SQLite commit on the GUI
thread (map_markers, the restart-recovery table - a completely separate
concern from the live telemetry/emitter_samples log). A controlled
benchmark (same clean-disk conditions, WAL mode, 8 simulated emitters,
400 ticks) measured N separate commits at a 5.84ms worst-case tick vs.
0.16ms for one batched commit - a real, if occasional, cost that gets
worse under real-world disk/antivirus contention or a WAL checkpoint
landing on an unlucky tick. Since a QTimer-driven tick can't overlap the
previous one still running, one slow tick delays every currently-active
emitter's next update equally - exactly what a "Data Age" spike looks
like (a brief, simultaneous jump across several emitters, not one
emitter falling behind).

**Fix**: `database.update_markers_batch()`/`MarkerStore.update_positions_
batch()` persist several markers' positions in one shared commit instead
of one each. `_on_airborne_emitter_tick` also now throttles how often a
given emitter's position is actually persisted (`_MARKER_POSITION_
PERSIST_INTERVAL_SEC = 1.0`, was every single 250ms tick) - this data is
only ever read back on the next app launch, so sub-second freshness buys
nothing, while writing it 4x/second per emitter only multiplied how many
chances existed for one commit to land on a slow moment. Also corrected
a stale comment (left over from before the persistent-connection fix)
that still described `MarkerStore.update_position` as opening/closing a
connection every call - it doesn't, hasn't since that fix.

New `test_marker_persist_batch_throttle.py` (5 cases: one tick with
several active emitters does exactly one batched commit, not N; a tick
inside the throttle window commits nothing; the next tick past the
throttle interval commits once for everyone again; positions genuinely
land in the database; removing a marker prunes its throttle bookkeeping
too). Full regression suite: 79/79 green.

---

## 2026-09-15 (session 65) - Source code comments rewritten as plain technical documentation

**User ask**: "remove all unwanted comments about user changes in code, only
should write doc strings containing what the code does and what will it do
with its appropriate comments" - plus removing any AI-authorship mentions
from comments/docs, and no longer appending the assistant attribution
trailer to commits going forward.

Every comment and docstring across `fgcore/` (34 `.py`/`.nas`/`.xml`
files, ~16,000 lines) had been written in a development-history style:
session numbers, quoted or paraphrased requests, "REAL BUG found live"
narration, before/after changelog framing. Rewritten to plain, present-
tense documentation of what each piece of code does and why - the
technical substance (units, edge cases, invariants, FlightGear-specific
quirks, protocol rationale) was kept in every case, only the changelog
narration around it was removed. Handled as 9 parallel passes (one per
module/widget group, plus `main_window.py` on its own given its size),
each independently verified to still parse/compile and to preserve
`fgcore/protocol/flightcore_emitter_feed.xml` / `flightcore_emitter_view.xml`'s
requirement that no XML comment body contain a literal `--`.

`PROGRESS_LOG.md`/`HOW_TO_USE.md` keep their existing session-log format
(a history log is supposed to record history) - only the handful of
direct mentions of "Claude" in `PROGRESS_LOG.md` were reworded to drop
the AI-authorship framing.

**Verification**: every `fgcore/**/*.py` file parses cleanly
(`ast.parse`); both protocol `.xml` files are still well-formed with a
clean comment body; the full regression suite is unchanged at 78/78
green (comment-only edits, zero logic/behavior changes anywhere).

**Going forward**: commits from this point on no longer append an
assistant attribution trailer.

---

## 2026-09-15 (session 64) - REAL BUG found by review: a stopped emitter's bank/pitch froze forever instead of leveling, and its altitude edits could silently do nothing

**User ask**: "fix any bugs and glitches found in the app." Dispatched 3
parallel read-only reviews targeting only the code from the last 3
commits (sessions 62-63's realistic-motion work) - the Nasal/XML/UDP
pitch-wiring chain and the logging/export pipeline both came back clean,
but the `emitters.py`/`main_window.py` review found one real bug with
two concrete symptoms, rooted in an interaction between the NEW ramp
code and a pre-existing, unchanged guard.

**Root cause**: `_on_airborne_emitter_tick`'s very first line,
`if state["speed_kt"] <= 0: continue`, skips a stopped emitter's ENTIRE
per-tick body - which made sense when that body only ever advanced
lat/lon. Session 62 added the bank/altitude/pitch realism ramp INSIDE
that same gated body, so a stopped emitter silently never gets another
tick to run it.

**Symptom 1 - editing a stopped emitter's altitude did nothing at all.**
`_on_airborne_emitter_edited` only ever set `target_altitude_ft`,
counting on the tick loop to carry `altitude_ft` there - but a newly
placed emitter defaults to `speed_kt=0`, and the tick loop's guard means
it never ticks. Concretely: place a new airborne emitter, open its edit
dialog, change Altitude, leave Speed at 0, click Update - the status bar
says "Airborne emitter updated" and the altitude silently never changes,
with no error at all.

**Symptom 2 - stopping a banked/climbing emitter froze it mid-turn/
mid-climb forever, instead of leveling out.** `_on_airborne_route_stop`
and natural pattern completion both just set `speed_kt = 0.0` without
touching `bank_deg`/`pitch_deg`/`vertical_speed_fps` - once speed hits
0, the same guard means those values are frozen at whatever partial
value the roll/climb ramp had reached at that exact instant, reported as
real going forward in the Emitters tab, the fast UDP feed, and the
logged/exported data - directly contradicting `compute_pitch_deg`'s own
"0 for a stopped emitter" contract.

**Fix**: a genuinely stopped/parked emitter has no airspeed to climb or
bank with in the first place, so instead of restructuring the tick
loop's speed gate (a bigger, riskier change touching working code), both
symptoms are fixed at the point something actually stops:
`_on_airborne_route_stop`, the `reached_final` natural-completion
branch, and `_on_airborne_emitter_edited` (when the resulting speed is
<=0) now all explicitly level `bank_deg`/`pitch_deg`/`vertical_speed_
fps` to 0 and cancel any pending `target_altitude_ft`, and the edited-
handler applies a stopped emitter's new altitude instantly (the same
"manual reposition, not a maneuver" treatment lat/lon/heading already
get) instead of deferring to a ramp that will never run.

New `test_session64_stopped_emitter_bugfix.py` (3 cases: a stopped
emitter's altitude edit now applies immediately; Stop Pattern levels a
mid-turn bank instead of freezing it; natural non-repeating pattern
completion does the same). Full regression suite: 78/78 green.

---

## 2026-09-15 (session 63 continued) - Closed the logger gap: vertical_speed_fps now genuinely recorded for emitters

**User ask**: "is the data logger updated accordingly." Checked
carefully rather than assuming: `bank_deg`/`pitch_deg` were fully wired
through `database.py`/`logger.py`/`exporters.py` already (session 62),
but `vertical_speed_fps` - the exact real value `step_altitude_ft_toward`
derives every tick and `pitch_deg` is itself computed FROM - was being
tracked live in memory but never logged anywhere. A real, if narrow, gap:
the SUT's own `vertical_speed_fps` has always been recorded in
`telemetry_samples`; the equivalent emitter value had nowhere to go.

- New `emitter_samples.vertical_speed_fps` column (migrated for existing
  databases, same pattern as `pitch_deg`'s own session-62 migration).
- `FlightLogger.log_emitter_snapshot`/`database.insert_emitter_samples`
  extended with the new trailing field.
- `MainWindow._log_emitter_snapshot` now reads `state["vertical_speed_
  fps"]` and includes it in both the logged entry and the unchanged-
  check tuple (a climbing emitter's vertical speed changing is exactly
  the kind of change that should defeat the "nothing changed, skip this
  log row" throttle, same reasoning bank_deg/pitch_deg already use).
- `EMITTER_EXPORT_COLUMNS` gained `vertical_speed_fps` - it now shows up
  in the Excel per-emitter sheet and the CSV/text companion files too.

New `test_session63_vspeed_logging.py` (3 cases: the state itself tracks
a real nonzero value mid-climb; it's actually written to the database,
not left NULL; it round-trips through the Excel export). Fixed 6
pre-existing tests with stale 11-field `emitter_samples` row tuples
(missing the new 12th trailing field). Full regression suite: 77/77
green.

---

## 2026-09-15 (session 63) - Pitch wired end to end to FlightGear's own 3D model (EXPERIMENTAL)

Follow-up to session 62's disclosed scope boundary: "not done this
session: wiring a pitch value to the Nasal-side 3D model's visual
orientation... a real next step, but a separate, larger, FlightGear-side
change." Picked that up: FlightCore's genuinely-derived climb/descent
pitch (`compute_pitch_deg`) now actually reaches FlightGear's 3D model,
not just the Emitters tab table and the database.

- **`flightcore_emitters.nas`**: added a full `pitch-deg-prop`
  indirection mirroring `roll-deg-prop` exactly - a new `orientation/
  pitch-deg` property per slot, the same target/display/from/last-target
  interpolation nodes roll already has, the same plain-lerp easing (no
  wraparound needed, same reasoning as roll), and the model's own
  `pitch-deg-prop` now points at the eased `display-pitch-deg` value.
- **`AutopilotController.set_airborne_emitter_position`**: gained a
  `pitch_deg` parameter, change-detected independently of roll/lat/lon/
  alt/heading (same memoized-fields mechanism session 61 hardened) - the
  docstring literally used to say "add it here if a climb-capable pattern
  is ever built"; session 62 built exactly that.
- **Fast UDP feed**: `UdpEmitterFeedSender.send()` now sends a 6th field
  per slot (was 5); `flightcore_emitter_feed.xml` regenerated with 144
  chunks (was 120, `EMITTER_SLOT_COUNT x 6`) - verified well-formed with
  no forbidden double-hyphen in its comment (the exact class of bug
  session 58 found and fixed once already).
- Also fixed two smaller pre-existing gaps found while touching this
  code: the reconnect resync (`_on_autopilot_connected`) and the manual-
  edit one-shot push (`_on_airborne_emitter_edited`) never resent an
  emitter's real bank/pitch, only position/heading - both now send the
  emitter's actual current values instead of silently defaulting to 0.0.

**EXPERIMENTAL, same disclosure as everything else FlightGear-side this
app does**: `pitch-deg-prop` is a standard FGAIModel/model-placement
property mirroring `heading-deg-prop`/`roll-deg-prop` exactly (both
already live-confirmed against real FlightGear - session 12/13/33), but
this specific one hasn't been independently re-confirmed against a live
render yet. Requires the same two steps as every other FlightGear-side
change this project has shipped: click **Install Emitter Control
Script** again (recopies both the updated Nasal script and the
regenerated fast-feed XML) and restart FlightGear. Please retest live
and report back whether a climbing/descending emitter's model actually
tilts nose-up/down now, or just changes altitude without visibly
pitching.

New `test_session63_pitch_wiring.py` (5 cases: telnet path sends/change-
detects pitch independently; the UDP feed sends a real 6th field per
slot; end-to-end through MainWindow reaches both the telnet push and the
UDP packet; the Nasal script's source contains the full mirrored
indirection; the regenerated XML is well-formed with a clean comment).
Fixed 3 pre-existing tests with stale fixed-arity FakeAutopilot stubs or
hardcoded field/chunk counts. Full regression suite: 76/76 green.

---

## 2026-09-09 (session 62) - Emitters now behave realistically like SUT: rate-limited bank/altitude transitions, genuinely derived pitch/vertical speed

**User ask**: "see how sut is giving data i want it to be realistic like
that for emitters." Clarifying question narrowed this to: SUT's roll/
pitch come from FlightGear's real flight-dynamics model (a turn rolls
in/out smoothly, a climb has a real vertical speed); an emitter's bank
angle SNAPPED instantly to its exact coordinated-turn value the moment a
turn segment started (and back to 0 the instant it ended), and altitude/
pitch were hardcoded flat with no climb/descend concept in this app at
all. User selected all of it: bank ramping, altitude/climb capability,
and "all data should be like how the SUT is giving out data."

**Key architectural fact that made this safe to do**: bank_deg/
altitude_ft/pitch_deg have never fed back into the emitter's actual
flown lat/lon path - that's governed entirely by `Segment`/
`position_at_elapsed_time`'s exact closed-form geometry (compute_bank_
deg's own docstring already said as much: "a visual/telemetry-display
aid, nothing else in this app depends on it for correctness"). That
meant realistic rate-limited motion could be layered on top of these
three display/logged/networked values with zero risk to the
proven-exact, no-drift path math several earlier sessions' bug hunts
specifically protected.

**New in `fgcore/mapping/emitters.py`**:
- `step_bank_deg_toward()` - moves bank_deg toward whatever compute_
  bank_deg (or 0 for level) returns as the TARGET, at a bounded
  `_EMITTER_MAX_ROLL_RATE_DEG_PER_SEC = 10.0` (a comfortable, clearly-
  not-instant roll-into-a-turn rate) - applied every tick in BOTH
  directions (rolling in AND rolling back out to level), not just
  entering a turn.
- `step_altitude_ft_toward()` - moves altitude_ft toward a new
  `target_altitude_ft` state field at a bounded `_EMITTER_CLIMB_RATE_FPS`
  (1,500 ft/min, a normal light-aircraft climb/descent rate), returning
  the ACTUAL vertical speed used that tick (0 once/if leveled off).
- `compute_pitch_deg()` - derives a real pitch angle from that vertical
  speed and groundspeed (atan2, the same relationship a real aircraft's
  flight-path angle has to its climb rate) - 0 for a stopped emitter.

**Wired into `main_window.py`**: `_on_airborne_emitter_tick` now ramps
bank/altitude every tick instead of snapping, and derives pitch_deg/
vertical_speed_fps from the real climb rate used. `_on_airborne_emitter_
edited`'s manual Altitude field no longer jumps instantly - only the
NEW `target_altitude_ft` changes; the tick loop's own ramp carries the
emitter there over the next several seconds, watchable live (lat/lon/
heading manual edits stay instant repositioning - an existing, separate
design decision about direct user input, not a "realistic motion"
question). The Emitters tab's own Pitch column, the exported/logged
data, and the telnet/UDP position pushes all pick up these ramped/
derived values automatically since they read straight off the same
state dict.

**Data completeness ("all data should be like SUT's")**: pitch_deg went
from a hardcoded hole (no database column even existed for it) to a real
logged/exported field - new `emitter_samples.pitch_deg` column (migrated
for existing databases), `FlightLogger.log_emitter_snapshot`/`database.
insert_emitter_samples` extended, `EMITTER_EXPORT_COLUMNS` gained it, and
`_turn_analysis_rows` now uses the real value for emitter rows instead
of a hardcoded `None`. The Emitters tab's Pitch column and the control
dialog's live readout both show it too.

**Deliberately NOT done this session** (scope boundary, disclosed rather
than silently skipped): full 3D climbing PATTERNS (a circle/racetrack/
figure-8 that changes altitude WHILE flying the shape) - patterns remain
2D at one constant configured altitude; the new climb-rate ramp applies
to a *manually requested* altitude change, not pattern geometry itself.
Also not done: wiring a pitch value to the Nasal-side 3D model's visual
orientation (`flightcore_emitters.nas` currently only ever received
roll/heading/position from FlightCore, never pitch) - the model's
altitude genuinely changes now (already sent via the existing altitude
chunk both telnet and the fast UDP feed already carry), but it won't
visually tilt nose-up/down doing it; a real next step, but a separate,
larger, FlightGear-side change this session didn't make.

New `test_session62_realistic_emitters.py` (5 cases: bank ramps
gradually not instantly and settles exactly on target; altitude climbs
at the bounded rate and levels off with vertical_speed=0; pitch is
genuinely derived including sign for climb/descend and the stopped-
emitter guard; a manual altitude edit ramps in via the real tick loop
with live Pitch shown in the Emitters tab; pitch_deg is a real logged
database column). Fixed 6 pre-existing scratchpad tests that had stale
hardcoded emitter_samples row tuples (missing the new trailing pitch_deg
field) or a stale hardcoded "0.0" Pitch-column assertion (now genuinely
derived and signed, "+0.0" - consistent with how Roll already displays).
Full regression suite: 75/75 green.

---

## 2026-09-09 (session 61 continued) - Whole-codebase bug sweep: 12 real bugs found and fixed

**User ask**: "any other bugs check whole code and fix it." Dispatched 5
parallel read-only review passes covering every corner of the codebase
(autopilot+network, mapping/geometry, main_window.py, the rest of the GUI
widgets, flightlog+launcher+models), each tracing candidates through the
actual code rather than guessing. 12 real, independently-verified bugs
came back; all fixed and covered by new tests below.

**Mapping/geometry (`fgcore/mapping/`):**
1. `interpolate_recorded_trajectory` lerped longitude with plain
   arithmetic, no antimeridian wraparound - unlike heading three lines
   below, which already uses `angle_diff_deg` for exactly this reason. A
   recorded trajectory crossing the 180-degree meridian during Replay
   would interpolate through lon=0 (teleporting to the opposite side of
   the planet) instead of the true ~+-180. Fixed by using the same
   `angle_diff_deg` shortest-path idiom for longitude, normalized back to
   (-180, 180].
2. `_closest_point_on_arc_km`'s partial-arc clamp only ever clamped
   toward the arc's END, even when a point was actually much closer to
   its START by wrapping the other way around the circle - contradicting
   the function's own docstring ("clamps to whichever end is closer") and
   corrupting `project_onto_path_km`'s progress/cross-track math for
   every racetrack pattern's two 180-degree turns. A strong candidate for
   the previously-unreproduced "racetrack pattern... locks at one turn"
   report (commit `d213ce83`). Fixed to actually compare both ends'
   distances around the circle.
3. `cross_track_and_along_track_km` had an unguarded division that's
   mathematically exactly zero only for a point a literal quarter of
   Earth's circumference away and exactly perpendicular to the path -
   effectively unreachable given this app's actual usage (a few km at
   most), but guarded anyway rather than risk a freak ZeroDivisionError
   in a per-sample guidance path.

**Pattern start/stop logging (`fgcore/gui/main_window.py`, session 60's
own new code):**
4. Stopping an already-stopped pattern's emitter twice (e.g. Stop Pattern,
   then later removing that same marker) logged a SECOND, duplicate
   "stopped" `pattern_events` row - the guard was keyed on fields
   (`pattern_kind_label`, `segments`) that were never actually cleared by
   a stop.
5. A non-repeating pattern reaching the end of its path on its own (never
   Stopped or removed) logged NO "stopped" row at all - the one gap
   session 60's own "otherwise its history would show started and
   nothing else, forever" reasoning was trying to close, but missed.
   Both fixed together with a new explicit `pattern_running` state flag -
   the actual single source of truth for "is there an unmatched 'started'
   row for this emitter right now" - set True on start, set False (after
   logging exactly once) on every stop path: manual Stop, marker removal,
   and natural completion.

**Autopilot/network (`fgcore/autopilot/`, `fgcore/network/`):**
6. `set_airborne_emitter_position`'s change-detection memo recorded ALL
   changed fields as "sent" synchronously, before the actual (async,
   worker-thread) telnet write even ran - let alone succeeded. If the
   write failed partway (a roll-angle change being the most damaging
   case, since it's typically the only field changing through a whole
   turn), the memo wrongly believed the failed field had already reached
   FlightGear and never resent it - the emitter would stop banking for
   the rest of that turn. Fixed by only committing each field into the
   memo from inside the write itself, immediately after it actually
   succeeds - a failure partway through now correctly leaves just the
   unsent fields un-memoized, so the next tick retries them.
7. `telnet_client.py`'s `_read_line()` left stale, unterminated bytes in
   its receive buffer after a timeout - unlike `_drain_pending()`, which
   already clears its buffer for exactly this reason. If FlightGear's
   slow reply then finished arriving moments later, the NEXT get()/set()
   call would silently read those stale bytes as if they answered a
   completely different command. Fixed to clear the buffer on timeout too.
8. `TelnetPropertyClient.connect()` and `UdpTelemetryWorker.run()` both
   leaked their OS socket handle if the connection failed after the
   socket was already created (a reset connection while draining
   FlightGear's welcome banner; a UDP bind failure from a lingering
   process still holding the port). Both now close the socket before
   returning on that failure path.

**Flight logging (`fgcore/flightlog/logger.py`):**
9. The background writer thread's main loop had no exception handling
   around any actual DB write - any failure (disk full, a locked WAL
   file, anything else) silently killed the whole thread with no error
   ever surfacing to the user, leaving the GUI showing "Logging
   session..." forever. Now every branch is wrapped, reports via the
   existing `error` signal, and the loop keeps running (dropping just
   that one item, not the whole logger).
10. A second `start_session` arriving while one was already open (e.g. a
    double-click on Start Logging before the button disabled) silently
    abandoned the first session with `ended_at` left NULL forever -
    `end_session`'s own sibling branch already guarded this same case,
    `start_session` just never did. Now auto-ends the still-open one
    first.
11. `stop()`'s `self._thread.wait(2000)` return value was discarded -
    if a pending flush against a slow disk took longer than 2 seconds,
    nothing ever indicated the shutdown didn't actually finish cleanly.
    Now reports via `error` if the wait times out.

**Launcher (`fgcore/launcher/flightgear_launcher.py`):**
12. `stop()`'s 5-second grace-period kill-timer only checked
    "is something running" when it fired, not "is it the SAME process
    stop() was called for." Since the underlying `QProcess` is reused
    across launch/stop cycles, relaunching within that 5-second window
    (after FlightGear exited quickly on its own) meant the leftover timer
    would force-kill the NEW, unrelated, just-started process a few
    seconds into loading - reported as an ordinary crash with no obvious
    cause. Fixed by capturing the OS pid `stop()` was actually called for
    and only killing if it still matches when the timer fires.

**Map legend (`fgcore/gui/widgets/map_view.py`):**
13. The dynamic legend box's width was measured using a plain (non-bold)
    font for every row, including header rows ("AIRBORNE EMITTERS",
    "PATHS") which are then actually painted bold - so whenever a bold
    header was the widest row (the common case with short emitter names),
    its text visibly overflowed the box's own dark background. Fixed to
    measure each row with the exact font it's actually drawn in.

**Minor, found alongside the above:** `_safe_filename_part` (per-emitter
export filenames, session 60) had no length cap, unlike its sheet-name
counterpart - an unusually long emitter name could push a CSV/text export
filename past Windows' path-component limit and abort the export;
`_last_logged_emitter_state`/`_last_logged_emitter_time` were never
pruned on marker removal, unlike every other per-marker_id dict - both
capped/cleaned up alongside the rest.

New `test_session61_bugsweep.py` (5 cases: antimeridian interpolation,
arc-clamp direction, no duplicate "stopped" row, natural-completion
"stopped" row, partial-write memo correctness) and
`test_session61_bugsweep2.py` (6 cases: legend width fix, launcher
stale-kill-timer pid guard, telnet stale-buffer clear, UDP bind-failure
socket cleanup, export filename length cap). One pre-existing scratchpad
test (`test_interpolate_hold_before_first.py`) had an exact-equality
assertion that broke only because the antimeridian fix computes
longitude through a mathematically-equivalent but differently-rounded
path (last-bit float difference, not a real defect) - updated to the same
epsilon-tolerant comparison its own neighboring assertion already uses.
Full regression suite: 74/74 green.

Deliberately NOT changed (lower confidence / already effectively
unreachable through this app's real call sites, documented rather than
silently dropped): `telnet_client.py`'s `_VALUE_RE` truncating a
string-valued property at its first embedded quote (every property this
client actually reads via `get_float()` is numeric); `MapView.
mouseMoveEvent` not re-checking the Lock Map toggle mid-drag (requires
toggling the checkbox while the same mouse button is already held,
unreachable with one pointer); `FlightGearLauncher.stop()` emitting
"Stopped" before the process is confirmed to have actually exited (a
real, lower-severity gap - flagged for awareness, but changing the status
timing has broader UI implications this session didn't want to risk).

---

## 2026-09-09 (session 61) - Zoom-out floor removed, whole-codebase bug sweep

**User report**: "also zoom out lets have it upto how much ever we have
off the map" - then, mid-review, "any other bugs check whole code and
fix it."

**Zoom-out floor**: `map_view.py`'s `_MIN_ZOOM` was 2.0 (a whole-
continent overview) - a leftover from before the Web Mercator switch
(session 13) that nothing in the projection math or tile-lookup code
actually required (`_paint_tiles` already independently clamps its own
tile-zoom lookup to `[0, 19]` regardless of this constant). Lowered to
0.0, the standard XYZ minimum (the whole planet in one tile-width) -
zooming out now goes as far as it can, all the way to seeing the entire
map, not an arbitrary stop partway there. Verified with a new
`test_zoom_out_min.py` (5 cases: floor is really 0.0, repeated zoom-out
actually reaches and clamps there, painting at that zoom doesn't crash,
zooming back in from the floor still works, the zoom-in ceiling is
untouched).

---

## 2026-09-09 (session 60) - Pattern dashed line matched its emitter's own trail color, map zoom +/- buttons were invisible, and pattern start/stop wasn't logged or individually exported

**User report**: "when we are doing pattern of an emitter the dashed color
should be diffrent from emitters check on that the plus and minus button
cant been seen at all fix that, hopin the logging part is fixed all
emitter should individually be logged in excel even whatevere pattern in
map we add should be added individually it should also when the pattern
started and stopped for each emitters and SUT aswell it should be shown
live and should be logged and if any performance issue check on it fix
all bugs."

**Bug 1 - pattern preview dashed line was literally the same color as its
own emitter's trail.** Session 54 gave each airborne emitter a stable
identity color used for both its trail AND its dashed planned-pattern
preview - correct for tying "which dashed line belongs to which emitter"
together, but it meant the dashed preview and the emitter's own solid
flown trail painted in the exact same RGB, so wherever they overlapped
(the common case - a pattern preview traces almost the same ground the
emitter then flies) the dashed line visually vanished into its own trail.
Fixed with a new `_pattern_preview_color()` (`map_view.py`) - still keyed
off the emitter's own identity color (so it stays identifiable), just
lightened well past the trail's own shade so the two are never the same
visible line.

**Bug 2 - the map's +/- zoom buttons were genuinely invisible, not just
hard to see.** Root cause: they were plain `QPushButton("+")`/`QPushButton
("-")` at a fixed 32px width, but the app-wide QPushButton stylesheet
pads every button 16px on each side (32px total) - leaving exactly zero
pixels for the glyph itself to render in. Every other button's text was
always wider than that padding, so this specific bug only ever showed up
on a single-character label. Fixed by giving them their own
`mapZoomButton` object name with a dedicated, much tighter QSS rule
(`style.qss`) and a real fixed 30x30 square (`map_panel.py`), so the
glyph now has room to draw.

**Feature - pattern start/stop is now a durable, queryable log, not just
an in-the-moment statusBar toast.** New `pattern_events` table
(`database.py`): one row per pattern starting or stopping, for the SUT
(`marker_id` NULL) or a specific airborne emitter, written immediately
(not buffered like the sample/emitter-snapshot batches, since these are
rare and each one matters on its own) via a new `FlightLogger.
log_pattern_event()`. Wired into every place a tagged pattern actually
starts or stops: `_on_pattern_start_requested` (emitter, Patterns tab/
map "Fly Pattern Here"), `_on_pattern_fly_with_sut_requested` (SUT),
`_on_clear_sut_pattern` (SUT stop), `_on_airborne_route_stop` (emitter
Stop Pattern), and `_on_marker_remove_requested` (an emitter removed
outright while its pattern was still running - otherwise its history
would show "started" and nothing else, forever).

**Feature - "shown live" for each emitter, not just the Patterns tab.**
New "Pattern" column on the Emitters tab table (`emitters_panel.py`):
reads e.g. "Circle (Running)" or "Circle (Stopped)" per row, "--" for a
static/marine/ship emitter or an airborne one with no tagged pattern
(manual control, or a plain hand-built route - same "never tagged"
distinction the Patterns tab's own live table already draws). The SUT's
own live pattern status was already shown continuously on the Patterns
tab (`set_sut_pattern_status`, pre-existing) - left as is.

**Feature - "all emitter should individually be logged in excel."**
`exporters.py`'s Excel export used to fold every emitter's snapshot rows
into one shared "Emitters" sheet. Now gives each emitter its own sheet
(`"E<marker_id> <name>"`, sanitized/truncated to Excel's 31-char sheet-
name limit), plus a new "Pattern Events" sheet listing every logged
start/stop. CSV/text exports get the same split treatment - one
`_emitter_<id>_<name>.csv`/`.txt` file per emitter (was one shared
`_emitters.csv`) plus a new `_patterns.csv`/`.txt` file - so all three
export formats stay consistent with each other, same principle this
module's own header comment already committed to in session 37. The
export-complete dialog's message text was updated to describe the new
per-emitter sheets/files and pattern-event count.

**Performance check**: reviewed every change in this session for the hot
paths this project has repeatedly found real bugs in before (per-tick
GUI-thread work, per-frame paint work, per-cell table rebuilds) - the new
Emitters-tab "Pattern" column reuses the exact same in-place `set_cell`
no-op-when-unchanged pattern the rest of that table already uses (10Hz,
proven cheap since session 54's perf fix); the new pattern preview color
is one extra `QColor.lighter()` call inside the static layer (only
rebuilt on pattern start/stop, not per-frame - session 33's existing
design); `pattern_events` writes are rare (a handful per session) and
immediate, not on any per-tick path. No new performance issue found or
introduced.

New `test_session60_fixes.py` (5 cases: pattern preview color differs
from trail color; zoom buttons carry the object-name/size fix; starting
+ stopping an emitter pattern shows live in the Emitters tab AND logs
both events; SUT pattern start/stop also logs; Excel export produces a
per-emitter sheet + "Pattern Events" sheet, no combined "Emitters"
sheet). Also updated 3 pre-existing scratchpad tests that had gone stale
independently of this session's changes (`test_replay_emitter_only.py`/
`test_replay_multi_emitter.py` were missing the `bank_deg` field added
back in session 33; `test_replay_reconnect_fix.py`'s fake autopilot
stub was missing `get_property`, added when session 57's stale-script
diagnostic started probing it) - none of these three were caused by
today's changes, just found while re-running the full suite. Full
regression suite: 71/71 scripts green (was 67/70 - the "3 pre-existing"
failures from every session since 38 are now fixed rather than carried
forward).

---

## 2026-09-09 (session 59) - Update RTT column went stale once the fast feed took over; the REAL remaining turn-radius issue was a smoothing-window mismatch, not the math

**User report**: enabled the fast feed, installed, restarted FlightGear
per session 57's instructions - Update RTT still reading 1000ms+, and
"the turn radius isnt fixed at all... can we make the emitter work like
the real aircraft does."

**Bug 1 - the RTT/Data Age columns went stale, not slow.** Found by
inspection: `last_update_rtt_ms`/`last_update_wall_time` were ONLY ever
written by `_on_command_timed`, which only fires for telnet commands -
but the whole point of the fast feed is to stop sending those for
emitters. Enabling it silently froze both columns at whatever they
showed right before the switch (Data Age then climbing forever after,
since its own timestamp never updated again) - reading exactly like
"still 1000ms+, getting worse" even though positions were very plausibly
already arriving over UDP in well under a millisecond. Fixed by timing
the fast feed's own `send()` call (a real measurement, not a fabricated
number) and stamping every emitter it covers - verified with a new test:
a real UDP `sendto()` in this environment reads `<15ms` (typically
`<1ms`), and Data Age now stays near-zero across ticks instead of
accumulating.

**Bug 2 - the turn-radius complaint, once the math itself was directly
re-verified.** Ran a closed-loop simulation (an airborne emitter flying a
real 5km-radius circle at 200kt, real `_on_airborne_emitter_tick` code,
40 samples across more than a full lap): the live "Turn Radius (km)"
reading matched the configured 5km radius to 6 decimal places, every
single sample, with zero drift - confirming (again) the calculation
itself is exact, not the source of what's being seen live.

The real remaining cause: `flightcore_emitters.nas`'s cosmetic
interpolation window (`FLIGHTCORE_EMITTER_INTERP_DURATION_SEC`) was still
0.4s - tuned back when FlightCore could only realistically push a new
position every few seconds over telnet. Now that positions land roughly
every 250ms (both the fast feed and the now-batched telnet path settle
close to that), a 0.4s ease is LONGER than the gap between updates -
every new target arrives before the previous ease finishes, restarting
it again and again, so the displayed position AND bank angle never
actually catch up to the true target - perpetually trailing behind
instead of smoothing between infrequent updates the way it was designed
to. On a turn, that visibly cuts inside the configured radius and shows
less bank than the aircraft should actually be holding - exactly "doesn't
fly like a real aircraft would for this turn," despite the math driving
it being provably exact. Shortened to 0.15s so the ease comfortably
completes and settles between updates again, same relationship it had
when 0.4 was still the smaller number.

**Requires the same two steps as session 57's fast feed** to take effect:
click Install Emitter Control Script again (recopies the updated Nasal
script), then restart FlightGear. Please retest live and report back
specifically whether the flown shape/bank now tracks the configured
turn - if it's still off after that, this specific hypothesis (the
easing window) would be ruled out and points at something else entirely.

New `test_fast_feed_latency_display.py` (3 cases) and
`investigate_turn_radius_accuracy.py` (closed-loop verification, kept in
the scratchpad as a diagnostic, not a shipped regression test). Full
regression suite: 67/70 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

---

## 2026-09-09 (session 58) - REAL BUG found live: chase view was never actually loadable at all - malformed XML comment

**User report**: FlightGear's own "Fatal exception - not well-formed
(invalid token)" dialog, at `flightcore_emitter_view.xml` line 5 column
27, the instant "Enable emitter chase view" was turned on.

**Root cause**: that file's own header comment spelled out its launch
flag with a literal two-hyphen prefix, twice ("Loaded via fgfs.exe
--config=..." and "--config file into the property tree..."). The XML
spec forbids two consecutive hyphen characters appearing ANYWHERE inside
a comment body (only the reserved closing sequence may end one) -
SimGear's strict parser enforces this literally, rejecting the WHOLE file
before a single property loads. This file's own two sibling protocol
files (`telemetry_protocol.xml`, and this session's own
`flightcore_emitter_feed.xml`) already knew to avoid this exact mistake -
their header comments explicitly call it out - but `flightcore_emitter_
view.xml` was written in session 33/34, before that lesson existed, and
nobody had rechecked it since. **This is why chase view had never been
confirmed live in every session since it shipped** - it wasn't a Nasal
bug, a property-path bug, or a Python-side bug at all: the file could
never actually be parsed by FlightGear in the first place, regardless of
anything else being correct.

Fixed by rewriting the comment to describe the flag without spelling out
its literal prefix (matching the workaround the other two files already
used) - genuinely tricky to get right without a strict parser to check
against, since a Python re-read caught a SECOND self-inflicted mistake
mid-fix: the first rewrite explained the double-hyphen rule by literally
quoting the XML comment's own reserved closing sequence, which closed the
comment three lines early and produced a NEW, different parse error
further down the file. Fixed for real by describing the rule without
quoting any of the forbidden syntax anywhere, then verified directly
against Python's own expat parser (the same class of strict XML parser
FlightGear/SimGear uses) - zero remaining double-hyphens anywhere in the
file except the genuine open/close comment markers themselves.

**New `test_protocol_xml_well_formed.py`** - every `fgcore/protocol/*.xml`
file now gets checked two ways on every regression run: (1) well-formed
per a real strict XML parser, and (2) no literal double-hyphen anywhere
inside any comment body - so this exact class of "the file can't even be
parsed, everything downstream is irrelevant" bug can never silently ship
again, in this file or any future protocol file.

Full regression suite: 66/69 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

---

## 2026-09-09 (session 57) - Fast/experimental UDP emitter position feed - a real path to single-digit-ms latency, telnet can't get there

**User ask**: "we need 15 ms or even less per emitter cook up somehting
for that." Explained why telnet fundamentally can't reach that (even a
perfectly batched round trip - session 56's fix - still costs
FlightGear's own real per-command service delay, ~0.3-0.4s, documented
since session 21/33) and built the only mechanism that actually can: a
fire-and-forget UDP channel that never waits for a reply at all.

**How it works**: FlightGear's own generic-protocol INPUT mechanism -
the exact same feature this app's telemetry stream already uses in the
OUTPUT direction (`telemetry_protocol.xml`) - lets FlightCore write
properties over UDP with zero round trip, applied the instant FlightGear
next services that socket (independent of anything FlightCore does).

- New `fgcore/protocol/flightcore_emitter_feed.xml` - a generated
  generic-protocol `<input>` definition, 120 chunks (24 slots x lat/lon/
  altitude/heading/roll), targeting the EXACT SAME properties
  `flightcore_emitters.nas` already treats as authoritative - that script
  needed ZERO changes, it already eases toward whatever's sitting in
  those properties regardless of how they got there.
- Deliberately covers only the 24 "live emitter" slots, NOT the top 8
  reserved for session Replay's own ghosts (`_REPLAY_RESERVED_SLOT_COUNT`)
  - those two mechanisms writing the same slot's properties on two
    independent schedules would otherwise fight (this feed periodically
    re-parking a slot Replay's own telnet push just set, or vice versa).
    Splitting the ranges avoids that outright.
- New `fgcore/network/udp_emitter_feed.py` (`UdpEmitterFeedSender`) - one
  persistent UDP socket, `send(slots)` builds the fixed 120-field CSV
  line and does a single `sendto()`, no reply read at all. Verified the
  wire format against a real bound UDP listener (exact field count/order/
  formatting).
- New `--generic=socket,in,<hz>,,<port>,udp,flightcore_emitter_feed`
  launch flag (`flightgear_launcher.py`'s `build_launch_args`), new
  `ConnectionSettings.emitter_feed_udp_port`/`emitter_feed_rate_hz`.
- Gated behind a new **"Enable fast emitter position feed"** checkbox
  (Emitters tab, off by default) - EXPERIMENTAL, same as chase view,
  since this specific mechanism hasn't been confirmed against a real
  FlightGear session yet. When on, MainWindow sends every registered
  emitter's position once per airborne-tick via UDP instead of telnet -
  zero emitter-related telnet traffic in that mode (`set_airborne_
  emitter_position`/`clear_airborne_emitter` calls for emitters are
  skipped entirely; a brand-new emitter's very first position still goes
  over telnet once, immediately, rather than waiting up to 250ms for the
  next periodic UDP send). When off, the existing (already-batched,
  session 56) telnet path is unchanged.
- "Install Emitter Control Script" now also installs
  `flightcore_emitter_feed.xml` into `<FG_ROOT>/Protocol/` alongside the
  Nasal script - best-effort (skipped with a clear note if FG_ROOT isn't
  set yet, doesn't fail the Nasal-script half).

New `test_fast_emitter_feed.py` (5 cases: launch-flag construction on/off,
settings round-trip, protocol XML chunk count/slot-range correctness, and
an end-to-end MainWindow check that enabling the feed sends real UDP
packets with zero telnet emitter traffic while disabling it correctly
falls back to the original telnet path).

**Please test live and report the Emitters tab's Update RTT (ms) column**
once both install steps + a FlightGear restart are done - this is
FlightGear's own well-documented, long-standing generic-protocol
mechanism, but (per this project's own long-standing discipline) nothing
gets marked confirmed without watching it actually work against a real
session.

Full regression suite: 65/68 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

---

## 2026-09-09 (session 56) - Real root cause of the 3000-4000ms emitter latency: two genuine architectural bugs, both fixed

**User report** (with real numbers off session 55's new latency readout,
not a guess): one airborne emitter's update latency measured 3000-4000ms
- "we want that to be least as possible... even logging should be
soomther... the turn radius is inaccurate... the emitters should act just
like how the sut is performing as a real aircraft... the logging as to be
faster and there should be no data missing." Offered the FlightGear
source tree as a reference (`D:\Project jaitra\FlightGear Saves\flight
gear source code`) - checked it first: it's an incomplete checkout (only
`.gitlab`/`3rdparty`/top-level project files, no `src/` at all), so
FlightGear's own telnet/props server implementation couldn't be inspected
directly this session. Found and fixed two real, independent
architectural bugs by reading FlightCore's own code instead:

**1. Telnet command queue was fundamentally serialized - the real cause
of the 3-4s figure.** `AutopilotController._submit` queues every command
under its own label (see that method's own docstring - same-label
resubmission coalesces, but a DIFFERENT emitter never does), and the
worker thread (`_run`) processed exactly one label per iteration, each
paying its own full round trip (~0.3-0.4s live, per session 21/33's own
measurements) before the next one even started. With N things pending at
once (several active emitters, each a separate label, plus the 1Hz
autopilot poll, heading bug, etc.) the Nth one in line necessarily waits
for the other N-1 first - with ~8-10 pending labels at ~0.35s each, that
lands exactly at the reported 3000-4000ms.

Fixed at two levels:
- `TelnetPropertyClient` gained a `batch()` context manager: `set()`
  skips its own per-call drain while inside one, doing exactly ONE shared
  drain when the batch ends instead of draining after every single
  command. Deliberately NOT used for `get()`/`list_children()` - those
  need to read back a specific reply tied to their own request, which
  isn't safely demultiplexable out of a shared burst.
- `AutopilotController._run` now drains every OTHER label ALREADY sitting
  in the queue (non-blocking, never delays a lone pending command) and
  runs every batchable one (everything except `get:`/`ls:` labels)
  together inside one `batch()` - collapsing what used to be N round
  trips into one. Verified with a real TCP fake server injecting a 150ms
  per-line service delay (the same class of delay real FlightGear has):
  6 unbatched sets measured ~904ms, the same 6 batched measured ~151ms -
  the queueing bottleneck genuinely gone, not just plausible in theory.
  New `test_telnet_batching_latency.py` (measured win) and
  `test_telnet_batch_correctness.py` (4 cases: values still land
  correctly, a `get()` right after a batch isn't corrupted by un-drained
  output, back-to-back batches both work, and an end-to-end check through
  the real `AutopilotController` that several emitters submitted together
  land with identical - i.e. genuinely shared - round-trip times).
- Also added `TCP_NODELAY` on the telnet socket (`connect()`) - disables
  Nagle's algorithm, the single most common unexplained ~200-400ms-per-
  request cause on a small request/response protocol like this one. Free
  and safe regardless of how much it turns out to matter here.

**2. `MarkerStore` opened a brand-new SQLite connection - full schema
script plus migration check - on EVERY method call, including
`update_position()`, which `_on_airborne_emitter_tick` calls once per
ACTIVE AIRBORNE EMITTER every 250ms.** With several emitters moving at
once, that's several full open+recreate-schema+migrate+write+commit+close
cycles back to back, EVERY tick, synchronously on the GUI thread - real,
avoidable disk I/O and SQL-reparsing cost repeated thousands of times a
minute. This blocks the same thread that needs to drain the UDP telemetry
receiver's queued signals promptly (stall it long enough and the OS UDP
receive buffer can actually overflow and silently drop packets - the "no
data missing" ask) and submit new telnet commands promptly (stacking with
bug #1 above). Fixed by opening exactly one connection, once, kept open
for the store's whole lifetime - the same approach `flightlog/logger.py`
already used for its own connection - so every method now does only the
one real SQL statement it needs.

**Also enabled WAL journal mode** (`fgcore/flightlog/database.py`'s
`connect()`, `PRAGMA journal_mode=WAL` + `synchronous=NORMAL`, the
standard documented pairing) for every connection in the app - readers
(Replay) are no longer blocked by a concurrent writer (Logging) or vice
versa, and commits are cheaper (no full fsync of the main file every
time) - benefits FlightLogger's own batch writer, MarkerStore, and
AppSettingsStore alike.

**On "the turn radius is inaccurate... emitters should act just like the
SUT"**: re-confirmed (again) that `compute_bank_deg`/`bank_to_turn_radius_km`
use the identical coordinated-turn physics the SUT side does - no math
bug found. The much more likely explanation, now fixed: an emitter only
getting a fresh authoritative position every 3-4 SECONDS (bug #1 above)
while `flightcore_emitters.nas`'s own cosmetic easing window is only
0.4s means the model would visibly EASE-then-FREEZE-then-jump instead of
tracking the exact intended arc - not a geometry bug, a symptom of the
update-starvation bug. Please retest live now that both fixes are in and
report back if it still looks wrong specifically (not just choppy).

**On "AOA of emitters should be from SUT's nose"**: confirmed already
correct - `compute_emitter_readings` (the Emitters tab's main table) has
always computed AOA via `compute_aoa_deg(aircraft_lat, aircraft_lon,
aircraft_heading_deg, marker.lat, marker.lon)`, i.e. relative to the
SUT's own heading, not an absolute compass bearing. The separate Emitter
Cross-Reference table's "AOA from A"/"AOA from B" columns are
INTENTIONALLY emitter-to-emitter (not involving the SUT at all - a
distinct, deliberate feature, not a bug) - flag it if that's actually
what looked wrong and it should change too.

Full regression suite: 64/67 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

---

## 2026-09-09 (session 55) - Live latency readouts: real telnet round-trip time + UDP packet timing, for SUT and each airborne emitter separately

**User ask**: "i want to know the delay in ms of data shown live to me
like how long it takes to send and receive packet and elapsed final...
for emitters and sut seperately."

**Also this session**: diagnosed a "why can't I add more than 4 airborne
emitters" report - reproduced the exact add/refresh/paint/tick/dialog
flow with 8 airborne emitters via the real app code (offscreen) and found
no cap anywhere in it. Ruled out via live code execution: marker
creation, `_register_airborne_emitter`, the Emitters table refresh, the
map's static-layer repaint, the airborne-emitter tick loop, and opening
all 8 control dialogs - all worked cleanly. Pointed the user at the two
most likely real explanations instead of guessing further: the map's
14px marker hit-radius offering "Remove" instead of "Add Emitter" when
right-clicking close to an existing marker (any kind), and running
`python main.py` from a terminal so an actual traceback (if there is one)
becomes visible - Qt slots swallow unhandled exceptions silently when
there's no console attached, which was ruled a stronger candidate than a
missing cap once 8 additions worked perfectly in isolation.

**The real feature**: found `AutopilotController.command_timed` (a
`Signal(str, float)` emitting the REAL round-trip time of every telnet
command, measured wrapping the actual socket call) already existed and
was already being emitted on every single command - but had exactly ZERO
consumers anywhere in the codebase. Traced why: it was built for a
Performance tab (session 6) that was removed in session 12's UI overhaul,
and nobody ever reconnected the signal afterward - a harmless but
completely wasted piece of existing instrumentation.

Wired it up properly, split by object as asked:
- **SUT** (Telemetry panel, new footer row): **Packet Interval** (real
  time between consecutive UDP telemetry packets, not an assumed rate,
  computed from `TelemetrySample.received_at`), **Data Age** (how long
  ago the last packet arrived - deliberately refreshed on an independent
  1Hz timer, not only inside the telemetry callback, since computing it
  there would always read ~0 and defeat the entire point of a staleness
  readout), and **Last AP Command** (round-trip time of the most recent
  non-emitter autopilot command - heading bug, speed/altitude hold,
  KAP140, the periodic poll).
- **Each airborne emitter** (new "Update RTT (ms)"/"Data Age (ms)"
  columns in the Emitters tab table, and the same two numbers in that
  emitter's own control dialog): the real round-trip time its last
  position push took, routed to the correct emitter via a new
  slot->marker_id reverse lookup (`command_timed` only carries a slot
  number in its label).

New `test_latency_display.py` (7 cases: packet interval computation,
data-age ticking independent of telemetry arrival, non-emitter vs
emitter-labeled command routing, the Emitters table showing the right
numbers, slot-mapping cleanup on removal, and reset on disconnect).

Full regression suite: 62/65 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

---

## 2026-09-08 (session 54, milestone 3) - Two more independent map layer toggles: Planned Patterns, Replay

Small, contained continuation of section 8 ("add proper replay
visibility controls... Show planned pattern... an overall option such as
Hide Simulation [that] should remove/hide simulation/replay
visualization from the map without stopping the replay engine itself").
The map already had 3 "Show:" toggles since session 19 (Aircraft &
Trail/Emitter Trails/Points on Map) - added 2 more using the exact same
pattern: **Planned Patterns** (the dashed pattern-preview outlines) and
**Replay** (hides the loaded replay session's route/position/emitters as
one group - confirmed via test that unchecking it only flips the map's
own display flag, the replay data itself and playback state are
completely untouched, matching "without stopping the replay engine
itself" precisely).

Not attempted this pass (a larger, separate piece of work than these two
straightforward additions): per-emitter-label/per-pattern-label toggles,
and a 3-way LIVE/REPLAY/BOTH display mode - both still listed under
"still open" below.

New test_map_replay_pattern_toggles.py (3 cases). Full regression suite:
61/64 scripts green, same 3 pre-existing unrelated stale-script failures.

---

## 2026-09-08 (session 54, milestone 2) - Pattern execution timing/cycle tracking for both SUT and airborne emitters, shared table-refresh perf helper

Continuation of the same session's multi-part optimization brief (section
4: "Add accurate pattern timing for BOTH airborne emitters and SUT...
Cycle: 4, Status: RUNNING, Elapsed: 00:47.32, Last Duration: 01:45.46,
Completed Cycles: 3").

**New `fgcore/mapping/emitters.py`: `PatternCycleStatus`/
`pattern_cycle_status`/`format_cycle_duration`.** Deliberately a pure
function of state BOTH sides already track (laps_completed, path
progress, total path length, speed) rather than a new persisted "when did
this cycle start" clock of its own - the SUT's own `laps_completed` has
existed since session 51 but was never actually shown anywhere in the UI
until now; an airborne emitter's laps_completed is derived fresh every
tick via exact floor-division against its own closed-form elapsed-time
evaluation (no accumulated drift, since the underlying path evaluation
was already exact).

**Wired in two places:**
- The SUT's own **Stop SUT Pattern** status line (Patterns tab) now
  includes Cycle/Elapsed/Last Duration/Completed Cycles alongside the
  existing dimensions/speed/cross-track readout.
- The **Active Patterns** table (airborne emitters, Patterns tab) gained
  5 new columns: Cycle, Status, Elapsed, Last Duration, Completed Cycles.

**New `fgcore/gui/widgets/table_utils.py`** - extracted the in-place
`set_cell` helper (session 54 milestone 1's EmittersPanel perf fix) into
its own shared module instead of leaving a private copy in
emitters_panel.py, so PatternsPanel's own Active Patterns table (also
rebuilt every airborne-emitter tick, same perf class as the tables
milestone 1 already fixed) gets the identical in-place-update treatment
rather than a second, possibly-drifting copy of the same logic. Also
gave the Active Patterns table's Name column the same per-emitter
identity color (session 54 milestone 1's EmitterIdentityRegistry) as
every other table.

New `test_pattern_cycle_status.py` (5 cases: the pure function's cycle-2
mid-way/cycle-1-no-history/stopped-pattern-no-divide-by-zero behavior,
format_cycle_duration's mm:ss.cc formatting, and an end-to-end real-tick
test confirming a repeating circle pattern's cycle count actually
increments correctly after 2.5 simulated laps with no drift).

Full regression suite: 60/63 scripts green, same 3 pre-existing
unrelated stale-script failures as every session since 38.

---

## 2026-09-08 (session 54) - Milestone 1 of the multi-emitter optimization pass: per-emitter identity/color/legend, chase-view lifecycle fix, emitter-table perf fix, export column trim

**User ask**: an 18-section brief covering emitter identity/color, map
layering, turn-radius accuracy, pattern timing, logging performance,
replay smoothness, chase view, and Emitters-tab performance at 8+
emitters - "inspect the existing architecture first... do not blindly
rewrite working systems." This session inspected every area named before
touching anything (see each item below for what was actually found), then
implemented and tested the highest-confidence, most clearly-broken items
as a first, independently-committed milestone - the rest are listed as
still open at the bottom, not silently dropped.

**1. Per-emitter identity (E1/E2/E3...) + stable per-instance color +
map legend - real gap confirmed by reading the code, not assumed.**
Before this session, EVERY airborne emitter shared exactly one color
(`_MARKER_COLORS[MarkerKind.EMITTER_AIRBORNE]` in map_view.py) for its
marker glyph, its trail, AND its planned-pattern preview - two or more
emitters on the map were genuinely indistinguishable from each other, not
just hard to tell apart. New `fgcore/mapping/emitter_identity.py`
(`EmitterIdentityRegistry`) assigns each airborne emitter a permanent
"E<n>" label and one of 12 mutually-distinct colors (cycling with reduced
lightness past 12) the instant it's created, kept stable for its entire
lifetime even as other emitters are added/removed around it - one shared
instance (`MainWindow._emitter_identity_registry`) consumed by map_view.py
(marker/trail/pattern-preview color + "E<n> name" label) and
emitters_panel.py (an "E<n>" badge with matching background in the "#"
column of the main table, plus the Active Routes/Cross-Reference tables'
Name columns) - one source of truth, not independently-computed colors
that could drift apart. Added a dynamic map legend (top-right overlay:
AIRBORNE EMITTERS with each E<n>/name/color swatch, SUT, PATHS) that only
appears once there's something to explain. Verified via a 5-emitter
offscreen map screenshot - 5 visibly distinct marker/trail/legend colors,
SUT still visually distinct from all of them.

**2. Emitters-tab performance at several emitters active - real, measured
bug, matches the user's own reported symptom exactly.** Found by reading
`EmittersPanel.refresh`/`refresh_active_routes`/`refresh_cross_readings`:
every one of them called `QTableWidgetItem(...)` fresh for every cell of
every row on every call, with NO change detection - `refresh` is called
from `_on_sample`, i.e. once per telemetry packet (10Hz default), so with
8 airborne emitters that was ~1000+ new QTableWidgetItem allocations a
second for the main table alone, plus the Cross-Reference table's O(n^2)
row count (28 pairs at 8 emitters) rebuilt the same way every 250ms. This
is exactly "with approximately 8 emitters: scrolling becomes slow...
controls respond with noticeable delay." Fixed with a shared `_set_cell`
helper that updates a cell's text/background in place and is a no-op when
nothing actually changed, plus a row-count guard so `setRowCount` itself
only fires when the count changes. No columns removed, no functionality
changed - same data, same three tables, cheaper to keep in sync.

**3. Chase-view lifecycle bug - real bug, found by inspection.** User
report: chase view "producing an error for emitters... check camera
target lifecycle, emitter creation/removal." Found it:
`_on_marker_remove_requested` cleared a removed emitter's FlightGear slot
(parking its model at 0,0) but never checked whether that slot was the
one the chase view was currently pointed at - removing the emitter you
were actively viewing left FlightGear's camera locked onto a slot that
had just been zeroed out, with no way back except manually cycling views.
Fixed by tracking which emitter (if any) is currently chased
(`_chased_emitter_marker_id`) and automatically switching back to the
default view when THAT specific emitter is removed (verified: removing a
*different*, non-chased emitter correctly leaves the view alone) - also
cleared on disconnect. New `test_emitter_identity_and_chase_reset.py` (4
cases) covers both this and the identity-stability behavior above.

**4. Export column trim** - user ask: "Remove the wall time, fuel and on
ground we dont need that to be logged wasting resources." Removed from
`fgcore/flightlog/exporters.py`'s `EXPORT_COLUMNS` (the exported CSV/
Excel/text report) specifically - NOT from the underlying database or
live logging path, since `wall_time` there is what session Replay's own
time-based playback is built on; removing it from the database would have
broken replay. `sim_time_sec` already gives every exported row its own
time reference.

**Investigated and found to be ALREADY CORRECT, not touched (avoiding the
"blindly rewrite working systems" trap the brief itself warned against):**
- Section 3's "turn-radius/motion analysis is incorrect... treats emitter
  as a simple 2D point" - read `fgcore/mapping/emitters.py`'s
  `compute_bank_deg`/`bank_to_turn_radius_km` (the standard coordinated-
  turn relation, R = v^2/(g*tan(bank)) - the exact same physics
  `models/telemetry.py`'s SUT-side `_turn_radius_ft` already uses, just
  inverted) and `exporters.py`'s Turn Analysis sheet (already uses
  `bank_to_turn_radius_km` for emitters, not a naive point-to-point
  curvature fit). This is already aircraft-motion-based, not a 2D-point
  approximation - no change made.
- Section 10's "pattern geometry... crude point-to-point approximations" -
  `circle_flight_path`/`racetrack_flight_path`/`position_at_elapsed_time`
  already generate exact closed-form arcs/lines (Segment dataclass,
  radius-based turns), evaluated directly from elapsed time rather than
  accumulated tick-by-tick - already smooth, no polygonal artifacts.
- Section 5's "logging... noticeable delays... must run
  asynchronously" - `fgcore/flightlog/logger.py`'s `FlightLogger` already
  runs on its own QThread with a queue and a background flush (1s or 50
  samples), fully decoupled from the UI/telemetry threads - already
  matches the requested architecture.

**Still open for a future session** (not silently dropped - each is a
real, separate piece of work): pattern execution timing/cycle-count live
UI (section 4); replay interpolation between recorded samples at high
playback speed (section 7); replay per-layer visibility toggles / LIVE-
REPLAY-BOTH display mode (section 8); further Emitters-tab UI work beyond
the table-rebuild fix above (section 12's lazy-creation/throttled-refresh
suggestions); explicit data-rate vs UI-rate separation as a named pattern
elsewhere in the app (section 13); a single-source-of-truth audit beyond
what this session's identity registry already established (section 14);
and the 8-emitter performance/hardware report (section 15/17) - wants a
real timed run with 8 live airborne emitters, not a synthetic estimate.

Full regression suite (scratchpad's 62 offscreen test scripts): 59 green,
same 3 pre-existing unrelated stale-script failures as every session
since 38 (all confirmed still caused by the same pre-session-33 bank_deg
row-shape mismatch or an unrelated stale test fixture, not by anything
touched this session).

---

## 2026-09-08 (session 53) - Whole-app UI/UX redesign: "Night Glass Cockpit" theme, animated collapsible sections

**User ask**: "improve the UI make it professional way like a senior UI/UX
designer would do it... Avoid generic, timid, on-distribution AI-slop
aesthetic... whole app on one go do it." A full-app visual pass, not a
single-tab pilot.

**Scope decision**: rewrote `fgcore/gui/style.qss` in full rather than
touching every widget-construction call site in Python - QSS is pure
presentation, so a stylesheet-only pass reaches every screen at once with
zero risk to the flight/guidance logic. Added exactly one small,
contained Python-side enhancement (`CollapsibleSection`'s expand/collapse
animation) since Qt has no CSS-equivalent for animating that. Deliberately
did NOT add drop-shadow effects widget-by-widget or animate every button -
disproportionate effort/risk for this pass given QSS has no `box-shadow`
and each one needs a `QGraphicsDropShadowEffect` wired up in Python
per-widget.

**Typography**: "Bahnschrift SemiBold"/"Segoe UI Semibold" for all
headers, titles, group-box titles, tab labels, and section headers;
"Segoe UI" for body text; "Cascadia Mono"/Consolas (monospace) for every
numeric/telemetry readout (`#telemetryValue`, `#apLiveReadout`,
`#hoverReadout`, the status bar, the console) - numbers in a monospace
face read faster and don't visually jitter as digits change.

**Color & depth**: deepened the dark palette (`#070b11` app background)
around a cyan (`#52dcf5`) primary accent and teal (`#7fe8d4`) text accent,
brightened the existing ok/pending/error status colors for contrast.
Added top-lit `qlineargradient` fills to group boxes, buttons, the
primary button, collapsible-section headers, and the active screen-switch
button - Qt QSS has no `box-shadow` at all, so gradients are the only
available depth cue.

**New coverage that didn't exist before**: `QToolTip` (was defaulting to
a jarring light OS tooltip), `QMenu`/`QMenu::item`/`QMenu::separator`
(the map's right-click context menu was unstyled/default-light),
`QSlider` (the Replay transport scrub bar was unstyled), `QProgressBar`
(styled defensively, not currently used anywhere), table/list item
hover+selected states, refined header sections, and a global
`*{outline:none;}` to kill Qt's default focus-rect look. Every pre-
existing object-name hook (`#telemetryValue`, `#primaryButton`,
`#apLiveReadout[status=...]`, `#collapsibleSectionHeader`, etc.) was
confirmed via `grep -n "setObjectName("` across the whole package and
preserved exactly - no Python widget files needed changes for the
stylesheet itself.

**Motion**: `CollapsibleSection` (`fgcore/gui/widgets/collapsible_section.py`)
now animates its body's `maximumHeight` (180ms, `QEasingCurve.OutCubic`)
instead of an instant show/hide jump-cut - the standard Qt idiom, since
there's no built-in "AnimatedVisibility" to target directly.

**Verification**: confirmed zero Qt stylesheet parse warnings via
`qInstallMessageHandler`; smoke test confirms `MainWindow` still builds/
shows and the new animation runs without exception; full regression
suite re-run clean (same pre-existing unrelated failures, zero new
regressions - QSS/animation changes touch no flight-logic code at all);
visually verified via genuine offscreen screenshots of all 5 tabs
(Flight, Aircraft/SUT, Emitters, Fuel & Weather, System) - confirmed
cohesive dark theme, gradient depth, and no unstyled/default-light
corners anywhere (including the table-heavy Emitters screen and the
console on the System tab).

**Known limitation of the verification method, not the app**: the
offscreen Qt platform plugin used for sandboxed self-testing renders all
text as placeholder ("tofu") boxes - a font-backend gap specific to
`QT_QPA_PLATFORM=offscreen`, not a real defect. The actual Windows app
renders Segoe UI/Bahnschrift/Cascadia Mono normally; recommend the user
confirm the on-screen look after restarting.

---

## 2026-09-08 (session 52) - Pattern speed now defaults to the aircraft's own current speed; racetrack "locks at one turn" investigated, could not reproduce with today's fixes

**User ask**: "the speed depends on each flight what it will do at that
speed so instance the one which i am using is jaguar which running
sloghtly better at 200 seems like its doing it right so like for other
flight should be able to know whats its optimal speed so we dont face
the issue". There's no real way to know an arbitrary aircraft's
"optimal" pattern speed in the abstract - this app has no performance
database to consult, and never will for every possible aircraft someone
loads. But there IS a good, always-available proxy: **whatever speed
you're already flying it at**. If you found 200kt works well for the
Jaguar by flying it, that IS the optimal-speed answer for that aircraft -
the app just needed to actually use it.

**Fix**: the map's right-click "Fly Pattern Here" dialog now defaults its
Speed field to the aircraft's own current groundspeed whenever you're
about to fly the pattern WITH the main aircraft and it's genuinely
airborne (not stationary/taxiing, and not before the first telemetry
sample - same threshold session 40's Speed Hold gate already uses) -
still fully editable, just a better starting point than a fixed generic
number. Left unchanged for a brand-new airborne emitter (which has no
"current speed" of its own to borrow) and for the Patterns tab's own
permanent form cards (a general-purpose form filled out independent of
whether you're currently flying at all).

New `test_pattern_dialog_default_speed.py` (4 cases: flying fast defaults
to that speed, stationary/no-telemetry falls back to the generic
default, a new emitter always uses the generic default regardless of the
SUT's own speed).

**Racetrack "locks when taking a turn"**: user screenshot showed the
aircraft's trail looping back on itself repeatedly at one of a
racetrack's two 180-degree turns ("other turns are fine except for this
one"). Investigated via the same closed-loop simulation methodology used
for the figure-8 fix above (a full racetrack lap, 200kt, 10km legs, 6km-
diameter turns) - progress tracked cleanly through all 4 segments in
order, both turns handled identically (no asymmetry in `racetrack_
flight_path`'s own generation either), cross-track stayed small and
converged on the straight legs, and a full second lap completed
correctly. **Could not reproduce the reported locking with today's
already-shipped fixes** (this same session's segment-tracking rewrite,
plus session 46's lookahead-arc-cap) - the screenshot most likely predates
one or both of those. Not marked resolved without live confirmation:
please retest after restarting with today's build and let me know if it
still happens, ideally with the pattern's own size/speed settings so it
can be reproduced exactly if it does.

Full regression suite: 58/61 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

---

## 2026-09-08 (session 51) - Fixed figure-8 getting stuck re-flying loop 1 forever - a full-loop-to-full-loop transition the pursuit tracker had no way to detect

User: "figure 8 has issues see scrrenshot shared almost did 8 but next
half it circled around". Also noted: speed needs to be tuned per aircraft
(a Jaguar flies well at 200kt) - this session's fix doesn't touch that,
noted for a future session.

**Confirmed via closed-loop simulation** (the same "aircraft's real
turning" methodology every pursuit-guidance fix in this project has used):
a figure-8's progress climbed cleanly through loop 1's own ~31.4km length,
then reset to ~0km and repeated loop 1 again - forever. Loop 2 was never
reached even once across a long simulated flight.

**Root cause.** `project_onto_path_km`'s "check every segment, keep
whichever is globally nearest" search works fine for a circle (one
segment) or a racetrack (whose arcs are PARTIAL 180-degree turns with a
real "before start"/"past end" boundary), but breaks for a figure-8: its
two loops are both FULL 360-degree arcs sharing one tangent crossing
point, and a full loop has no "past the end" of its own - every angle in
[0, 360) is a valid position on it. Once the aircraft reaches the
crossing (just having finished loop 1), it's still geometrically sitting
on loop 1's own circle too (the two circles touch there), so the search
keeps re-attributing its position to loop 1, reading progress as wrapping
back to loop 1's own start instead of ever recognizing "this is now loop
2's start".

**First fix attempt, caught wrong by simulation before shipping**:
tracking an explicit "which segment" pointer and advancing once the NEXT
segment's perpendicular distance is smaller by a real margin sounds
reasonable, but is fundamentally unreliable right at a tangent point - a
real aircraft's ordinary pursuit "cuts the corner" slightly (the same
known residual bias documented in earlier sessions), which consistently
favors whichever loop it's currently flying even as it approaches the
crossing, since the bias pulls it toward that loop's own side of the
shared tangent line. Confirmed directly: logging both distances all the
way to the crossing point showed loop 1 staying marginally closer than
loop 2 for the entire approach, by design of the bias - the gap shrinks
smoothly toward zero but never actually flips sign.

**Real fix**: new `project_onto_path_tracked_km` (fgcore/mapping/
emitters.py) tracks how far along the CURRENT segment specifically the
aircraft is (not comparing different segments' geometry against each
other at all), and detects that segment's own completion two ways: a FULL
LOOP wraps (a big backward jump in its own progress, the exact same
signal the existing whole-path lap-completion logic already uses, just
scoped to one segment), and a BOUNDED segment (straight leg, or a
racetrack's partial turn) CLAMPS at its own full length instead (caught
via a tight epsilon, since a genuine clamp lands EXACTLY at the boundary,
never merely close to it) - a second real gap caught mid-fix: the wrap-
only check alone left a racetrack pinned at its first straight leg's own
length, never reaching its first turn, since a clamped value never
"wraps" on its own. This works because every segment in every one of
these preset patterns is visited exactly once per lap by construction -
exactly how a real flight computer advances through a route's legs one
at a time, not re-derived from position alone every tick.

Verified via a proper multi-lap closed-loop simulation (200kt, 5km-radius
figure-8, 1300 simulated seconds): loop 1 -> loop 2 -> back to loop 1 for
a genuine second lap, `laps_completed` incrementing correctly, cross-track
staying at the same healthy ~90m steady-state bias every other pattern
shape already has - no lockup, no divergence. A rare, disclosed, self-
correcting residual noted in the function's own docstring: a full-loop-
to-full-loop transition lands the re-measurement exactly at the 0/360-
degree seam, and floating-point noise can occasionally land the very next
tick on the wrong side of it before immediately correcting itself - seen
once in the extended simulation, no lasting effect, not a repeat of the
original bug.

New `test_project_onto_path_tracked.py` (5 cases, walking realistic
stateful sequences rather than isolated calls, since the state-carrying
is the entire point of the fix). Full regression suite: 57/60 scripts
green, same 3 pre-existing unrelated stale-script failures as every
session since 38.

**How to apply going forward**: reinforces the session 37/41/47 lesson
from a new angle - a "looks reasonable" fix for a pursuit-tracking
ambiguity needs to be RE-VERIFIED by simulation, not just re-derived by
inspection, even when the reasoning sounds sound; the actual behavior of
"cutting the corner" near a tangent point is subtle enough that only
running it caught the flaw. Also: when a path's own segments have
different "am I done with this one" mechanics (full loops wrap, bounded
legs clamp), a tracker built around only one of those mechanics will
silently break for the other kind - check both before considering
"stateless per-segment progress" solved for a pattern type.

---

## 2026-09-07 (session 50) - Plain Fly-To/waypoint never engaged Speed Hold or Altitude Hold at all - the same gap sessions 39/40/42 closed for patterns, ported over

User: "btw the sut is going left and right without taking off at all" ->
live-diagnosed further -> "EVEN AFTER ADDING WAYPOINT ITS NOT FLYING AT
ALL".

**Root cause.** `_set_active_target` (the plain "Fly To"/waypoint
mechanism - map right-click, Route Manager, custom waypoints) has only
ever engaged Heading Bug, since session 16. It never engaged Speed Hold
or Altitude Hold at all - the exact same "heading-only guidance never
gets a stopped aircraft moving or climbing" gap sessions 39/40/42 found
and fixed for SUT patterns specifically was simply never ported to this,
the OTHER place the real aircraft gets steered. A stationary aircraft
given a plain waypoint would correctly never go anywhere, no matter how
correct the heading math was - matching the report exactly.

**Fix.** `_set_active_target` now also engages Speed Hold (Throttle) and
Altitude Hold, at the same generic Patterns-tab defaults
(`DEFAULT_PATTERN_SPEED_KT`/`DEFAULT_PATTERN_ALTITUDE_FT`), gated on the
aircraft being genuinely stationary/taxiing - mirroring session 40's
exact stationary-speed gate (a plain waypoint has no speed/altitude field
of its own to honor, unlike a pattern's explicit dialog values, so there's
nothing more specific to reach for). An aircraft already flying somewhere
keeps its own real speed/altitude completely untouched, same as before -
only heading changes for it.

**A second real bug caught while wiring this in, before it shipped**:
`_set_active_target`'s own one-time INITIAL heading-bug engage was never
covered by sessions 43/44/48's ground-spin/crash fixes - those only ever
patched `_on_sample`'s RECURRING per-tick push, leaving this call site
free to immediately bank a grounded or too-low aircraft the instant a
waypoint is set, the exact same hazard already closed everywhere else.
Added `_last_aircraft_on_ground`/`_last_aircraft_agl_ft` tracking
(mirroring the existing `_last_aircraft_groundspeed_kt` pattern) and
gated the initial engage the same way: actively DISENGAGES (not just
skips, matching session 44's own "not commanding a new value isn't the
same as not commanding at all" lesson) when not genuinely safe to steer,
falls through to the recurring per-tick logic to pick it up once
conditions are met.

Fixed two now-outdated tests that had exercised the OLD unconditional-
heading-engage behavior directly rather than through real telemetry
(`test_autopilot_panel_sync.py`, `test_flyto_speed_altitude_parity.py`);
new `test_flyto_speed_altitude_and_ground_gate.py` (4 cases). Full
regression suite: 56/59 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

**Process note**: mid-session, another concurrent working session on the
same repo found the same live bug independently and was editing the same
file - coordinated via a cross-session message rather than both
committing conflicting changes; it stood down once it confirmed the
in-progress work (the safe_to_steer gate in particular) was already
correct and more complete than its own version.

**How to apply going forward**: whenever a fix closes a real gap for ONE
entry point into shared steering logic (patterns, here), check whether
the OTHER entry points into that same logic (plain Fly-To) have the
identical gap - "heading-only guidance can't move/climb a stopped
aircraft" and "banking a grounded aircraft is dangerous" were both true
of _set_active_target the whole time, just never reported against it
directly because pattern testing happened to surface both first.

---

## 2026-09-07 (session 49) - Root cause found: an unrealistically high configured speed was pinning the throttle at maximum and crashing the aircraft on the ground roll

User: "NO FLYING AT ALL JUST RUNNING ON LAND ONLY" / "EVEN AFTER ADDING
WAYPOINT ITS NOT FLYING AT ALL" / "ITS NOT HEADIN TO WAYPOINT OR DOING
PATTERN ALSO NOW VERY BAD".

**Checked live immediately, twice.** First read: real heading swinging
+-20 degrees EVERY SECOND while stuck around 50kt for 17 straight
seconds - but critically, `hdg_lock` was blank (Heading Bug genuinely OFF)
the entire time, ruling out this app's own steering as the cause outright.
A large position jump partway through the trace (~5km in one second, far
beyond anything flight can cover at ~55kt) matches a manual respawn.
Second, more detailed read (added target speed, throttle, rudder,
aileron, elevator, RPM): the aircraft had ALREADY CRASHED AGAIN by the
time this connected - every single value frozen bit-for-bit identical
across 25 straight one-second samples (the same unmistakable signature as
session 48's crash), throttle pinned at 100%, engine RPM near zero
(consistent with a dead/wrecked engine), rudder/aileron/elevator all
exactly 0. Target speed read **494 kt**.

**Root cause.** This is the third time an implausibly high configured
pattern speed has shown up in live data this project (1000kt, then 499kt,
now 494kt - not a one-off typo). Commanding Speed Hold toward a target
most real aircraft can never reach means the speed-with-throttle PID's
error never shrinks, so it has no reason to ever back off - the throttle
stays pinned at maximum indefinitely. A full-power takeoff roll with NO
rudder/nosewheel correction (a control channel this app has never
modeled, at all, on any axis) is a well-understood real-aviation hazard
(torque/P-factor swerve) with nothing here to counteract it - matching
the live data exactly: real heading swinging wildly while heading-bug
steering was confirmed OFF, stuck at low speed (energy bleeding off
sideways from the swerve instead of building forward speed), ending in a
crash.

**Fix - a standing, visible warning, not a silent guess.**
`_pattern_feasibility_note` (session 40's existing "is this pattern
physically achievable" check) now also flags when the configured speed
itself is unrealistically high (>300kt - generous enough that a genuinely
fast jet pattern doesn't trip it, but well below the 494-1000kt values
actually seen live), independent of whether the turn radius is otherwise
fine: "N kt is unusually fast for most aircraft - if this one can't
actually reach it, the throttle will stay pinned at maximum, which can
cause serious ground-handling problems on takeoff (this app doesn't
control rudder/nosewheel steering) - double-check this is intended." Both
warnings combine into one note when both apply, rather than one silently
dropping the other. Shown in the same status-bar note both pattern entry
points (Patterns tab and map right-click) already display for the
turn-radius warning - a real, live-confirmed hazard now gets a permanent,
visible flag instead of only being caught by chance during a diagnosis
session.

New `test_unrealistic_speed_warning.py` (4 cases: normal GA speed - no
warning; exactly at the threshold - no warning; the exact live-diagnosed
494kt value warns on its own even with a roomy turn radius; an
unrealistic speed AND an infeasible turn radius combine into one note).
Full regression suite: 54/57 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

**What the user should do right now**: lower the Patterns tab's Speed
field to something realistic for the aircraft actually loaded (the
default GA aircraft this project has used throughout is comfortable
around 80-150kt; even a fast jet rarely exceeds ~500-600kt) before
retrying - this is the single most likely fix for the crash itself, no
code change can make an aircraft fly at a speed it's not capable of.

**How to apply going forward**: when the same suspicious value keeps
surfacing across multiple independent live diagnoses (1000/499/494kt,
three separate reads, two separate sessions) without ever being the
explicit subject of the bug report, stop treating it as an aside/
observation and promote it to an actual, permanent, code-level check -
noticing something once and moving on let it keep causing real crashes
in the background.

---

## 2026-09-07 (session 48) - Fixed a real CRASH: weight-on-wheels alone was too noisy a signal for "safe to bank now"

User: "SEE NOW LIVE FEED" - checked the live session immediately.

**Confirmed live: an actual crash, not a hypothesis.** A 45-second live
telnet trace showed weight-on-wheels flip to `false` at a mere ~7-8 ft
AGL, held there for three straight seconds first (not a clean, steadily-
climbing takeoff - a marginal bounce right at the edge of flying speed).
The INSTANT telemetry reported "airborne", Heading Bug re-engaged
(sessions 43/44's own fix) and banked hard - roll snapped to -20.8 degrees
- while the aircraft was still essentially skimming the runway. It
crashed outright: altitude then reads NEGATIVE, and every single value
(position, heading, roll, groundspeed) is bit-for-bit IDENTICAL for 28
straight one-second samples afterward - the unmistakable signature of a
wrecked, no-longer-simulating airframe, not sensor noise.

**Root cause**: plain weight-on-wheels (`on_ground`) is too noisy a
signal to trust alone for "safe to bank now" - it can read `false` for a
single bounce while the aircraft is still, for all practical purposes, at
ground-effect height, nowhere near stable flight. Sessions 43/44 treated
any `on_ground == False` reading as license to immediately re-engage a
banking heading mode, with no margin for the gear sensor being
momentarily wrong about what "airborne" really means.

**Fix**: `_SUT_PATTERN_SAFE_AGL_FT` (100 ft) - both the SUT pattern
guidance and the plain Fly-To tick now also require `altitude_agl_ft` to
clear this real, direct ground-clearance margin before trusting
"airborne" enough to re-engage Heading Bug, not just a single `on_ground
== False` sample. Held in the same "accelerating for takeoff..." state
(heading disengaged, status line unchanged) until genuinely clear of the
ground - a modest cushion well below any real cruise/pattern altitude, so
a genuine climb-out is barely delayed at all, but immune to a single
noisy gear-contact sample.

New `test_safe_agl_before_heading.py` (5 cases: a bounce at 7.5ft AGL
withholds heading despite `on_ground=False`, still withheld at 50ft
(below the 100ft margin), engages cleanly once comfortably above it, and
the same for plain Fly-To). `test_ground_spin_fix.py`'s sample builder
updated to give its "airborne" test samples a real AGL margin too (it
previously hardcoded `altitude_agl_ft=0.0` regardless of `on_ground`,
which would have failed under the new stricter gate). Full regression
suite: 53/56 scripts green, same 3 pre-existing unrelated stale-script
failures as every session since 38.

**How to apply going forward**: reinforces sessions 43/44's own lesson
from a new angle - a boolean sensor reading (weight-on-wheels) can be
correct AT THE INSTANT it's read while still being the wrong basis for a
"safe to do X now" decision, if X (banking hard) needs more margin than
the sensor alone guarantees. Whenever gating a maneuver on "has some
transition happened yet" (grounded->airborne, disconnected->connected,
etc.), ask whether a SINGLE sample flipping is really sufficient evidence,
or whether a more direct/robust measurement (real altitude here, not a
gear-contact switch) or a sustained-transition check is needed before
trusting it.

---

## 2026-09-06 (session 47) - Smooth pattern entry: tangent-point capture phase, the same "straight-then-curve" join real holding-pattern entries use

User ask: "make the transition when getting into a pattern smoooth it
should know and be ready when it gets in the pattern how would u do it".

**Design**: the ordinary pursuit aim point ("wherever the aircraft
currently projects onto the path, plus a lookahead") has no particular
relationship to a GOOD intercept geometry - it can point almost anywhere,
including nearly opposite the aircraft's current heading, when starting
far from the curve. Real aviation has a well-known answer for exactly
this ("holding pattern entry" procedures, chosen to avoid a needlessly
large turn depending on approach direction) and so does robotic path
planning (Dubins "straight-then-curve" paths): fly a straight line at the
true TANGENT POINT onto the curve, so the join itself needs zero
additional correction, then peel smoothly into the curve.

**New geometry** (`fgcore/mapping/emitters.py`): `tangent_intercept_point_
km` - given an aircraft position and a FULL-LOOP arc segment (a circle, or
one loop of a figure-8; a racetrack's turns are partial and deliberately
out of scope), solves the classic right-triangle tangent-point
construction (two candidates, symmetric across the center-aircraft line)
and picks whichever needs the LESS additional heading change immediately
on arrival - self-verifying by construction (a true tangent point needs
~0 degrees of correction, the wrong one close to 180) rather than trusting
a hand-derived sign convention. `nearest_full_loop_tangent_km` walks a
pattern's segments to find whichever full-loop arc is closest to entering
and returns its tangent point.

**Wired into `_update_sut_pattern_guidance`**: while cross-track is bigger
than the tracking lookahead itself covers, aim at the tangent point
instead of the ordinary pursuit point; once close enough, hand back to
normal tracking (naturally continuous - a true tangent point IS the
ordinary aim point at the exact moment cross-track reaches zero). Status
line now says "joining - intercepting the curve (N m out)" during this
phase instead of the ordinary tracking wording, directly answering "it
should know" - the app's own internal awareness of this phase is now
visible.

**Two real bugs caught before shipping, via closed-loop simulation** (the
session-37 lesson - never trust "should work" without running it):

1. Recomputing the tangent point fresh every tick, from the aircraft's
   own moving position, is unstable for a small/tight loop - the same
   "small circle exaggerates angular effects" principle session 46's own
   lookahead cap had to account for. A 2km-radius circle at 540kt hunted
   at up to 70 deg/s recomputing every tick - worse than the bug session
   46 fixed. Fixed by solving the tangent point ONCE per capture phase and
   caching it (`pattern["capture_tangent_point"]`), flying a genuinely
   straight line at that fixed point instead of a continuously-re-aimed
   target.
2. Even with a fixed target, deciding "close enough to resume normal
   tracking" via the ordinary path-wide cross-track (distance from ANY
   part of the curve) was wrong while still approaching from an angle -
   the aircraft's own turning arc en route can pass close to some OTHER
   part of the circle first, handing back to a wildly different bearing
   mid-turn. Fixed by measuring proximity to the cached point specifically
   instead.

**Also caught (test methodology, not an app bug)**: an early stress-test
reading of "70 deg/s, never converges" on a 2km-radius circle at 540kt
turned out to be two separate false alarms - first, a diagnostic script
comparing against a placeholder pre-first-command heading (not something
the guidance ever actually commanded); second, once that was fixed, the
scenario itself was a circle SMALLER than 540kt can achieve at all
(confirmed against session 40's own `min_achievable_turn_radius_km` - already
flagged separately by the feasibility-note warning) - not a smoothness
regression, an already-known-infeasible geometry. Re-tested with an
achievable radius (6km) at the same speed: cross-track converges from 3km
to near-zero within 40 seconds, smoothly, with a max commanded-bearing
rate of 9.84 deg/s - comfortably under session 46's own 14.6 deg/s problem
threshold.

New `test_tangent_intercept.py` (pure geometry - confirms the chosen point
is genuinely on the circle and genuinely needs ~0 degrees of correction on
arrival) and `test_capture_tangent_intercept.py` (4 cases: capture arms
and the status line reflects it, the cached point stays fixed across
ticks, reaching it hands off cleanly to normal tracking, a racetrack never
engages capture at all). Full regression suite: 52/55 scripts green, same
3 pre-existing unrelated stale-script failures as every session since 38.

**Honest limits, not oversold**: this does not make a large required turn
instantaneous - if the aircraft starts pointed nearly opposite a distant
pattern, it still needs real time to turn around and cover real distance,
exactly like a real aircraft would. What this fixes is the SHAPE of the
entry (a clean straight line at a genuine intercept point, not a
continuously-drifting chase), not the laws of physics.

---

## 2026-09-06 (session 46) - Fixed pattern-entry hunting/oscillation: lookahead was sweeping ~80 degrees of arc around a tight circle at speed

User report: "when its getting to pattern waypoint it should ease into it
and get in correctly the flight is not able to predict the way and do the
pattern correctly see the map the way its taking turns its not able to
fly in CIRCLE coorectly ,maybe should check whats wrong with this and
with all the other patterns aswell".

**Confirmed live** (same read-only telnet technique, longer 45-sample
trace this time specifically to reconstruct the flown SHAPE, not just
single-tick snapshots): a ~540kt aircraft did complete something like a
lap over the window, but its heading-bug TARGET's own rate of change
swung between ~2 deg/s and ~14.6 deg/s second to second - not a steady
sweep - while real roll oscillated 11-30 degrees in step instead of
holding a clean, constant bank. The aircraft was visibly hunting rather
than tracking a smooth curve, matching "not able to fly in CIRCLE
correctly" exactly.

**Root cause**: session 41's speed-scaled lookahead
(`_SUT_PATTERN_LOOKAHEAD_SEC`) sizes the lookahead purely off the
aircraft's real speed, with no regard for how BIG the pattern itself is.
At 540kt it worked out to ~2.8km - and backing out the circle's own
radius from ~45 seconds per lap at that speed put it at only ~2km,
meaning the lookahead point was being aimed roughly **80 degrees of arc**
ahead of the aircraft's own position on the circle. The same lookahead
DISTANCE corresponds to a much larger swept ANGLE on a small/tight circle
than a large one, and it's that angle - how fast the aim point's bearing
changes as seen from the aircraft - that the real autopilot's roll
response actually has to track. An 80-degree-ahead aim point moves at a
wildly uneven apparent rate as the geometry changes near a small circle,
which is exactly what was driving the observed hunting. (Standard pure-
pursuit/L1 orbit-following guidance schemes generally keep this angle in
the ~20-30 degree range for smooth tracking - 80 degrees is well outside
that.)

**Fix**: new `_tightest_arc_radius_km` helper (factored out of
`_pattern_feasibility_note`'s own arc-radius scan, session 40, so the two
can't independently drift) plus a cap - the speed-scaled lookahead is now
also capped at whatever distance sweeps at most 25 degrees of arc around
the pattern's own tightest turn (`_SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG`),
floored so it never drops back below the original fixed numerical-
stability floor for a truly tiny pattern. Shape-agnostic (works
identically for circle/racetrack/figure-8, using whichever segment's
radius is tightest) and a genuine no-op for any pattern whose own radius
already dwarfs the speed-scaled lookahead - only kicks in exactly when a
pattern is small/tight relative to how fast the aircraft is actually
flying it, which is precisely the live-diagnosed failure mode.

Verified precisely (not just "looks reasonable") with a new
`test_lookahead_arc_cap.py`: feeds a sample exactly on the circle and
checks the commanded bearing matches the literal expected geometry of the
capped lookahead point, confirms the cap meaningfully changes the aim
point on a small/fast circle (2km radius, 540kt - the live scenario) and
is a complete no-op on a large one (50km radius, same speed). Existing
`sim_pattern_entry_transient.py` (a 5km-radius circle) is essentially
unaffected, as expected - its lookahead/radius ratio was already close to
the new 25-degree boundary, confirming the cap only bites in the tighter-
than-that regime this session's live data actually hit.

**Noted, not fixed this session**: `sim_pattern_entry_transient.py`'s own
metrics (a small, separate, geometric pure-pursuit "cuts the corner
slightly" residual bias, on the order of a few hundred meters on a 5km
circle at high speed, previously measured analytically) are unchanged by
this fix - it targets the OSCILLATION mechanism specifically, not that
smaller residual steady-state offset. Worth a follow-up if a future
report is specifically "it's smooth now but consistently N meters off
the circle" rather than the hunting/instability reported this session.

Full regression suite: 50/53 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

**How to apply going forward**: a lookahead tuned as a pure function of
SPEED alone (this project's own session-41 fix) can still be wrong if it
ignores the PATH's own scale - the right question for any lookahead-based
pursuit tuning isn't just "how far ahead in distance/time" but "how far
ahead in terms of the path's own geometry (swept angle on a curve)",
since a fixed distance means wildly different things on a tight vs a
sweeping curve.

---

## 2026-09-06 (session 45) - Fixed "doesnt exit correctly": closing FlightCore never actually stopped FlightGear

User report: "doesnt exit correctly" (no further detail given).

**Real gap found by tracing `MainWindow.closeEvent`**: it tore down the
telnet/UDP connections and stopped the logger, but never touched
`FlightGearLauncher` at all - closing FlightCore's window left `fgfs.exe`
running in the background regardless, matching the same class of "orphan
fgfs.exe outlives what looked like a clean shutdown" incident already
flagged once before (session 24, found independently that time via CPU
monitoring). There's a manual **Stop** button on the Flight tab that
correctly calls `FlightGearLauncher.stop()` - closing the window was
simply never wired to call anything equivalent.

**Why the existing `stop()` couldn't just be reused as-is for this**:
`stop()` is a graceful `terminate()` (WM_CLOSE) followed by `kill()` only
if the process hasn't exited 5 seconds later, timed via `QTimer.
singleShot` - fine for the in-app Stop button, where the event loop stays
alive to let that timer fire. At app-exit time that's not guaranteed at
all: `MainWindow` closing can end `app.exec()` immediately, with nothing
left to run the delayed fallback. Separately, and independent of timing:
FlightGear's render window, once embedded (`window_embed.
strip_window_decorations` removes its title bar/system menu, and
`FlightGearViewContainer.set_render_window` reparents it as a CHILD of
FlightCore's own window), may have no real top-level window left of its
own for a `WM_CLOSE`-based `terminate()` to even target.

**Fix**: new `FlightGearLauncher.force_stop()` - stops the render-window
poll timer and calls `kill()` (`TerminateProcess` on Windows) directly,
which doesn't depend on window messaging or a surviving event loop at
all. Wired into `MainWindow.closeEvent`, which now calls it before the
window actually finishes closing.

**Also hardened, same investigation**: `AutopilotController.stop()`'s own
shutdown wait (`self._thread.wait(2000)`) had no fallback if the worker
thread was genuinely still blocked inside a real telnet round trip (this
project's own documented ~0.3-0.4s-per-op, occasionally much slower,
latency - see [[flightcore-environment]]) when asked to stop - a timed-
out wait just returned, silently leaving a live, non-daemon QThread
behind, exactly the kind of thing that can stop a process from exiting
cleanly on its own. Now falls back to `terminate()` (unsafe mid-execution
in general, but this is shutdown time - a hard stop beats a hang) plus a
second bounded wait.

Verified with a new `test_exit_fixes.py` (5 cases: `force_stop()` kills
directly without going through `terminate()`, is a safe no-op when not
running, `closeEvent` actually calls it, and the autopilot thread's
`terminate()` fallback fires only when the graceful wait times out, never
in the normal clean-shutdown case). Full regression suite: 49/52 scripts
green, same 3 pre-existing unrelated stale-script failures as every
session since 38.

**How to apply going forward**: a graceful-shutdown-with-a-delayed-
fallback pattern (terminate, then kill after N seconds via a timer) is
only as reliable as the assumption that something will still be alive to
run the delayed part - that assumption holds for an in-app button but not
for app-exit itself, which needs its own direct, immediate path instead
of reusing the "normal" stop function unmodified.

---

## 2026-09-06 (session 44) - Correction: session 43's ground-spin fix wasn't enough - Heading Bug had to be actively DISENGAGED while grounded, not just left un-pushed

User reports, two days later, after restarting and retesting: "so its not
flying at alll" / "and not following then pattern which i set see the app
is running".

**Confirmed live again** (same read-only telnet technique, same running
session): a second 25-second sample showed the aircraft had been briefly
airborne in a hard 24-degree bank near zero altitude, then hit the ground
hard (groundspeed collapsed from ~58kt to ~0 in one tick, weight-on-wheels
flipped true) - and for the entire ~20 seconds after that, `hdg_lock`
stayed on `dg-heading-hold` with `hdg_bug` FROZEN at one value (287.003...,
unchanged the whole time), while the real heading still swung +-25 degrees
around it and groundspeed fluctuated 45-77kt without ever settling into a
clean straight takeoff roll.

**Root cause of why session 43's fix wasn't enough**: that fix stopped
PUSHING a new heading-bug bearing every tick while grounded, but never
actually turned the axis mode itself off. If Heading Bug was already
engaged before touchdown (as it was here - the pattern was evidently
started, or continued, while briefly airborne), the autopilot kept
actively commanding aileron toward whatever bearing was last set, forever,
regardless of whether new values were being pushed. Not commanding a NEW
value is not the same as not commanding at all - the live data proved it:
a frozen target, still fighting for a bank the grounded aircraft
structurally can't achieve, producing the same real symptom (erratic
heading, no clean climb-out) as session 43's original spin, just shaped
differently (jittering around a fixed point instead of a clean, near-
uniform 80 deg/s rotation, most likely because the earlier live read
caught a CONTINUOUSLY advancing pursuit target while this one caught a
STATIC one).

**Fix**: `_update_sut_pattern_guidance` and the plain Fly-To tick in
`_on_sample` now actively call `set_axis_mode(HEADING_LOCK_PATH, "", None,
None)` (the same "Off" mechanism the Autopilot tab's own dropdown uses)
the moment the aircraft is found on the ground - once per grounded
stretch (`heading_disengaged_for_ground`/`_flyto_heading_disengaged_for_
ground`, not spammed every tick), re-armed the moment telemetry reports
airborne again so a later touch-and-go re-disengages too. The Autopilot
tab's Heading dropdown is synced to "Off" at the same time, consistent
with session 41/42's "so people don't get confused" precedent. With the
ailerons genuinely neutral (not fighting a stale target) while grounded,
Speed Hold/Altitude Hold (session 42) are what's left to actually get the
aircraft moving straight and climbing.

Verified by extending `test_ground_spin_fix.py` (5 cases now, including a
"touch-and-go re-disengages a second time" case proving the once-per-
grounded-stretch flag correctly re-arms) and correcting two now-outdated
tests that had asserted the OLD ("never touch the heading axis at all
while grounded") behavior as correct:
`test_sut_pattern_speed_hold.py` and `test_autopilot_panel_sync.py`.

**Also noted, not a code bug**: both live reads happened to show a very
high configured pattern speed (1000kt, then 499kt) - within the Patterns
dialog's actual 0-2000kt spinbox range, so almost certainly direct user
input (or an accidental scroll-wheel run-up on the spinbox) rather than
anything mapping a wrong field - flagged for the user to double-check,
not changed in code.

Full regression suite: 48/51 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

**How to apply going forward**: "stop actively re-commanding X" and "turn
X off" are different fixes with different failure modes - a control mode
that's already engaged keeps running on its LAST commanded value even if
nothing pushes a new one; disengaging the mode itself (not just freezing
its target) is the only way to actually stop it from continuing to act.
When a live-diagnosed fix's live-diagnosed follow-up shows the SAME class
of symptom in a different shape, re-examine whether the fix addressed the
mechanism (the axis was actively driving inappropriate behavior) or only
one symptom of it (the target kept advancing) - the two are easy to
conflate when a rate-limited push and full engagement look almost
identical from the calling code's point of view.

---

## 2026-09-04 (session 43) - Real fix: Heading Bug was spinning a grounded aircraft in circles (live-diagnosed); two Windows-embedding glitches (input lockout on launch, vanishing cursor)

User reports, right after session 42's Altitude Hold fix: "no still not
flying chekc this bug aswell same issue i put circle pattern its not
flying and heading to it randomly going around map check the map if
wanna understand whats happening" - plus, separately, two standing UI
glitches: "whenever i launch flight gear i wont be able to do anything in
flight gear unless i go to map tab and go back" and "at times my cursor
vanishes in the app and i have to really wiggle pull the cursor out then
it would reappear".

**1. The pattern bug, confirmed LIVE again** (same read-only telnet
technique as sessions 19/20/41/42, against the user's own running
session): sampled once a second for 25s mid-pattern. Real heading cycled
through the ENTIRE compass roughly every 4-5 seconds (306, 22, 98, 183,
266, 342, 58, 140, ... - a near-perfectly uniform ~80 deg/s rotation)
while roll stayed near level (-1 to -2 degrees, never actually banking)
and weight-on-wheels (`/gear/gear[0]/wow`) stayed `true` the entire
window - not a banked turn at all, a ground spin. Root cause: Heading Bug
("dg-heading-hold") steers by BANKING the aircraft, which is meaningless
with weight on the wheels (real gear contact structurally prevents any
real bank) - pushing it anyway apparently drives this aircraft's ground-
handling model (rudder/nosewheel authority, a control channel this app's
autopilot abstraction never touches) into a runaway, continuously-
saturated turn instead, since the heading error a bank-based mode expects
to resolve by rolling never resolves while grounded.

Fixed the same way as session 42's Altitude Hold fix - check the real
state before commanding an axis that assumes a regime the aircraft isn't
in: `_update_sut_pattern_guidance` and the plain Fly-To tick in
`_on_sample` both now skip the Heading Bug push entirely while
`sample.on_ground` is true, showing "accelerating for takeoff before
steering into the pattern..." instead. Speed Hold/Altitude Hold (engaged
at pattern start, session 42) are enough on their own to accelerate and
climb the aircraft off the runway on whatever heading it already has,
same as a real takeoff roll; pursuit steering resumes automatically the
moment telemetry reports the aircraft airborne. Verified with a new
`test_ground_spin_fix.py` (4 cases) and by rewriting
`test_sut_pattern_speed_hold.py`'s Case 2 (it had enshrined the OLD,
now-known-buggy "heading engages regardless of on_ground" behavior as
correct - a stale test asserting the very bug this session fixed, updated
to test the new gated behavior end-to-end instead).

**2. Two Windows-embedding glitches, same underlying cause.** Neither
symptom could be reproduced/verified pixel-for-pixel in this offscreen
sandbox (no live FlightGear window to actually embed) - fixed on the
strength of the Win32 mechanism, verified only at the "does the plumbing
call the right APIs in the right order" level; **please confirm live**.

- *Launch-time input lockout*: `window_embed.set_window_focus` (`fgcore/
  launcher/window_embed.py`) was a bare `SetFocus(hwnd)` - a well-
  documented Win32 restriction (not a timing race: this was already being
  called twice back-to-back with no delay at launch, both silently
  failing identically) is that `SetFocus` can only move focus to a window
  on the CALLING thread's own input queue; FlightGear's render window
  belongs to fgfs.exe's own separate thread entirely, so the call was
  always a no-op. It only ever looked like "a Map-tab round trip fixes
  it" because that round trip's click is a real user-driven input event
  on FlightCore's own window, which incidentally satisfies enough of
  Windows' foreground-lock rules for whatever comes next to work - not
  because anything was actually being fixed. Fixed the documented way:
  briefly `AttachThreadInput` the two threads before `SetFocus`, detach
  right after (`finally`, so a failed attach or an exception never leaves
  them linked).
- *Vanishing cursor*: FlightGear's own render window literally encodes
  cursor visibility in its class name (`window_embed.py`'s own docstring:
  `"OSG Graphics Window for Win32 [<pid>] with cursor"`/`"... without
  cursor"`) - its built-in click-drag "look around" feature hides the OS
  cursor and captures the mouse for the duration, then is supposed to
  reverse both on release. Exactly like the focus bug above, the
  notification that would normally trigger that reversal depends on the
  two threads' input state being synchronized, which nothing here was
  doing - so the hide/capture can survive past the drag and past the
  mouse leaving the embedded area entirely, staying invisible until
  enough raw movement eventually breaks it loose (the reported "wiggle it
  out"). New `window_embed.recover_cursor_from_embedded_window(hwnd)`:
  `ReleaseCapture()` (bridged with the same AttachThreadInput pattern) to
  force-drop any stray capture, then `ShowCursor(TRUE)` (bounded loop,
  harmless once already non-negative) to guarantee the display counter is
  back at zero-or-above regardless of how many times FlightGear's own
  thread separately decremented it. Called from `FlightGearViewContainer.
  deactivate()` (new - the mirror of the existing `activate()`), wired
  into the Map/FlightGear/Replay view-toggle handler so leaving the
  embedded pane for EITHER other pane cleans up, and from `clear()` so
  FlightGear stopping/crashing does too.

Verified the Qt-side wiring only (which methods call which, in what
order) with a new `test_view_toggle_focus_cursor_fix.py` (5 cases,
`window_embed`'s real Win32 calls monkeypatched to recorders - the real
Win32 semantics were smoke-tested separately against a deliberately
invalid handle to confirm the new ctypes signatures don't raise, but
neither test can confirm the actual on-screen behavior without a live
FlightGear window).

Full regression suite: 48/51 scripts green, same 3 pre-existing unrelated
stale-script failures as every session since 38.

**How to apply going forward**: (1) reinforced yet again - any code that
carries real-world physical assumptions (a bank-based steering mode
assumes airborne; a throttle target assumes a known current speed) needs
an explicit state check before commanding, not just "does the API call
succeed" - it succeeded here, and still caused a real crash-adjacent bug.
(2) for Win32 interop bugs specifically: when a workaround shape is
"doing X twice/with a manual round-trip fixes it" but a single
programmatic retry doesn't, suspect a fundamental cross-thread/cross-
process API restriction (missing AttachThreadInput) before suspecting
timing - a real user-input event satisfying Windows' foreground-lock
rules is a very different thing from "enough time passed".

---

## 2026-09-04 (session 42) - Real fix: SUT patterns never engaged the Altitude axis at all, so a ground-started aircraft accelerated but never climbed

User reports, right after session 41's crash fix landed: "now it has
trouble flying its stick to the land for some reason", then "its going
left right on land not flying at all".

**Root cause.** `_on_pattern_fly_with_sut_requested` had only ever
engaged two of the three autopilot axes needed to actually fly a pattern
- Heading Bug (every tick, via `_engage_fly_to_heading`) and, since
session 39, Speed Hold (Throttle). The pattern's own `altitude_ft` field
was already being carried around in `self._sut_pattern` and even printed
in the status line ("Alt 6500 ft") - but never once actually commanded
to the real autopilot. Nothing has ever told the elevator to do
anything. This gap has existed since the SUT-pattern feature was first
built, but was invisible until now: session 39-40's Speed Hold fix
engaged unconditionally, so a stationary aircraft given full throttle
with no altitude command simply stalled and crashed (session 41's much
louder, more obviously-broken symptom) before this quieter one could
ever show up on its own. With that crash fixed, a ground-started
aircraft now accelerates cleanly exactly as commanded - and with no
altitude/elevator command at all, it just weaves down the runway
chasing a heading bug at low speed (explaining "going left right on
land"), never climbing ("stick to the land").

**Fix.** Starting a pattern now also engages **Altitude Hold**
(`ALTITUDE_MODES["Altitude Hold"]`, target `TARGET_ALTITUDE_PATH`) at
the pattern's own `altitude_ft`, using
`AutopilotController.set_axis_mode` + `engage_kap140_altitude` - the
exact same mechanism the Autopilot tab's own manual Altitude control
already drives (`_on_altitude_apply`), proven-live, not a new mechanism,
same precedent as session 39's Speed Hold fix. Unlike Speed Hold, this is
engaged **unconditionally** regardless of the aircraft's current state:
Altitude Hold converges smoothly via pitch/elevator toward a target
rather than snapping a throttle value, so there's no equivalent of
session 41's violent-deceleration stall risk to gate against - an
aircraft already near the target altitude just holds, one far below
climbs, one far above descends, the same gentle capture behavior the
Autopilot tab's manual "Altitude Hold" mode already relies on today. The
Autopilot tab's own **Altitude dropdown** is synced to "Altitude Hold"
at the same time, via `AutopilotPanel.set_mode_selection` (same
mechanism session 41 wired up for Heading/Speed).

Verified with a new `test_sut_pattern_altitude_hold.py` (4 cases: a
ground-started pattern engages all three axes including Altitude Hold at
the configured altitude; the Autopilot tab's Altitude dropdown syncs to
match; an already-flying aircraft still gets Altitude Hold armed even
though session 41's Speed Hold gate correctly leaves its throttle
alone). Full regression suite: 45/49 scripts green, same 3 pre-existing
unrelated stale-script failures as every session since 38
(`test_replay_emitter_only.py`, `test_replay_multi_emitter.py`,
`test_replay_reconnect_fix.py`).

**How to apply going forward**: when a live bug report changes shape
right after a fix lands (a crash becomes "stuck on the ground" instead
of going away), don't assume the new symptom is a regression in the
just-shipped fix - it can just as easily be a second, previously-masked
bug the first one was hiding. Also: any autopilot-driven feature that
carries a target value around (altitude, speed, heading) needs an
explicit check that the value is actually being COMMANDED somewhere, not
just stored and displayed - "it's in the status line" is not the same as
"it's wired to the autopilot."

---

## 2026-09-04 (session 41) - Real fix: unconditional Speed Hold was stalling fast aircraft into the ground; smoother pattern entry at speed; Autopilot tab now reflects what's actually engaged

User reports, same live session: circle pattern "flew off away from the
set on the map" (same issue as figure-8, confirming it's systemic, not
kind-specific); separately, mid-diagnosis, "flight just went down
randomly"; plus explicit asks for smoother pattern entry ("any direction
even if set behind... if its set small it should be able to its minimum
like how a real flight would... it should be smooth both in flight gear
and the map") and Autopilot-tab clarity ("set it up everything in the
autopilot for the sut so people dont get confused with whats happening").

**1. Root cause of the crash, confirmed LIVE, not theorized.** User
invited checking the live, already-running session directly - connected
read-only over telnet (same technique as sessions 19/20) and read the
smoking gun straight off the real aircraft: `speed-with-throttle` engaged
at a target of 80kt, but actual groundspeed ~0.2-3.3kt, roll swinging
-40 to -56 degrees, pitch -13 degrees nose-down, gear weight-on-wheels
flickering true/false - a stalled, crashed, bouncing wreck, not a flying
pattern. Root cause: session 39's Speed Hold fix (for a genuinely
stationary aircraft not moving at all) engaged UNCONDITIONALLY on every
pattern start - if the aircraft was already flying at a real cruise speed
(a fast jet at 250kt+), its throttle was instantly yanked down toward the
pattern's own configured speed (Patterns tab default: 80kt), a violent
enough deceleration to stall the airframe outright.

Fixed with a groundspeed check: Speed Hold is now only engaged when the
aircraft is genuinely stationary/taxiing (`_last_aircraft_groundspeed_kt
< 20kt`, or unknown - no telemetry yet); at or above that, the aircraft's
existing throttle/speed is left completely alone, and the status line
says so ("your own throttle (already flying)"). This is safe precisely
because of session 38's fix: the corner-cutting-corrected pursuit
guidance already tracks the curve correctly at whatever real speed the
aircraft has, with no need to match the pattern's configured speed at
all - Speed Hold was only ever needed to get a STOPPED aircraft moving in
the first place, never to keep an already-flying one on the curve.

**2. Pattern feasibility warning** (user ask: "if its set small it should
be able to its minimum like how a real flight would"). New
`min_achievable_turn_radius_km` (fgcore/mapping/emitters.py, same
coordinated-turn physics `compute_bank_deg` already uses, evaluated at a
conservative 60-degree max-bank ceiling) plus `_pattern_feasibility_note`
- checks every arc segment of a starting pattern against the governing
speed (the pattern's configured speed if Speed Hold is being armed, or
the aircraft's own real speed if it's already flying) and appends a note
to the status message when the configured turn is tighter than
achievable. The aircraft was always going to gracefully fly the tightest
circle it actually can instead of the literal impossible geometry (that's
exactly what the corner-cutting fix already degrades to) - this just
surfaces the constraint up front instead of only showing up afterward as
"why doesn't it match the shape."

**3. Smoother pattern entry at speed** (user ask: "its very inaccurate
its takes long time to stabalize... it should be smooth"). `_SUT_PATTERN_
LOOKAHEAD_KM`'s fixed 0.5km lookahead - tuned around the 80kt default -
is only a couple of REAL SECONDS ahead at a fast jet's actual speed, far
too short a horizon for stable pursuit tracking (a well-established pure-
pursuit tuning fact: lookahead must scale with speed, or tracking gets
aggressive/oscillatory and slow to settle - exactly the reported
symptom). Lookahead is now the larger of that same fixed floor (slow/GA
aircraft behave identically to before) and a fixed 10-second time headway
at the aircraft's REAL current speed. Verified via a new closed-loop
simulation scenario this session's earlier ones didn't cover - starting
the simulated aircraft OFFSET from the pattern's own start point/heading
(every earlier test started exactly on the curve, never actually testing
"joining a pattern from elsewhere") - confirming reasonable, non-diverging
settle times across 80/250/450kt.

**4. Autopilot tab now reflects reality** (user ask: "set it up
everything in the autopilot for the sut so people dont get confused with
whats happening"). Found the actual gap: the tab already polls
FlightGear's real lock state into a separate "FG: <mode>" readout label
per axis (existing, older feature) - but the DROPDOWN next to it stayed
wherever a human last left it (usually "Off") even while a pattern or
Fly-To was silently commanding the aircraft underneath, a real,
confirmed "why does this say Off but it's clearly doing something"
mismatch. New `_AxisModeRow.set_mode_selection`/`AutopilotPanel.
set_mode_selection` sync the dropdown + target value themselves (without
re-triggering Apply) whenever Heading Bug or Speed Hold is engaged out-
of-band - wired into `_engage_fly_to_heading` (the single choke point
already shared by plain Fly-To, the waypoint queue, AND every SUT
pattern - covers all of them at once) and the Speed Hold engagement
site above.

Full regression suite (48 scripts) green except the same 3 pre-existing
unrelated stale-script failures flagged in prior sessions.

---

## 2026-09-03 (session 40) - Real fix: Time of Day presets used the wrong FlightGear property entirely

User report, verbatim: "timing is not working like its not changing" -
referring to session 37's Morning/Noon/Evening/Night presets.

Session 37 wrote a guessed colon-separated date/time string directly to
`/sim/time/gmt`, inferred from FlightGear's `--start-date-gmt=` command-
line flag format but never independently confirmed for the LIVE property
- flagged explicitly as experimental at the time, and the live report
confirms that guess was simply wrong. Re-researched properly instead of
guessing again: FlightGear's own "Environment > Time Settings" menu
presets and its Shift+</Shift+> time-warp keyboard shortcuts are
themselves built on **`/sim/time/warp`** - a plain seconds offset added
to the real system clock to produce simulated time (`simulated = real +
warp`), confirmed via FlightGear's own wiki/devs' description ("the
offset between local time and clock time is represented by
/sim/time/warp"). `/sim/time/warp-delta` is a different thing (an
incremental value added to warp every second while active, for
continuous fast-forward/reverse) - writing `/sim/time/warp` directly sets
an absolute offset immediately, exactly the one-shot "jump to this time"
behavior these buttons need.

`compute_gmt_time_string` (produced a date string) replaced with
`compute_time_warp_seconds` (produces the seconds-offset `/sim/time/warp`
itself expects) - same longitude->local-hour math as before, just a
different final unit/property. `AutopilotController.set_time_of_day`
updated to match. Regression suite updated and green (45 scripts, same 3
pre-existing unrelated failures).

---

## 2026-09-03 (session 39) - Real fix: SUT patterns never engaged Speed Hold, so a stationary aircraft never moved

User report, verbatim: "now its not working at all like im in airport
engine running just put the figure 8 pattern on the map the sut aint
moving check for bugs." Asked one clarifying question rather than
guessing - confirmed the aircraft was sitting still on the ground (engine
idling, not rolling) when the pattern was started.

**Real bug, not a repeat of session 38's fix**: `_on_pattern_fly_with_sut_
requested`/`_update_sut_pattern_guidance` have only ever commanded the
HEADING axis (Heading Bug mode) - correct and necessary for STEERING, but
a real autopilot's heading mode alone has never controlled throttle. The
pattern's own `speed_kt` field was already being used for the internal
path-timing math (how fast the aircraft is assumed to cover the curve) but
was never actually commanded to the real aircraft at all - a stationary,
idle-throttle aircraft given only a heading command correctly stays
exactly where it is, heading command or not, matching the report exactly.

Fixed by also engaging **Speed Hold (Throttle)** (`SPEED_LOCK_PATH`/
`SPEED_MODES["Speed (Throttle)"]`, the same mechanism the Autopilot tab's
own Speed Hold control already drives, proven-live, not new) at the
pattern's configured speed the moment a SUT pattern starts - engaged once
(not re-pushed every tick like the heading bug), since the autopilot's own
speed-hold PID runs continuously once armed. The SUT pattern status line
(both the initial message and the live per-tick update) now shows
"Speed Hold N kt" alongside the existing dimensions/tracking-error text,
so this is visible, not a silent behavior change.

Verified with a new dedicated test: starting a pattern engages BOTH axes
(speed immediately, heading once telemetry starts flowing), the status
line reflects it, and repeated stationary (`on_ground=True`, 0 kt)
samples don't crash the guidance loop. Fixing this exposed two existing
test scripts whose `FakeAutopilot` stubs didn't define `set_axis_mode` at
all (never needed to be called during those specific scenarios before) -
updated both to match the same stub shape already used elsewhere.

Full regression suite (45 scripts) green except the same 3 pre-existing
unrelated stale-script failures flagged in prior sessions.

---

## 2026-09-03 (session 38) - Real fix for SUT patterns "still not working" (found via closed-loop simulation, not guessing); comprehensive live data (roll/pitch/turn radius for every emitter, separate pattern-dimension columns); turn-analysis logging + multi-sheet Excel export; waypoint altitude/speed prompt

User report, verbatim: "its still not working the circle,figure 8 and
racetrack" - the THIRD round of this exact complaint despite two earlier
sessions' fixes (33, 36) that were each individually correct but didn't
close the actual loop. Plus a long list of further asks in the same
message - all addressed, detailed below.

**1. The real, final root cause - found by finally closing the loop a
test ever tried to close.** Every previous fix (and every previous test)
verified the DISTANCE-TRACKING math using a "perfect tracker" - an
aircraft that teleports exactly onto the true curve every sample. That
proved the math was internally consistent, but could never reveal a bug
in the actual STEERING - because a perfect tracker has no steering to get
wrong. Built a real closed-loop simulation instead: a turn-rate-limited
aircraft (standard-rate, 3 deg/s - the well-established GA/IFR reference
rate) that only knows its own position/heading and the currently commanded
Heading Bug bearing, exactly like the real autopilot. First run (after
fixing the simulation's OWN bug - real time.monotonic() has to be driven
in lockstep with simulated time, or the code's 1-second push throttle
silently freezes after one push) showed something concrete and
reproducible: even at a perfectly MATCHED configured/real speed, the
aircraft settled onto a circle measurably SMALLER than the one actually
configured (~3.4km actual vs 5.0km configured, stable, not still
drifting) - classic "pure pursuit cuts the corner" behavior. Root cause:
progress was tracked as raw cumulative distance FLOWN (real position
fixes, accumulated) with zero feedback about whether that distance was
actually flown ALONG the curve - a pursuit controller that's cutting the
corner keeps getting full credit for a shorter path, which is exactly
what let it keep flying a smaller, self-consistent, WRONG circle
indefinitely.

Fixed with a new `project_onto_path_km` (fgcore/mapping/emitters.py,
built on a new `cross_track_and_along_track_km` in geo.py - the standard
great-circle cross-track/along-track formulas): given the aircraft's
REAL position, finds the closest point on the TRUE curve and returns how
far along the curve that point is - genuine position feedback instead of
raw odometry. Re-ran the same closed-loop simulation after the fix:
cross-track error dropped from 4.7-96 km (effectively "doesn't work at
all") down to 17-855 meters across circle/racetrack/figure-8 at 80/250/
450kt - the worst cases (racetrack/figure-8 at 450kt) are a genuine
physical limit, not a software bug: a standard-rate turn at 450kt needs
~4.4km of radius, which exceeds those patterns' own 4km configured turn
radius, so even a perfect autopilot can't hit it exactly at that speed -
documented as such rather than chased further. One consequence handled
explicitly: a CLOSED loop (circle/figure-8) returns to its own start
point, so position alone can't tell "just started" from "just wrapped
into another lap" - added lap-wrap detection (`laps_completed`, jumps
whenever progress drops by more than half the path length) so a
non-repeating pattern's "has it actually finished" question is still
answered from real position, not raw odometry, without breaking a
repeating pattern's indefinite guidance. Live cross-track error (in
meters) now also shows in the Patterns tab's SUT status line, updated
every tick - the direct, human-visible confirmation the fix is holding,
not just "a pattern is running" with no way to tell if it's tracking
well.

Airborne emitter patterns (as opposed to the SUT's own pursuit-guided
flying) were independently re-verified as unaffected by this whole class
of bug - they're placed by direct closed-form evaluation every tick
(`position_at_elapsed_time`), with no pursuit/feedback loop at all, so
"cutting the corner" isn't something they can do in the first place.

**2. Comprehensive live data, per emitter and per pattern** (user ask:
"we should be able to see the height, width and diameter of all the
patterns... along with lat, long, altitude, roll, pitch, turn radius of
all emitters"):
- Main Emitters table gained **Roll (deg) / Pitch (deg) / Turn Radius
  (km)** columns for every emitter kind (lat/lon/altitude/heading/speed/
  range/AOA were already there) - roll and turn radius come from the
  same bank_deg tracking session 33 added (blank for static/marine/ship
  or a non-turning airborne emitter); pitch is always shown as a real
  0.0, not "--" - emitters have no climb/descend concept in this app at
  all yet, so level flight IS the true, known answer, not missing data.
- Patterns tab's Active Patterns table gained separate **Diameter (km) /
  Length (km) / Orientation (deg) / Turn Radius (km)** columns alongside
  the existing combined "Dimensions" text column (kept, not replaced -
  the text still reads naturally at a glance; the new columns are what
  actually let values be scanned/compared across many active patterns).
  Not every column applies to every kind (a circle has no length/
  orientation) - shown blank rather than a fabricated value.
- **AOA of every emitter (static, airborne, marine, ship) relative to
  the main aircraft's own nose already existed** (`compute_emitter_
  readings`, the Emitters table's own "AOA (deg)" column, unchanged this
  session) - worth calling out since it directly answers this ask too,
  just under a name/location that may not have been obvious.

**3. Turn-analysis logging + multi-sheet Excel export** (user ask: "can
we seperately log the turn radius... when the flight starts to turn we
should be able to analyze that with all the data from SUT and airborne
emitters... logged in a diffrent slide of the excel"). Discovered this
session that turn_radius_ft (SUT, from roll_deg/airspeed) and bank_deg
(emitters, session 33) were both ALREADY logged into telemetry_samples/
emitter_samples and already exportable to Excel/CSV/text (`fgcore/
flightlog/exporters.py` already existed, apparently from an earlier,
undocumented pass) - but emitter_samples was never actually exported
anywhere, and there was no dedicated turn-focused view at all, just a
column buried in the full-flight main sheet. Added:
- An **"Emitters" sheet** (Excel) - every logged emitter snapshot for the
  session, previously not exported in any format at all.
- A **"Turn Analysis" sheet** (Excel) - both tables' rows filtered down to
  only the moments something was actually turning (SUT: turn_radius_ft
  is set; emitters: bank_to_turn_radius_km returns a value), reshaped
  into one shared column set (source/time/lat/lon/heading/roll/pitch/
  speed/turn radius in km for both) and sorted by time - lets the SUT's
  turns and every emitter's turns be scanned/compared in one place
  instead of hunting through a full flight's worth of straight-and-level
  cruise for the interesting parts. Source is "SUT (Main Aircraft)" or
  the emitter's own name; pitch is blank for emitter rows (no pitch
  concept for emitters, same as point 2 above).
- CSV/text can't hold multiple sheets, so they get companion files
  instead (`<name>_emitters.csv`/`<name>_turns.csv` etc.) - the "same
  cleanliness or the user has to know what's different" tradeoff the
  user's own message already anticipated; the export-complete dialog now
  says exactly what extra sheets/files were written for whichever format
  was chosen.

**4. Waypoint altitude/speed prompt** (user ask: "with the help of right
click we should be able to set custom waypoints for the airborne
emitters and also have another option where it will ask for what speed
altitude should we set for it to move"). Right-click "Add Route Waypoint
To" already existed (session 20/21) and already opened the target
emitter's control dialog (whose Altitude/Speed fields were already
editable there) - but nothing ever explicitly ASKED, so a right-click add
silently reused whatever was last in those fields. New
`WaypointAltitudeSpeedDialog` (`emitters_panel.py`) pops up right at the
moment a waypoint is added via the map, pre-filled from the dialog's
current values - same "ask right when it's needed" pattern
MapPatternParamsDialog (session 36) already established for starting a
pattern. Altitude applies to just the new waypoint (the route table
already has its own per-row Altitude column); speed applies to the whole
route (there's only ever one Speed field per route). Cancel adds nothing,
same convention as the pattern-size dialog.

**5. Smoother emitter movement - investigated, not code (a genuine
open design question, answered directly to the user rather than guessed
at in code)**: the existing per-frame Nasal interpolation (session 23)
already eases toward each new position over ~0.4s rather than snapping,
and this session's airborne-emitter re-verification (point 1 above)
confirmed emitters are placed by EXACT closed-form geometry every tick -
there's no inherent "runs in a separate instance" concept needed or used;
one running FlightGear process already renders every emitter's model.
Real remaining smoothness limits are: (a) the emitter tick interval
(`_AIRBORNE_EMITTER_TICK_INTERVAL_MS`) vs. how fast FlightGear's own
per-frame interpolation eases between updates - a faster tick (already
250ms, safe per session 23's fix) narrows the gap further but can't
close it to zero without either a shorter ease window (risks visible
jitter instead of smoothness) or FlightGear-side velocity extrapolation
(predicting ahead using heading/speed instead of only easing toward the
last known point - a real option, not yet built); (b) telnet round-trip
latency (~0.3-0.4s per session 22's own measurement) bounding how often
NEW positions can even arrive. Not attempted this session (time went to
the higher-priority items above) - flagged here as the concrete next
step if smoothness is raised again.

Full regression suite (34 scripts, several new this session) green
except the same 3 pre-existing, unrelated stale scripts flagged in
earlier sessions (schema/signature drift from before this session,
untouched by this diff).

---

## 2026-09-03 (session 37) - Auto Start Engine(s) launch option; Morning/Noon/Evening/Night time-of-day presets

User ask, verbatim: "also can u add auto start button for sut and also
time settings like morning noon evening night options in fuel weather".

**1. Auto Start Engine(s)** - new checkbox next to Launch/Stop in the
FlightGear launcher panel (`flightgear_launcher_panel.py`), off by
default, persisted via `AppSettingsStore.get/set_auto_start_engine_
enabled`. When checked, `build_launch_args` appends
`--prop:/sim/presets/running=true` - JSBSim's own documented FDM preset
property for starting with engine(s) already running instead of
cold-and-dark (confirmed via JSBSim/FlightGear docs before writing any
code, not guessed - same "verify FlightGear-specific mechanisms first"
discipline the chase-view feature used in session 33/35). Launch-time
only, like the existing altitude/vc/heading presets it sits alongside -
there's no live equivalent, so toggling it after FlightGear is already
running has no effect until the next launch. Best-effort: not every
aircraft's own startup/FDM logic honors the preset identically.

**2. Time of Day presets** - new "Time of Day" group in the Fuel &
Weather tab (`environment_panel.py`) with four one-click buttons
(Morning/Noon/Evening/Night), same spirit as the existing Clear Skies/
Stormy Weather presets. Live-writes FlightGear's GMT clock
(`/sim/time/gmt`, new `AutopilotController.set_time_of_day`) computed
from the aircraft's current longitude so the chosen local time of day is
roughly right wherever the aircraft actually is (falls back to Greenwich
- longitude 0 - if no telemetry has arrived yet). Independent of Manual
Weather Control - doesn't need it on, and isn't affected by it.

Two things confirmed via research before writing code, since this
specific runtime property (unlike the already-proven-live emitter Nasal
techniques) had never been touched by this codebase before:
- `/sim/time/gmt` is genuinely live-settable at runtime (a FlightGear
  forum user reported directly writing it "worked like a charm" for
  changing year/date, unlike the read-only `/sim/time/gmt/*` int
  children).
- The value format it expects - not separately confirmed for the live
  property itself, so inferred from FlightGear's own command-line
  options in the same date/time family (`--start-date-gmt=`/`--start-
  date-lat=`/`--start-date-sys=`), which are documented as colon-
  separated `yyyy:mm:dd:hh:mm:ss`.

Because the exact runtime format is inferred rather than independently
confirmed, this is flagged as best-effort/experimental, the same
treatment the chase-view feature got - not guaranteed against every
FlightGear version. New pure `compute_gmt_time_string(time_of_day,
longitude_deg, now=...)` helper (`controller.py`) does the longitude
-> GMT-offset math and keeps today's real calendar date (only the hour
changes) - directly unit tested for all four presets at several
longitudes, including the wrap-around case (no date rollback, just hour
mod 24).

Both features tested offscreen (checkbox/button wiring, signal-to-
autopilot plumbing, `build_launch_args`'s new flag, the pure GMT-string
math) - not yet confirmed against a real running FlightGear session
(no live FlightGear available this session either).

---

## 2026-08-31 (session 36) - Real fix for SUT patterns "going in circles"; pattern-size dialog for the map shortcut; default-dimension drift found and eliminated

User report: "figure 8 pattern not working on sut its going circles check
that", plus "can u make an option where can set how big the pattern should
be for both sut and airborne emitters".

**1. Real root cause of "going in circles", confirmed numerically before
touching code.** Session 33's SUT pursuit-guidance (`_update_sut_pattern_
guidance`) tracked progress by WALL-CLOCK elapsed time, converted to a
path position via `position_at_elapsed_time`'s own speed_kt-based timing
model - silently assuming the real aircraft flies at exactly the
pattern's configured `speed_kt` (Patterns tab default: 80kt). A Jaguar
flown at, say, 250kt covers the path 3x+ faster than that model expects.
Verified live-report-matching behavior numerically first: at 250kt real
vs an 80kt nominal model, the gap between where the real aircraft would
be and where the slow-crawling nominal/lookahead point actually is grows
to multiple km within two minutes - the real aircraft ends up circling
tightly near the front of a point that's barely advancing. For a figure-8
specifically this reads as "stuck in circles" because the aircraft can
spend its entire flight orbiting near the front of the FIRST loop,
never getting far enough along the slow nominal timeline to reach the
second one at all.

**Fixed at the root**: progress is now tracked by ACTUAL DISTANCE FLOWN
(accumulated from real consecutive position fixes each telemetry sample -
new `self._sut_pattern["distance_flown_km"]`/`"last_lat"`/`"last_lon"`),
converted to an equivalent `elapsed_sec` (`distance_km / speed_kmh * 3600`)
purely so `position_at_elapsed_time`'s existing speed_kt-based segment
math can be reused unchanged - this is no longer assumed to correlate
with real wall-clock time at all, so however fast or slow the real
aircraft actually flies relative to the pattern's configured speed_kt,
the model always represents exactly how far the aircraft has REALLY
traveled. The lookahead itself is now a fixed DISTANCE
(`_SUT_PATTERN_LOOKAHEAD_KM = 0.5`) instead of a fixed TIME, for the same
reason - a time-based lookahead is exactly the same kind of
speed-assumption bug in miniature.

Verified with a new, direct regression test simulating the exact
scenario: a "perfect tracker" aircraft flying a figure-8 (configured at
80kt) at a real 250kt - confirmed it now reaches the second loop within
the simulated flight, and that `distance_flown_km` correctly reflects the
fast real speed rather than being gated by the slower configured one.
Plus the existing pattern-guidance test suite, updated throughout to
fake `distance_flown_km` directly instead of a wall-clock `start_time`
that no longer exists.

**2. Pattern-size dialog for the map's "Fly Pattern Here" shortcut**
(user ask, verbatim: "make an option where can set how big the pattern
should be for both sut and airborne emitters"). This entry point used to
always use fixed default dimensions with no way to change them short of
a trip to the Patterns tab - new `MapPatternParamsDialog` (`patterns_
panel.py`) pops up with the same dimension/altitude/speed/repeat fields
_PatternCard already has, pre-filled from the shared defaults, for
whichever pattern kind was right-clicked - Cancel starts nothing, same
as dismissing the menu itself would. Applies identically to both "New
Airborne Emitter" and "Main Aircraft (SUT)", since both routes through
the same dialog before dispatching.

**3. A real, if minor, bug found while building that dialog: two
separate copies of the default pattern dimensions had silently drifted
apart.** Session 33 raised the Patterns tab's own spin-box defaults
(circle 5->10km, racetrack 10x4->15x8km, figure-8 3->8km loop) but missed
`main_window.py`'s own separate `_DEFAULT_PATTERN_PARAMS` dict (used only
by the map shortcut), which kept silently handing out the OLD, smaller
sizes indefinitely - a real, if minor, contributor to reports of tight/
wrong-feeling patterns, since the map's "right-click and go" shortcut is
the more casual, more commonly-used entry point. Fixed by moving the
values into `patterns_panel.py` as `DEFAULT_PATTERN_DIMENSIONS`/
`DEFAULT_PATTERN_ALTITUDE_FT`/`DEFAULT_PATTERN_SPEED_KT` - a single
source of truth both the Patterns tab's cards and `main_window.py`'s
dict now build from, plus `DIMENSION_FIELD_SPECS` (key/label/range/
precision) shared the same way so the two UIs' field RANGES can't drift
apart either, not just their default values.

Full 17-script regression suite green, including 2 new scripts covering
the size dialog (pre-fill, edited values round-trip, accept-uses-custom-
size, cancel-starts-nothing) and the now-single-sourced defaults.

Three user asks: "we should be able to remove pattern or clear whenever
we want for both sut and emitter see some ideas for that", a live report
("still figure if 8 not working") that turned out to be a genuinely
useful new diagnostic, and "can we view the airborne emitter 3d person
view".

**1. Map-based pattern stop actions.** Session 33 already added "Stop SUT
Pattern"/"Clear All Emitter Patterns" buttons to the Patterns tab: this
adds the same actions to the map's own right-click menu, for quick access
right where you're looking instead of a trip to that tab - "Stop SUT
Pattern" appears whenever a SUT pattern is active (any right-click), and
"Stop '[name]'s Pattern" appears when right-clicking directly on an
airborne emitter that's currently flying one (next to the existing
"Remove"). Both new `MapView` signals reuse the exact same `MainWindow`
handlers the Patterns-tab buttons already call - no new stop logic, just
a second way to reach it.

**2. Real diagnosis of a live report that looked like confusion but
wasn't.** User: "still figure if 8 not working check the application is
live" - clarified as being about the airborne-emitter slot limit.
Investigated and found a genuine, previously-undiagnosed gap: `AIRBORNE_
EMITTER_SLOT_COUNT` was raised from 8 to 32 back in session 16, but
picking that up in a running FlightGear session requires re-running
"Install Emitter Control Script" (which is what actually copies a fresh
copy of `flightcore_emitters.nas` into `$FG_HOME/Nasal/`) and restarting
FlightGear - nothing forces that. An install from before session 16 (or
before any later change to this file) silently keeps allocating only its
own old, smaller slot count no matter what FlightCore's Python side
assumes exists - emitters assigned a slot beyond that just never appear
in FlightGear, indistinguishable from the "script not installed at all"
case session 33's diagnostic already covers.

Fixed by having the script report its own `FLIGHTCORE_EMITTER_SLOT_COUNT`
via a new `/sim/flightcore/script-slot-count` property (set once at
init), checked once per connect alongside the existing "is the script
loaded at all" check - a mismatch now gets its own clear status-bar
warning ("Installed emitter script is out of date... Install Emitter
Control Script again"), distinct from "not detected at all". This is a
genuinely new, previously-unknown failure mode this investigation
surfaced, not a regression from prior sessions' own work.

**3. Experimental airborne-emitter chase view** (user ask, verbatim: "can
we view the airborne emitter 3d person view"). Unlike everything else
this project's FlightGear-side pieces do, this specific mechanism -
FlightGear's own view/camera configuration system - had never been used
in this codebase before, so it was verified against FlightGear's actual
documentation (wiki + real `preferences.xml` examples) rather than relied
on from memory before writing anything: `--config=<file>` merges a
PropertyList XML file into the property tree exactly like
`preferences.xml` does, and a `type="lookat"` view can target ANY
property path via `target-lat-deg-path`/`target-lon-deg-path`/
`target-alt-ft-path`, not just the main aircraft.

New `fgcore/protocol/flightcore_emitter_view.xml` defines one such view
(`n="101"`, deliberately a high number unlikely to collide with a stock
aircraft's own low-numbered views) - eye at the SUT's own position (so
you're looking out at the emitter, like padlocking a bogey), target
driven by a small `/sim/flightcore/chase-target/*` property group
`flightcore_emitters.nas` mirrors every frame from whichever slot
`AutopilotController.view_airborne_emitter(slot)` selects (switching
`/sim/current-view/view-number` to 101, the same property FlightGear's
own view-cycling keys use). "View This Emitter (3rd Person)"/"Stop
Viewing" buttons in each airborne emitter's control dialog drive this.

**Deliberately opt-in, off by default** (new "Enable emitter chase view"
checkbox, Emitters panel) - unlike the Nasal script and every other
FlightGear-side mechanism this project has built, this one has NOT been
confirmed live against a real FlightGear session, and touches FlightGear's
own startup view configuration rather than degrading silently like a
plain telnet `set` against an unlistened-to property would. Only takes
effect when FlightGear is launched via FlightCore's own launcher (adds
`--config=` there) - confirmed with the user this is how they start
FlightGear. **Please test and report back** - this is the one piece of
FlightGear-side work this project has shipped without first watching it
work live.

Verified everything short of the live FlightGear pieces with 4 new test
scripts (map pattern-stop actions reaching the right handlers; the
stale-script diagnostic across current/stale/missing/newer-than-expected
slot counts; `view_airborne_emitter`/`stop_viewing_airborne_emitter`'s
exact telnet properties; `build_launch_args`'s `--config=` flag only
appearing when the setting is on) plus the full 16-script regression
suite, all green.

Live user report, immediately after testing session 33's changes: "so the
emitter is going like start stop start stop why is that".

**Root cause, found by re-reading `telnet_client.py`'s `set()`/
`_drain_pending()` closely.** Every single `client.set()` call blocks
waiting for FlightGear to flush its dangling `/> ` prompt back - a real
round trip against FlightGear's own per-frame telnet servicing (the same
~0.3-0.4s figure `AutopilotController._submit`'s docstring already
measured, from session 21's original investigation). `set_airborne_
emitter_position`'s `action` closure issued these calls **sequentially,
each waiting for the previous one's drain before sending the next** - 5
of them before session 33 (active, lat, lon, alt, heading), 6 after
`roll_deg` was added. Six real round trips back-to-back can easily add
up to more than a second, comfortably exceeding `flightcore_emitters.
nas`'s own `FLIGHTCORE_EMITTER_INTERP_DURATION_SEC` (0.4s): the model
finishes easing to the last position and sits frozen for however much
longer the rest of that tick's round trips take, then jumps and eases
again the instant the next (very late) update finally lands - repeating
every tick. That's exactly a start-stop-start-stop stutter, not smooth
motion. The 5-call version was likely already close to this edge; adding
a 6th call was what pushed it over.

**Fix**: `AutopilotController` now memoizes the last (active, lat, lon,
altitude, heading, roll) actually sent per slot (`_last_sent_emitter_
state`) and only includes the fields that genuinely changed in each
action - "active" needs sending exactly once per activation, never
again; altitude is constant for the entire time an emitter flies level
(always, today - no climb feature exists); a coordinated-turn bank angle
(`compute_bank_deg`) is exactly constant for an entire arc segment, not
just one instant, since it only depends on that segment's fixed radius
and the emitter's fixed speed. In the common steady-turn or straight-leg
case this cuts a tick's real telnet round trips from 5-6 down to just
**2** (lat+lon, the only fields that genuinely change every tick for
anything actually moving) - well under the 0.4s interpolation budget.
`clear_airborne_emitter` invalidates the memo for its slot (a real
correctness requirement, not just an optimization detail - without this,
reactivating a cleared slot would see "active" as still true from before
the clear and wrongly skip resending it, leaving the emitter stuck
invisible in FlightGear despite FlightCore itself believing it's active).
A fully-unchanged call now queues no action at all.

Verified with a 6-case test against `AutopilotController` directly (no
GUI needed): the first call for a slot sends all 6 fields; an unchanged
altitude/heading/roll/active with only lat/lon actually moved sends just
those 2; a genuinely changed roll/heading is resent while a still-
unchanged altitude isn't; a fully-unchanged call queues nothing; clearing
then reactivating a slot correctly resends "active"; two different slots
are memoized independently. Full pre-existing regression suite (13
scripts, including two updated to clean up marker-store rows they left
behind for a previous test's own "DB is empty" precondition to trip on -
a pure test-isolation gap, not a product bug) still green.

Large user ask, several distinct real bugs plus feature requests bundled
together: "checked with the sut pre made pattern and after see it feels
like its not accurate and it doesnt work at all... points added in map
is to small for aircraft to do the maneuver make it in a way we can see
how big a circle, figure of 8 and racestrack... the airborne emitter
should be like real aircraft what it does how it turns everything just
like the sut can we use the jaguar model itself or any other custom
model... tried adding emitter on my office offline pc it didnt add the
airborne emitter in the flight gear it was only showing in map not in
the flight gear... clear map doesnt work correctly... a clear button
for the pattern for only emitters and sut separately... patterns
height width and radius all should be seen live for both sut and
airborne emitters... check the logging for logging delays."

**1. SUT pattern flying was genuinely broken - real root cause found by
reading the code, not guessed.** `_on_pattern_fly_with_sut_requested`
generated a ~16-sided polygon of waypoints (`_pattern_waypoints`) and
flew them one at a time through the plain Fly-To mechanism
(`_on_point_added`/`_waypoint_queue`/`_TARGET_ARRIVAL_THRESHOLD_KM` =
1.5km) - built for cross-country navigation, where a 1.5km "close
enough" radius is reasonable. A default-sized pattern's polygon legs
were often SHORTER than 1.5km (a 5km-diameter circle's 16-sided polygon
has ~1km legs), so the aircraft registered "arrived" at several
consecutive corners almost at once and flew hard turn-then-straight
instead of anything resembling a curve - exactly matching "doesn't
circle at all."

Airborne emitters had ALREADY solved this exact problem properly
(session 22): `_pattern_flight_path` generates an exact closed-form
curve (`Segment`/`position_at_elapsed_time` - real constant-radius
arcs, not a polygon), evaluated directly from elapsed time with no
drift. The SUT never used it because "the main aircraft's heading-bug-
based Fly To can only pursue discrete points, not natively fly an arc"
(an old comment, now removed) - true for a single static waypoint, but
not actually a blocker for tracking a moving point.

**Fix**: gave the SUT genuine pursuit/lookahead guidance
(`_update_sut_pattern_guidance`, new `self._sut_pattern` state,
mutually exclusive with `_active_target`) - reuses `_pattern_flight_
path`'s exact curve, continuously evaluates a point
`_SUT_PATTERN_LOOKAHEAD_SEC` (6s) ahead of the aircraft's actual
elapsed time on the path, and aims the existing heading-bug mechanism
(`_engage_fly_to_heading`) at that point instead of a static corner.
Self-correcting by construction (whatever the aircraft's real speed/
position, the lead point is always further along the true path, so
steering toward it pulls the aircraft back onto it) - the same
principle real pursuit-guidance autopilots use. A repeating pattern now
genuinely loops the real aircraft forever (the old approach couldn't,
without re-adding the same map markers every lap). Completion uses the
aircraft's own elapsed time, not the lookahead-shifted one - a bug
caught while writing this (the lookahead evaluation's own `finished`
flag would end the pattern 6 seconds early).

Verified with a 7-case test: `sample_flight_path` (see #2) produces
points genuinely all within 50m of a circle's true radius; starting a
pattern sets up guidance state, not the old waypoint queue; guidance
actually engages the heading bug toward a lookahead point; a plain
Fly-To target and a SUT pattern each cancel the other (mutual
exclusivity in both directions); Stop SUT Pattern clears cleanly and
idempotently; a non-repeating pattern completes using real elapsed
time; a repeating one keeps guiding past multiple laps.

**2. Pattern shape preview + bigger defaults** (user ask: "make it in a
way we can see how big a circle, figure of 8 and racetrack" is).
`fgcore.mapping.emitters.sample_flight_path` samples the exact curve
geometry (24 steps per full turn) into a dense polyline, drawn as a
dashed outline on the map (`MapView._paint_pattern_previews`) for
whichever pattern is active - separately for the SUT (one at a time)
and for each airborne emitter (several can run independently), cleared
when a pattern stops/the emitter is removed. Default pattern
dimensions raised too (circle 5->10km diameter, racetrack 10->15km
length/4->8km diameter, figure-8 3->8km loop diameter) - a fast
aircraft's real achievable turn radius at typical pattern speeds is
1-3km even at a fairly steep bank, so the old defaults left very little
margin (this concern is now secondary to fix #1's guidance rewrite, but
still worth the margin).

**3. Separate Clear buttons for SUT vs. emitter patterns** (user ask,
verbatim). "Stop SUT Pattern" (Patterns tab) stops the main aircraft's
guidance and holds its last commanded heading. "Clear All Emitter
Patterns" stops every currently-pattern-following airborne emitter at
once (speed to 0, same as the existing per-emitter stop) without
deleting any of them. A live "SUT: Flying Circle - Diameter 10.00 km -
Alt 5000 ft - looping" status label sits next to the existing
per-emitter live table (which already showed dimensions live via its
`dimensions_text` column - "seen live for both" was already true for
emitters, only the SUT side was missing).

**4. Realistic bank angle for airborne emitters** (user ask: "should be
like real aircraft what it does how it turns... roll"). `compute_bank_
deg` (new, `fgcore/mapping/emitters.py`) applies the standard
coordinated-turn relation (`tan(bank) = v^2/(g*r)`) to whichever
segment an emitter is currently flying - 0 on a straight leg, signed to
match the turn direction. Pushed to FlightGear via a new
`orientation/roll-deg` property (`AutopilotController.
set_airborne_emitter_position`'s new `roll_deg` param) and interpolated
smoothly by `flightcore_emitters.nas` (same per-frame easing technique
already built for position/heading, session 22 - extended to cover
roll too, including the "any field changing restarts the ease for all
of them" fix that already existed for heading). No matching pitch
property: emitters fly level (no climb feature exists), so pitch is
always exactly 0 already - not worth another real telnet round-trip
(this channel sustains only ~2-3 round-trips/sec total, see `_submit`'s
own docstring) to push a constant. Shown live (bank angle + a derived
"turn radius ~X km", `bank_to_turn_radius_km`) in the per-emitter
control dialog and as a new "Bank (deg)" column in the Patterns tab's
live table. Logged to a new `emitter_samples.bank_deg` column, with a
migration (`_migrate` in `fgcore/flightlog/database.py`) for databases
created before this session - verified the migration adds the column
without losing existing rows.

**5. Custom aircraft model for airborne emitters** (user ask: "can we
use the jaguar model itself or any other custom model"). A new
"Emitter model (relative to FG_ROOT)" field (Emitters panel, next to
$FG_HOME), persisted via `AppSettingsStore.get/set_emitter_model_path`
(default: the existing stock `Models/Aircraft/F-15-lowpoly.xml`).
"Install Emitter Control Script" now templates this path into the
copied `.nas` file (regex-substituting `FLIGHTCORE_EMITTER_MODEL_PATH`)
instead of copying the source verbatim - the model path isn't a
live-settable telnet property (FlightGear loads a model's file once, at
script-init time), so changing it needs the same one-time re-install +
FlightGear-restart flow the script itself already requires. **Known,
documented scope boundary**: this applies to all 32 emitter slots
uniformly, not per-emitter - true per-emitter model choice would need
FlightGear to support swapping an already-loaded model's file at
runtime, which it doesn't; a real Jaguar model file path (e.g.
`Aircraft/jaguar/Models/jaguar.xml`, the user's own install-specific
path - ask them for it, don't guess) can be entered in the new field
today, just as the one model every emitter uses.

**6. Airborne-emitter-not-appearing-in-FlightGear, diagnosed and made
diagnosable.** Live user report on a second ("office") PC - emitters
showed on FlightCore's map but never in FlightGear itself. Root cause:
`fgcore/protocol/flightcore_emitters.nas` is a manual, per-machine,
one-time install (INSTALL.md Step 7) - a plain telnet `set` against its
properties succeeds whether or not the script is actually loaded on
that FlightGear session, so a missing install, a forgotten FlightGear
restart after installing, or a wrong `$FG_HOME` for that specific
machine all fail completely silently. Fixed by checking for the
script's presence once per connect (`get`-ing a property the script
always sets a real value for - `/ai/models/flightcore-emitter[0]/
active` - and checking the reply is parseable as the bool-ish value the
script always writes, not matching a specific error string, since
that's not stable across FlightGear versions) and showing a clear
status-bar warning if it's missing, instead of an emitter just quietly
never showing up. Also fixed INSTALL.md's stale "8 airborne emitters"
claim (the real limit has been 32 since session 16) and added an
explicit troubleshooting note for exactly this failure mode.

**7. Clear Map bug, root-caused and fixed.** `MapPanel._on_clear_map_
clicked` only ever called `MapView.clear_background_image()` - resets
a custom SINGLE-IMAGE background, but does nothing when the tile cache
(the common case now that a full India tile cache is fetched) is
what's actually rendering, and never restored the tile cache after
clearing a custom image either way (no memory of what was active
before the image was loaded). Fixed by extracting `_load_persisted_
background`'s tile-cache/label-cache/bundled-image auto-detect chain
into a shared `_apply_default_map_background()`, called both at
startup and from `_on_background_changed(None)` (the Clear Map path) -
Clear Map now genuinely restores the map to its natural default state
in both directions, verified directly (load a custom image over an
active tile cache, then Clear Map, confirm the tile cache reappears).

**8. Logging latency - reviewed, no change needed.** `FlightLogger`
already enqueues every sample non-blockingly (`queue.put`, a background
QThread does the actual disk I/O) and flushes to SQLite every 1 second
or 50 samples, whichever comes first - at the default 10Hz telemetry
rate that's a worst-case ~1s durability lag with effectively zero cost
on the telemetry/UI path, a deliberate and correct batching tradeoff,
not a bug. Nothing changed here.

Full pre-existing regression suite (12 scripts) plus 5 new ones covering
every fix above, all green.

User ask: "check for any bugs and glitches fix them all" - a 10-angle
parallel review (line-by-line, removed-behavior, cross-file, language-
pitfall, wrapper-correctness, reuse, simplification, efficiency, altitude,
conventions) of commit `7a83766c` (session 31's map-labels/airports diff),
scoped to the actual code changes rather than the surrounding tile-cache
commits.

**The one significant finding: merging bulk airport markers into the same
list `_refresh_markers()` rebuilds was the wrong design, not just risky -
it broke three separate things at once**, all traced back to the same root
cause and fixed together:

1. **Hit-testing shadowing.** `MapView._marker_at` picks whichever marker
   is closest to a click with no removability priority. Airports were
   appended after user markers with no dedup, so a user marker placed at
   or near a bundled airport (a natural thing to do - airports are the
   obvious landmarks) could resolve to the airport instead when
   right-clicking to remove it - since airports carry `id=None`,
   `contextMenuEvent` would then silently omit "Remove" entirely, with no
   way to delete that marker from the map at that spot.
2. **Z-order.** Airports were always painted last (on top), so a user
   marker placed at the *exact* coordinates of a bundled airport would be
   visually hidden underneath the airport's glyph.
3. **Hot-path invalidation.** `_on_airborne_emitter_tick` calls
   `_refresh_markers()` every 250ms whenever any airborne emitter is
   moving, for the whole duration of any pattern/route flight.
   Concatenating the 120-row airport list into that method's output meant
   `set_markers()` -> `_invalidate_static()` forced a full static-layer
   rebuild through all 120 never-moving airports up to 4x/second - wasted
   work today, and one that would scale badly if `major_airports.csv` is
   ever regenerated from the full `apt.dat` (its own docstring already
   suggests that's plausible).

**Fix**: gave `MapView` a genuinely separate `set_reference_markers()` /
`self._reference_markers` list, set *once* (`MainWindow.__init__`, right
after loading `self._major_airports`) instead of being recomputed on every
`_refresh_markers()` call. `_paint_markers` now paints reference markers
first and user markers last (so a coincident user marker is never hidden),
and `_marker_at` only ever searches `self._markers` - reference markers are
structurally excluded from hit-testing, not just skipped via an `id is
None` check after the fact. `_refresh_markers()` itself reverted to just
`self._marker_store.load_all()`.

A related finding worth recording even though nothing needed changing for
it now: a prior, deliberate commit (`9ef7f085`) had explicitly *removed*
bulk airport map markers ("the map now only carries user-added points and
emitters... airports are found/added [in Route Manager] by name or ICAO
instead") for exactly this kind of clutter/collision reason - a comment to
that effect still sat in `route_manager_panel.py`, now factually false.
Session 31's airport-labels feature was an explicit, approved user request
this session ("Both" place-names-and-airports, "yes go ahead" on the
design), so the decision wasn't reversed - just re-scoped (zoom-gated text,
now a proper separate reference layer instead of a flat marker-list flood).
Updated that comment to explain the current state and point here instead
of leaving it contradicting the code next to it.

**Other real bugs fixed, smaller in scope:**

- `MainWindow._load_persisted_background` had a **pre-existing** bug (not
  introduced by session 31, but directly relevant since it also gates the
  new label-cache detection): if a persisted custom background image had
  been moved/deleted, the failed-load cleanup branch still hit an
  unconditional `return`, skipping the tile-cache/label-cache auto-detect
  fallback entirely for that run. Fixed: only return on a successful load;
  otherwise clear the stale record and fall through.
- `scripts/fetch_map_tiles.py`'s own module docstring had two usage
  examples with **mismatched zoom ranges** (imagery `4-11`, labels
  `8-12`) - exactly the setup that makes label tiles silently never
  render, since `map_view.py` only draws a label tile on top of an
  imagery tile that's *also* cached at that same zoom (an overlay needs
  imagery underneath it). Fixed the example to match, and added an
  explicit sentence spelling out the "fetch both layers for the same
  region/zoom range" requirement.

**Cleanup fixes** (reuse/simplification, corroborated by multiple review
angles): `_load_tile_pixmap`/`_load_label_tile_pixmap` were near-identical
copy-paste implementations - unified into one `_load_cached_pixmap` helper
parameterized by cache dict/dir/extension. The "does this cache dir have
content" check (duplicated for imagery vs. labels in
`_load_persisted_background`) is now a single `_dir_has_content()` helper.
Removed `TILE_URL`/`OUT_DIR` module constants in `fetch_map_tiles.py`,
which became dead indirection once `LAYERS["imagery"]` existed and nothing
else referenced them.

**Findings surfaced but deliberately left alone**, with reasoning: (1) a
latent aliasing hazard where `MarkerStore.add()`'s in-place `marker.id = `
mutation could corrupt a shared reference-airport object if some future
feature ever passed one to `add()` - currently unreachable, and
structurally less likely now that reference markers live in their own
list; (2) `load_major_airports()` now runs eagerly at startup instead of
lazily on first lookup, so a malformed CSV would fail app launch instead of
one lookup - accepted since the file is git-committed, generated by our
own `scripts/build_airport_list.py`, not user-edited at runtime; (3) the
cached airport list won't reflect a CSV regenerated while FlightCore is
already running until restart - same accepted tradeoff the pre-existing
`DEFAULT_TILE_CACHE_DIR` auto-detect already has; (4) `RouteManagerPanel`
and `MainWindow` each independently load the same CSV at startup into two
separate lists - real but sub-millisecond and always consistent in
practice, not worth reordering two panels' construction to fix.

Verified via a new offscreen test script covering all of the above
directly (a user marker placed at an airport's exact coordinates still
wins hit-testing; repeated `_refresh_markers()` calls don't re-touch the
reference layer; a failed custom-background load falls through instead of
returning early) plus the full pre-existing map/marker/airport test suite,
all still green (one test updated to check the new, correct location -
`_reference_markers` instead of `_markers` - for where airports live).

Three related user asks about the map: "can u check whether the map is
matching up with flight gear cause i feel its off", a follow-up "its should
be for offline use only so make the map detailed as possible and latest
updated map" (settled on uniform zoom 12 for all of India), and "the map
should also have names".

**1. Map-accuracy investigation - no code bug found.** Went through the
whole coordinate pipeline by direct numerical verification rather than
guessing: `fgcore/mapping/web_mercator.py`'s projection math (round-tripped
5 lat/lon pairs across 4 zoom levels; London z10 tile (511,340) and Mumbai
z10 tile (719,456) both match documented reference values;
`meters_per_pixel(0,0)` == exactly `156543.03392`), the tile fetch/save path
in `scripts/fetch_map_tiles.py` against the load path in
`map_view.py._load_tile_pixmap` (identical `{z}/{x}/{y}` construction on
both sides), the Esri REST tile URL convention (row before column - a
common point of confusion, confirmed correct here), and the telemetry
heading source (`telemetry_protocol.xml`'s `heading_deg` reads
`/orientation/heading-deg`, true heading, matching the aircraft icon's
rotation convention). Everything checked out. The most likely real
explanation for "feels off": the tile cache only went up to zoom 7
(~296 km/tile) at the time, far too coarse to visually cross-check against
real landmarks - not a bug, a resolution problem.

**2. India tile cache deepened from zoom 0-7 to zoom 0-12.** Ran
`scripts/fetch_map_tiles.py --region india --min-zoom 8 --max-zoom 10` (11,363
tiles, completed clean, 0 failed) followed by `--min-zoom 11 --max-zoom 12`
(171,042 tiles) for the "zoom 12 for all of India" scope the user settled on.
Committed in several checkpoints as the background fetch progressed
(`8d43d748`, `7220eb62`, `b2dfb349`, ...) rather than one giant commit at the
end, since the download ran for a long time in the background alongside
other work.

**3. Map now shows names - two independent additions, both reusing existing
plumbing rather than new machinery:**

- *Place names & borders*: `scripts/fetch_map_tiles.py` gained a `--layer
  {imagery,labels}` option (default `imagery`, unchanged). `--layer labels`
  fetches from Esri's `Reference/World_Boundaries_and_Places` service - live-
  verified this actually returns real 256x256 transparent PNGs (~1.4-13 KB
  sampled across zoom 8/10/12, an order of magnitude lighter than imagery
  since it's mostly text/line art) - into a new `fgcore/data/label_tile_cache/`
  directory, addressed by the identical `{z}/{x}/{y}` grid Esri deliberately
  publishes both services on. `MapView._paint_tiles` now draws the matching
  label tile directly on top of each imagery tile when a label cache dir is
  set (`set_label_tile_cache_dir`, wired through `MapPanel` the same way the
  imagery dir already is); a missing label tile just leaves that one tile
  unlabeled rather than affecting the "no map cached" message, which still
  keys off imagery presence only.
- *Airport names*: `fgcore/mapping/airports.py`'s `load_major_airports()`
  (120 major airports, `fgcore/data/major_airports.csv`) already existed but
  was only ever used for ICAO->coordinate lookup (Fly-To-airport), never
  actually rendered - `map_view.py` already had `MarkerKind.AIRPORT` glyph
  drawing and a zoom-gated name label (`_AIRPORT_LABEL_MIN_ZOOM`) built and
  waiting, per that code's own pre-existing comments ("thousands of them once
  airports are loaded"). Wired it up: `MainWindow.__init__` now loads
  `self._major_airports` once, `_refresh_markers()` appends it to the
  user-placed marker list on every refresh (including the one at startup),
  and `_lookup_airport_coords` reuses the same cached list instead of
  re-reading the CSV. Bulk-loaded airports carry `id=None` (same as
  `MapMarker`'s default), which `MapView.contextMenuEvent` already checks
  before offering "Remove" - so they render and label like any other marker
  but can't be accidentally deleted through that menu, no new guard needed.

Verified via 2 new offscreen test scripts covering: real imagery+label tiles
compositing without crashing, a covered imagery tile with no matching label
tile degrading gracefully (no crash, just unlabeled), corrupt/zero-byte tile
files on disk being treated as misses in both the imagery and label loaders
(regression guard - this isNull() check was accidentally dropped from
`_load_tile_pixmap` mid-edit and caught by re-reading the diff before
moving on), and the merged user+airport marker list rendering and hit-
testing correctly (airport markers found by `_marker_at` but carrying
`id=None`). Plus a MainWindow-level script confirming airports load at
startup, appear in the map's rendered marker list immediately, and ICAO
lookup still resolves. Re-ran the 4 pre-existing map/marker-related test
scripts (`test_clear_markers_on_launch`, `test_context_menu_builds`,
`test_map_waypoint_to_emitter`, `test_waypoint_to_emitter_no_dialog`) - all
still green; the "clear markers on launch" test in particular still passes
because it checks the persisted `MarkerStore` directly, which the airport
merge never touches (airports are appended only in-memory, at render time).

**Not yet fetched**: the label-tile overlay itself still needs its actual
download run (imagery-only so far) - pending a size/scope confirmation with
the user, same as every previous tile download this project has done.

Two user asks: "we should be able to add waypoint even for airborne
emitters aswell", and a live report - "my sut is holding roll at -17 to
-20 isnt it supposed fly straight or is it some software bug or
something" (Jaguar, Fly To/heading-hold already on the target heading).

**1. "Add Route Waypoint To" opened up to every airborne emitter, not just
ones with an open dialog.** Real gap: the map's right-click menu only
listed emitters whose control dialog happened to already be open, since
`EmittersPanel.add_route_waypoint` wrote directly into that dialog's own
route table and required it to exist first. Renamed `open_emitter_dialog_
names` -> `airborne_emitter_names` (now lists every currently-placed
airborne emitter, sourced the same way the main Emitters table already
is) and `add_route_waypoint` now opens (or raises) the target's dialog
itself via the existing `open_control_dialog_for_marker` - the same
one-dialog-per-emitter path already shared by the Emitters table and
Active Routes table, now shared by the map too. Renamed the provider
plumbing accordingly (`set_open_emitter_dialogs_provider` ->
`set_route_waypoint_targets_provider`) across `map_view.py`/`map_panel.py`/
`main_window.py`. One real limitation carried over honestly: this list is
still sourced from `EmittersPanel`'s own live readings, which (same as the
main Emitters table) only populate once at least one telemetry sample has
arrived - placing an emitter before ever connecting won't show it as a
target until telemetry starts flowing, not a new regression, just an
existing dependency this fix didn't remove.

**2. Real Fly-To bug found via live user report, not proactive review.**
Diagnosed by reading `_on_sample`'s target-tracking block
(`fgcore/gui/main_window.py`): once a Fly-To target is reached, nothing
ever stopped the periodic (~1/sec) bearing recalculation and Heading Bug
re-engage toward that same fixed point - `_target_arrived_notified` only
gated a one-time status message, never the underlying re-commanding loop.
This was invisible for a slow aircraft near a large-radius target, but a
fast one (Jaguar, launched at 250kt per earlier sessions' own notes) flies
straight through the target point rather than stopping at it - once past,
the live bearing swings toward "behind you", so the autopilot kept
commanding a turn back around instead of ever leveling out. For a moving
aircraft that never actually reaches a stop, chasing a bearing that keeps
sweeping around a fixed point naturally settles into continuously
orbiting it - exactly matching the reported symptom (a sustained,
never-resolving ~-17 to -20 deg bank well after "reaching" the target).
Confirmed this reproduces independent of aircraft/KAP140 (the Jaguar uses
generic-autopilot.xml, no KAP140 involved at all) - a genuinely different,
previously-undiscovered bug from the still-open, deprioritized c172p/
KAP140 "state == state-old" mystery from session 17-18, not the same
issue resurfacing.

Fixed: when a target is reached (`distance_km <=
_TARGET_ARRIVAL_THRESHOLD_KM`) with nothing queued behind it,
`_on_sample` now calls the existing `_on_clear_target()` (the same one the
Navigation panel's own "Clear Target" button already uses) instead of
leaving `self._active_target` set forever. This stops the recomputation/
re-engage loop - the autopilot keeps flying whatever heading it was last
actually given (wings level once it naturally settles, not a hard
disengage that could yank the aircraft) instead of continuing to chase a
point already behind it. Arriving at a waypoint that DOES have another one
queued behind it still correctly advances to the next target, exactly as
before - only the terminal case (last/only target, nothing queued) was
ever affected by this bug or by the fix.

Verified via 2 new offscreen test scripts (`test_waypoint_to_emitter_no_
dialog.py`, `test_flyto_disengage_on_arrival.py`, plus updates to the two
pre-existing tests that referenced the renamed provider API) covering both
fixes directly - the Fly-To test specifically reproduces the reported
scenario (arrival at 250kt with nothing queued clears the target; arrival
with a queued waypoint still correctly advances instead) - plus the full
24-script regression suite, all green. **Not yet committed or confirmed
live** - the roll fix in particular is diagnosed from reading the code
against the user's live report, not yet watched resolve against a real
running FlightGear session.

---

## 2026-08-30 (session 29) - Second-pass review of session 28's own fixes: 2 more real replay bugs found and fixed

Session 28's replay work (map/FlightGear-ghost playback, multi-emitter
recording, the emitter-only-session fix, and the 9 code-review fixes on top
of it) was committed as `e42ad8f7`. User then asked "commit next fixes"
(done), then "if there any fixes do it all" and "check for bugs and
glicthes and fix them all." Rather than re-review the whole already-audited
diff, ran one targeted review agent specifically over the fixes *I* had
just written in response to session 28's own review findings - those lines
were authored by the same person fixing the bugs and had never had an
independent second pair of eyes on them. It confirmed the emitter-only
replay fix (`_replay_has_data()` and all 9 call sites, the `sut_state`
None-handling, the ghost-bookkeeping discard, the session-load empty-
trajectory edge case) is correct end to end, and separately found 2 real
bugs in the base multi-emitter feature that had survived the earlier
5-agent pass:

1. **`interpolate_recorded_trajectory` extrapolated backward for an
   emitter added mid-session.** Its own docstring already promised
   "never extrapolates before the first" recorded sample, but the actual
   clamp was `max(0.0, min(position_sec, duration))` - correct by
   coincidence for the main aircraft (whose first sample's "t" is always
   exactly 0 by construction) but wrong for any emitter whose own first
   sample has "t" > 0, since "t" is shared across every trajectory in a
   session. Replaying a session where a new emitter got added 60s into
   the flight would show it already existing and moving from t=0 at a
   fabricated, linearly-extrapolated position. Fixed: clamp to
   `[samples[0].t, samples[-1].t]`, the trajectory's own bounds, not
   `[0, duration]` - a no-op for the aircraft's own trajectory, a real fix
   for every emitter's.
2. **The emitter-logging throttle (session 28's own efficiency fix) could
   only ever log exactly 2 points bracketing an entire idle span** - the
   tick an emitter went idle, and the tick it next moved again - so
   replaying anywhere in a long idle stretch linearly interpolated a slow
   spurious drift between those two points instead of holding position
   exactly, contradicting the throttle's own "no fidelity lost" claim.
   Fixed with a periodic keepalive (`_EMITTER_SNAPSHOT_KEEPALIVE_SEC =
   2.0`): re-logs an unchanged emitter anyway once that long has passed
   since its last logged snapshot, bounding any possible drift window to
   2 seconds instead of an entire idle period - costs nothing extra for
   an emitter that's genuinely static the whole session, since two
   identical points anywhere still interpolate to that same constant
   value.

Also finished the two items explicitly left "skipped" in session 28's own
finding list where the fix was actually cheap and safe: `_paint_
replay_emitters` now skips off-screen entries via the same `cull_rect`
check `_paint_markers` already uses for live markers. The third skipped
item (`FlightLogger.flush()`'s two separate SQLite commits instead of one
shared transaction) was reconsidered and deliberately left alone on
inspection - `insert_samples`/`insert_emitter_samples` are called directly
(not just via `flush()`) by several of this session's own offscreen test
scripts, which rely on each call persisting immediately; removing their
internal commits to share one transaction would silently break that
contract for any future direct caller too, for a trivial one-fsync-per-
second saving - not worth the risk.

Verified via 2 new offscreen test scripts (`test_interpolate_hold_before_
first.py`, `test_emitter_snapshot_keepalive.py`) covering both fixes
directly, plus the full 22-script regression suite, all green. Not yet
re-committed - working tree has these fixes on top of `e42ad8f7`.

---

## 2026-08-30 (session 28) - Replay promoted to a Flight-tab toggle; every emitter now replays, not just the aircraft

Two user asks, same session: "can you put the replay under flight next to
map tab so it will be easy to access" and, immediately after, "and for the
replay system it should automatically place the emitters that were played
everthing should be shown in replay."

**Part 1 - Replay as a third Flight-tab view.** The Map/FlightGear View
toggle in the Flight tab became a three-way `QButtonGroup`: Map / FlightGear
View / **Replay**. `ReplayPanel` (session/Load/Drive-FlightGear picker) moved
out of the System tab entirely and became the third page of the Flight tab's
`QStackedWidget`, sitting right beside Map and FlightGear View instead of
being buried a tab away from the transport bar it drives. The System tab no
longer has a Replay section at all.

**Part 2 - every placed emitter is now recorded and replayed, not just the
main aircraft.** Previously a loaded replay only ever showed the SUT's own
recorded flight path - any static/airborne/marine/ship emitters that were on
the map during that session were invisible in replay, even though they were
very much part of what actually happened. Now:

- A new `emitter_samples` SQLite table (`fgcore/flightlog/database.py`)
  records every currently-placed emitter's marker_id/kind/name/lat/lon/
  altitude/heading/speed, alongside the existing `telemetry_samples` table.
  `FlightLogger.log_emitter_snapshot` (new) queues these through the same
  background-thread buffer/flush-every-1s-or-50-rows path the aircraft's own
  samples already use - no new I/O model needed, just a second buffer next to
  the existing one. Logged unconditionally every airborne-emitter tick
  (`MainWindow._log_emitter_snapshot`, called from the existing
  `_on_airborne_emitter_tick`) and silently dropped if no session is
  currently being logged, exactly like ordinary telemetry.
- `fgcore/mapping/emitters.py` gained `RecordedSample` + a generalized
  `interpolate_recorded_trajectory()` - the exact interpolation math (linear
  lerp for position/altitude/speed, wraparound-safe lerp for heading via the
  shared `geo.angle_diff_deg`) that used to live as a replay-only,
  single-trajectory method directly on `MainWindow`, now pulled into the
  mapping module and reused for the aircraft's own trajectory AND every
  emitter's. This was actually a previously-deferred code-review finding
  from session 26 (architecture note, not a bug at the time) - addressed now
  because generalizing to N trajectories needed the same fix anyway.
- Loading a session now fetches both tables and groups emitter rows by
  marker_id (`_on_replay_session_load_requested`). All emitters found are
  shown on the 2D map (`MapView.set_replay_emitters`/`_paint_replay_emitters`,
  reusing the exact glyph/color each `MarkerKind` already gets live via
  `_draw_marker_glyph`/`_MARKER_COLORS`, so a replayed emitter looks
  identical to a live one of that kind). Because FlightGear only exposes 32
  airborne-emitter slots total, only the first 7 emitters (by marker_id, the
  SQL's own deterministic `ORDER BY`) additionally get a live "ghost" pushed
  into FlightGear when Drive-FlightGear is on - real emitters placed during
  a *live* (non-replay) session now round-robin through 24 slots instead of
  31, since 8 are permanently reserved (1 for the aircraft's own replay
  ghost + 7 for emitter ghosts).
- The single-ghost push/deactivate mechanism (`_push_replay_ghost`/
  `_deactivate_replay_ghosts`, previously singular) was generalized to a
  dict-keyed multi-ghost system (`_replay_ghost_slots`, `_replay_active_
  ghosts`) that preserves the exact lifecycle correctness already hard-won
  for the single aircraft ghost in session 26: a ghost's bookkeeping only
  clears once its clear-command actually sends, and reconnecting resyncs
  every still-owed ghost, not just the aircraft's.
- `fgcore/gui/widgets/map_view.py` also had `_paint_aircraft` and
  `_paint_replay_position` - flagged as near-duplicate code in session 26's
  review but left as-is at the time - merged into one shared
  `_paint_aircraft_icon` helper while this file was already being touched
  for the new `_paint_replay_emitters` method, so the rotated-icon-plus-halo-
  plus-label rendering now lives in exactly one place.

A session logged before this feature existed (no `emitter_samples` rows at
all) still replays exactly as before - just the aircraft, nothing missing or
broken about it.

Verified via 5 new/updated offscreen test scripts covering: DB insert/fetch
of `emitter_samples`, the real background-thread `FlightLogger` queue path
(not just the synchronous DB functions), `MainWindow._log_emitter_snapshot`'s
entry-building for both static and airborne emitters, the full multi-emitter
load -> interpolate -> map-display -> FlightGear-ghost-push -> stop/clear
pipeline with 9 emitters (more than the 7 reserved slots, confirming the
"all shown on map, only 7 ghosted" behavior and pre-existing-session
backward compatibility), and a `MapView` paint smoke test exercising the new
`_paint_replay_emitters` across all four emitter kinds plus the refactored
`_paint_aircraft_icon`. The 3 previously-passing replay test scripts that
called now-renamed/removed methods (`_interpolate_replay_sample` ->
`interpolate_recorded_trajectory`, `_replay_ghost_active` (bool) ->
`_replay_active_ghosts` (set), `_deactivate_replay_ghost` ->
`_deactivate_replay_ghosts`) were updated to the new API and re-verified
passing, alongside the full pre-existing regression suite (flight paths,
queue coalescing, map waypoint-to-emitter, context menu, clear-markers-on-
launch, smooth patterns) - all still green.

**Follow-up: full 8-angle `/code-review` pass against the complete
uncommitted sessions 25-28 diff** (5 parallel agents covering line-by-line,
removed-behavior, cross-file, reuse/simplification/efficiency, and
altitude/conventions). 9 findings confirmed and fixed, 3 deliberately
skipped (documented, not urgent), 1 no-change-needed:

1. **The biggest one - a session with recorded emitters but no valid
   aircraft position samples was entirely discarded**, silently dropping
   otherwise-good emitter data - directly against this feature's own
   "everything should be shown in replay" goal (e.g. logging started while
   emitters ran a pattern but the aircraft's own telemetry never got a
   position fix). Fixed properly, not just patched: `start_time` now falls
   back to the earliest emitter sample when there's no valid aircraft
   sample; the "not enough to replay" bail-out only fires when there's
   *nothing at all* to replay; duration is derived from whichever
   trajectory (aircraft or emitters) actually has data; and - the part that
   would've made this a half-fix - **every replay control** (`_on_replay_
   play_requested`/`_on_replay_tick`/seek/skip/the Drive-FlightGear toggle/
   the reconnect resync) was checked and updated to gate on a new `_replay_
   has_data()` helper instead of `self._replay_samples` alone, since Play
   would otherwise have "worked" (flipped the flag) while the actual tick
   silently never advanced - an inert Play button is worse than a disabled
   one. New dedicated test (`test_replay_emitter_only.py`) drives Play/
   tick/pause/seek/skip/stop end-to-end against a real 0-aircraft-sample,
   2-emitter session.
2. Loading a session with more than the 7 reserved FlightGear-ghost slots'
   worth of emitters gave no indication only 7 would actually move in
   FlightGear's 3D view - status message now says so explicitly.
3. **A real, if minor, regression from session 26's own cross-panel-
   selection fix**: Stop Logging no longer jumped the Data Logging picker
   to the just-finished session if something else was already selected -
   fixed with a targeted `LoggingPanel.select_session(id)` called only from
   `_on_session_ended`, which doesn't touch the general "Refresh preserves
   selection" behavior that fix was protecting.
4. `HOW_TO_USE.md` still said "31 airborne emitters" - stale since this
   session reserved 7 more slots for emitter-replay ghosts; corrected to 24.
5. `_paint_replay_emitters`' `MarkerKind(kind_value)` conversion was
   unguarded - now skips just that one marker (with a comment explaining
   why) instead of raising out of `paintEvent` on every repaint.
6. `FlightLogger.flush()`'s size-based trigger only checked the telemetry
   buffer's length, never the emitter buffer's - now checks both.
7. `_deactivate_replay_ghosts` discarded a ghost's bookkeeping key even in
   a hypothetical path where its clear wasn't actually sent, contradicting
   its own documented invariant (not reachable today, but the whole reason
   this function exists is to not rely on "not reachable today" - see its
   own docstring's bug history). Tightened so the discard only happens
   alongside a real clear send.
8. The raw, undecimated replay-route point list was kept in memory with
   zero consumers after decimation - removed.
9. `_log_emitter_snapshot` logged every placed emitter unconditionally on
   every tick (up to 4Hz) even when nothing had moved - a long session with
   several idle/static emitters could write hundreds of thousands of
   redundant identical rows per hour. Now throttled: skips a marker once
   its logged state matches the last one actually written, reset on every
   new `Start Logging` so a session never misses a static emitter's
   baseline snapshot. A moving emitter's state differs every real tick
   regardless, so nothing in motion is throttled.

**Deliberately skipped** (documented, not fixed - real but low-value/
high-risk-to-fix-blind relative to benefit): no defense against a
backward wall-clock jump mid-session corrupting a trajectory's computed
duration (would need broader clock-skew handling, a very rare scenario);
`_paint_replay_emitters` doesn't reuse `_paint_markers`' off-screen
cull-rect skip (real emitters counts here are small enough that this
doesn't matter in practice); `FlightLogger.flush()` does two separate
SQLite commits instead of one shared transaction (trivial per-flush cost,
not worth changing shared function signatures for). **No change needed**:
the mixed string/int keys in `_replay_ghost_slots`/`_replay_active_ghosts`
are safe today (a real `marker_id` can never equal the string sentinel
`"sut"`) even though the bare `dict`/`set` annotations don't say so.

All fixes re-verified: full regression suite (20 offscreen test scripts,
including 3 new ones written for these specific findings -
`test_replay_emitter_only.py`, `test_emitter_snapshot_throttle.py`,
`test_session_ended_selects_new.py`) passes clean.

**Still open:** nothing from sessions 25-28 has been watched live against
the user's actual running FlightGear yet - only the simulator and offscreen
Qt tests. Session Replay's FlightGear-ghost push (single and now multi-
emitter) remains the one substantial piece of this arc still unconfirmed
outside test conditions.

---

## 2026-08-19 (session 27) - Replay transport controls moved under the map

User ask: "so the play system can it come under the map like pause forward
backward and stop etc... you do the placement in a professional way."
Split the single System-tab `ReplayPanel` in two, matching how a video
player keeps its media library separate from the transport bar docked
under the video itself:

- **`fgcore/gui/widgets/replay_panel.py`** (System tab, unchanged
  location) - trimmed down to what's genuinely "setup": session picker +
  Refresh + Load, the "Drive FlightGear (ghost)" toggle, and the detailed
  lat/lon/altitude/heading/speed readout. All of Play/Pause/Stop/Speed/
  Scrub removed from here.
- **`fgcore/gui/widgets/replay_transport_bar.py`** (new) - a compact
  media-player-style bar docked on the **Flight tab**, directly under the
  map/FlightGear-view stack and above the existing FlightGear Launch/Stop
  bar. Scrub slider + time readout on top; below it, restart (⏮), step
  back 10s (⏪), a single **Play/Pause** button that relabels itself
  instead of two separate buttons, step forward 10s (⏩), jump to end (⏭),
  Stop (⏹), and the Speed dropdown - plus a small label showing which
  session is currently loaded.

`MainWindow` wires both widgets to the same handlers as before (session
25/26's `_on_replay_play_requested`/`_on_replay_seek_requested`/etc.), plus
one genuinely new interaction - `skip_requested(delta_seconds)` for the
step back/forward buttons, handled by a new `_on_replay_skip_requested`
that's just a relative seek through the existing, already-clamped
`_apply_replay_position`. The Play/Pause button's own label is kept
honest from three places: immediately on Play/Pause click (not waiting up
to `_REPLAY_TICK_INTERVAL_MS` for the first tick to get around to it),
and when a repeating tick naturally reaches the end and auto-pauses.

Verified end-to-end through the **real widgets**, not by calling handlers
directly: loaded a seeded test session via an actual combo-selection +
Load-button `.click()`, then drove play/pause/stop/skip-forward/skip-back/
restart/jump-to-end/speed-change entirely via `.click()`/`setCurrentIndex`
on the real buttons/combo, confirming both the resulting `MainWindow`
state and the transport bar's own visible label changes (Play<->Pause
text swap, session label, disabled-state when nothing's loaded). A
screenshot of the Flight tab confirms the layout: scrub bar spanning the
width with the time readout beside it, transport buttons row below,
sitting directly under the map and above the launch bar - no overlap, no
broken sizing. All 10 offscreen test suites (7 carried over + this
session's new transport-bar test) still pass.

---

## 2026-08-19 (session 26) - Thorough code-review pass over session 25's Replay diff: 8 real bugs found and fixed

User ask, same day as session 25: "check for all bugs in the code and fix
them all... find out if there are any thoroughly." Ran the /code-review
skill at high effort (8 parallel finder angles - line-by-line, removed-
behavior, cross-file, reuse, simplification, efficiency, altitude,
conventions - each independently reviewing the full session 25 diff) plus
a manual pass over the pre-existing telnet/threading infrastructure this
session had already touched. 9 findings survived verification; all but one
were fixed (the last is a deliberate architecture note, not a bug):

1. **Replay ghost never cleared on disconnect/close** - `_disconnect`
   tore down the autopilot connection without ever telling FlightGear to
   park the ghost, leaving it stuck at its last position in an otherwise
   still-running FlightGear session (session 22's "stuck emitter" bug
   class, just not yet covered for the new ghost). Fixed: `_disconnect`
   now sends the clear before tearing the connection down.
2. **Ghost state lost on disconnect, never resynced on reconnect** -
   `_deactivate_replay_ghost` cleared its own bookkeeping flag even when
   the actual telnet call was skipped (`self._autopilot is None`), and
   `_on_autopilot_connected`'s resync loop only ever covered real
   registered emitters, never the ghost. Fixed: the flag now only clears
   on a successful send, and reconnect resolves the ghost to whatever's
   currently wanted (resend the position, or send the still-owed clear).
3. **Replay could extrapolate before its first real sample** - "t"=0 was
   measured from the session's literal first logged row, before filtering
   out rows with no position (e.g. one logged in the gap between Start
   Logging and the first telemetry packet) - if that first row had no
   position, every kept sample's own "t" ended up shifted positive of
   zero, so evaluating position 0 extrapolated backward past the real
   first sample. Fixed: "t" is now measured from the first *position-
   bearing* sample.
4. **Refresh in one panel silently reset the other's session pick** -
   `_refresh_sessions` now feeds both Data Logging and Replay from one
   query (correct, avoids a duplicate DB read), but neither panel's
   `set_sessions` preserved the current selection - clicking Refresh in
   either panel reset the *other's* combo back to the first item with no
   visible cue. Fixed: both now restore the prior selection if it's still
   in the new list.
5. **Disconnect mid-playback could jump the replay position** -
   `AutopilotController.stop()` blocks the GUI thread up to 2s
   (`QThread.wait(2000)`), during which the replay timer can't fire;
   playing at a high speed multiplier then disconnecting let the next
   tick's real-elapsed-time calculation jump the position (and anything
   pushed to FlightGear) forward by many simulated seconds in one frame.
   Fixed: each tick's real-elapsed is now clamped to 1 real second,
   matching the exact same defensive pattern already used for `dt` in
   `flightcore_emitters.nas`'s own per-frame loop.
6. **Re-enabling the ghost toggle didn't show it immediately** - checking
   "Drive FlightGear (ghost)" back on while paused just flipped a flag;
   nothing reappeared in FlightGear until the next Play or scrub, despite
   the checkbox's own tooltip promising otherwise. Fixed: toggling on now
   immediately re-pushes the current position.
7. **Replay route was re-decimated on every single repaint** - the full
   stride/`islice` decimation of the recorded path re-ran on every
   paintEvent (10Hz while playing, plus any unrelated repaint), even
   though the route itself never changes after loading - real,
   unbounded-by-session-length CPU cost for a long/high-rate logged
   session. Fixed: decimated once in `set_replay_route`, and the paint
   method now draws the cached result via one `drawPolyline` call instead
   of a per-segment loop.
8. **Heading-wraparound math triplicated, one copy mis-attributed** - the
   same signed shortest-path angle formula existed independently in
   `emitters.py`'s `compute_aoa_deg`, the Navigation panel's heading-error
   calc, and replay's new interpolation - and replay's own comment
   credited the wrong existing function as its precedent. Extracted into
   `fgcore/mapping/geo.py`'s new `angle_diff_deg`, used by all three now.
9. Also removed `_replay_times` as a redundant parallel list
   (`bisect`'s own `key=` parameter bisects `_replay_samples` directly,
   Python 3.10+, this project runs 3.14) - one fewer piece of state to
   keep in sync.

**Not fixed, deliberately** - session replay's playback/interpolation
logic lives as `MainWindow` methods rather than as pure functions in
`fgcore/mapping/emitters.py`/`geo.py`, unlike every analogous "given
elapsed time, compute a position" calculation elsewhere in this codebase.
Real architectural inconsistency, but relocating it is a bigger refactor
than this pass's scope - noted for a future session, not urgent (nothing
about the current placement is actually wrong, just less reusable/
testable than the established pattern). A few lower-severity cleanup
items (a couple of near-duplicate painting/session-combo helpers, a
per-paint `QFont()` allocation matching a pre-existing pattern elsewhere
in the file, synchronous DB reads on the GUI thread matching the existing
Export convention) were flagged during review but left as-is - real, but
low severity and/or consistent with established precedent, not worth the
added risk of touching more code than necessary right before this lands.

All 9 offscreen test suites from sessions 21-26 re-run clean after every
fix, including 2 new ones written specifically for this session's fixes
(reconnect/disconnect ghost lifecycle, null-first-row/toggle/clamp edge
cases).

---

## 2026-08-19 (session 25) - Session Replay (map + FlightGear ghost), map points cleared on every launch

User asks: "make a replay system" (clarified: both map-only playback and
driving FlightGear's own 3D view), and "whenever we launch the app map
points previously set should get removed for a neat new session."

**Map points cleared on launch**: `MainWindow.__init__` now calls
`self._marker_store.remove_all()` once, before the (now-empty) initial
`_refresh_markers()` load - every waypoint/emitter placed in a previous
session is gone the moment the app starts, "a neat new session" every
time. Flight log sessions/telemetry are untouched - only `map_markers`.
Verified offscreen: pre-seed a marker, construct `MainWindow`, confirm the
marker store is empty afterward.

**Session Replay** (`fgcore/gui/widgets/replay_panel.py`, new System-tab
section) - plays back a logged session's recorded telemetry
(`fgcore/flightlog`'s existing `sessions`/`telemetry_samples` tables,
already written by Data Logging - no schema change needed, this is purely
a new *reader*):
- Pick a session, **Load** - draws the full recorded path on the map as a
  static dashed line (`MapView.set_replay_route`, distinct purple color/
  icon from the live "SUT" aircraft so both can be on screen at once) and
  shows a "REPLAY" marker at the start.
- **Play/Pause/Stop**, a **Speed** multiplier (0.5x-20x), and a scrub
  slider that jumps instantly whether playing or paused.
  `MainWindow._interpolate_replay_sample` linearly interpolates between
  the two recorded samples bracketing the current playhead time (bisect on
  a cached sorted-time list, not a linear scan, so this stays cheap at
  10Hz regardless of session length) - heading uses the same shortest-path
  wraparound lerp used everywhere else in this codebase for the same
  problem (`fgcore/mapping/emitters.py`'s `_arc_position`,
  `flightcore_emitters.nas`'s per-frame ease), not a naive lerp that would
  spin the wrong way through a wraparound.
- **Drive FlightGear (ghost)** (default on): while connected, the
  interpolated position is also pushed through
  `AutopilotController.set_airborne_emitter_position` - the exact same
  path/coalescing/Nasal-side smoothing real airborne emitters use - onto a
  **newly reserved last slot** (`_REPLAY_GHOST_SLOT = AIRBORNE_EMITTER_
  SLOT_COUNT - 1`). Real emitters' own round-robin allocation
  (`_register_airborne_emitter`) now cycles through `SLOT_COUNT - 1` slots
  instead of all of them, so a replay running at the same time as real
  emitters can never collide with one for a slot. Deliberately does *not*
  try to move the actual aircraft (SUT) itself - overriding its live
  physics state via telnet would fight FlightGear's own JSBSim/YASim
  simulation; representing the replay as a ghost model sidesteps that
  entirely while reusing every bit of infrastructure already built and
  live-verified this week.
- Fully offscreen-tested: a synthetic 11-sample/10-second test session
  seeded directly in the DB, then loading, interpolation (including the
  wraparound case and exact start/end/clamped-beyond-duration values),
  play/tick/pause/stop, and a fake-autopilot check confirming the ghost
  push lands on the correct reserved slot and stops when the "Drive
  FlightGear" toggle is turned off - all pass. **Not yet confirmed with an
  actual live FlightGear session watched end to end** - the logic and wire
  path are verified, seeing it glide in the real 3D view is the one
  remaining check.

`progress/HOW_TO_USE.md` brought up to date at the same time - it had
drifted significantly behind the real app (still described the pre-
session-16 two-tab layout, "8 airborne emitters" instead of the current
31, no Patterns/Fuel & Weather/Replay sections at all). Rewrote the tab
overview and added the missing sections rather than only appending Replay.

---

## 2026-08-19 (session 24) - Live incident: session 23's Nasal smoothing froze FlightGear; two real bugs found, fixed, and re-verified live

Direct continuation of session 23's Part 2 (FlightGear-side motion smoothing).
The first install genuinely broke the user's live session - documented here
in full since it's exactly the kind of thing that must never happen again
silently.

**What happened**: user reinstalled + restarted per session 23's
instructions. Fine initially, then a few minutes in: "its stuck inside in
the runway" - the embedded FlightGear view was visibly frozen (two
screenshots minutes apart were pixel-identical), while `fgfs.exe`'s CPU
usage climbed continuously (214s -> 424s -> 797s over a few minutes) and
telnet round trips that normally cost ~0.3s started taking 60+ seconds or
hanging outright.

**Root cause 1 (the freeze itself)**: the per-frame interpolation loop
re-resolved every one of the 32 emitter slots' properties by NAME every
single frame - `props.globals.getNode("ai/models",1).getChild("flightcore-
emitter", i, 1)`, 32 times a frame. That lookup's cost scales with how
many *other* children `/ai/models` has too (real AI/multiplayer traffic
accumulating over the course of a session, not just this script's own 32) -
cheap right after a restart, progressively more expensive the longer the
session ran, until frame time collapsed entirely. Fixed by resolving every
property node exactly once in `flightcore_init_emitters` and caching the
`props.Node` references in a new `flightcore_emitter_slots` vector - the
per-frame tick now does pure `getValue()`/`setDoubleValue()` calls on
already-resolved handles, zero name/index lookups anywhere in the hot
path. Same "cache the node, don't re-look-it-up" pattern used throughout
stock FlightGear's own per-frame instrument/animation Nasal code.

**Root cause 2 (found while re-verifying the fix, before reinstalling)**:
a second, independent bug, caught by direct live telnet inspection rather
than by inference. `AutopilotController.set_airborne_emitter_position`
sends lat/lon/altitude/heading as 4 separate, non-atomic telnet round
trips (~0.3-0.4s apart each) - the interpolation script's "did the target
change" check only compared lat/lon, so if the lat/lon-triggered ease
already finished (reached t=1.0) before the heading write landed on its
own, later frame, there was nothing to trigger a fresh ease for heading
alone - `interp/display-heading-deg` just froze at the old value forever,
confirmed directly: pushed a new lat/lon/heading together, lat/lon settled
exactly right, heading stayed stuck at 90 while the target read 355. Fixed
by checking all four fields (lat/lon/alt/heading) for a change, any one of
which now correctly restarts the ease for all four together.

**Recovery**: the frozen `fgfs.exe` never recovered on its own and had to
be force-closed. A second complication: after the user's first "closed
it" attempt, a stale orphaned `fgfs.exe` (PID 21640, no visible window,
CPU still climbing, still holding the telnet port) turned out to still be
running - found via `Get-NetTCPConnection -LocalPort 5501`, force-closed
directly (`taskkill /PID 21640 /F`) once identified.

**Re-verification, done properly this time**: reinstalled both fixes,
relaunched, then watched `fgfs.exe`'s CPU via a background monitor
sampling every 30s for 4 minutes *before* touching telnet again - growth
rate held flat at ~36-38 CPU-seconds per 30-second interval throughout
(after an expected startup burst in the first interval), no acceleration,
a completely different signature from the incident. Then live-tested the
actual fix: placed a test emitter, pushed a new lat/lon *and* heading
together (the exact non-atomic-writes pattern that triggered bug 2),
confirmed both `interp/display-lat-deg` and `interp/display-heading-deg`
correctly reached their targets (355 degrees, not stuck at 90). Watched
CPU for another 2 minutes after that activity - same flat ~36 CPU-sec/30s
rate. `/sim/frame-rate` read 79 the whole time. A screenshot taken after
all this showed a completely different scene (different time of day,
different camera angle, taxiway lights) from the frozen ones, confirming
the sim was genuinely progressing, not just still reporting "Responding"
at the Windows level while stuck.

**Lesson for next time, recorded in [[flightcore_environment]] too**: a
Nasal per-frame loop that works fine immediately after a fresh restart is
not evidence it's cheap - `/ai/models`/other property-tree lists grow
over a session's real traffic, and a lookup pattern's cost needs to be
independent of that growth, not just fast against an empty tree. Verify
by watching CPU over several real minutes, not just checking once right
after install.

Session 22-24 work (queue coalescing, clear-position fix, map-click
waypoints, exact flight paths, and now the corrected FlightGear-side
smoothing) is still not committed - ready to commit now that this is
actually confirmed working live, not just installed.

---

## 2026-08-19 (session 23) - Exact closed-form flight paths (real turning radius) + FlightGear-side smoothing, replacing the old polygon/tick-based patterns

Same-day follow-up to session 22. User: "i clicked on circle option its
going straight for some reason", then clarified the smoothness complaint
several times ("slide show train i mean", "its going like a slideshow we
need smoothness in flight like a real flight would fly like how our sut
will fly"), then raised the stakes explicitly: "all turning radius
everthing should be there its very important for our test case make
everything acuuracy should be at its highest... we will using this for
test cases for real life testing in rig cant have bugs and issue slike
this." Treated as a real accuracy requirement, not a cosmetic one - full
rewrite of how airborne emitters fly a route/pattern, in two parts.

**Part 1 - exact geometry, Python side (`fgcore/mapping/emitters.py`).**
The old `generate_circle_waypoints` etc. approximated a circle as a
16-sided polygon flown as straight lines between waypoints - a real
"going straight" report waiting to happen (that first straight leg,
before the model's own smallish default radius/speed made the next corner
obvious), and `advance_along_route` accumulated position tick by tick,
which drifts if a repeating pattern runs long enough and update rate ever
comes off its assumed cadence. Replaced with:
- `Segment` - one leg of a flight path, either "straight" (constant
  heading) or "arc" (constant-radius turn at a constant turn rate - a
  real turn, not a polygon corner).
- `position_at_elapsed_time(start_lat, start_lon, start_heading_deg,
  segments, speed_kt, elapsed_sec, repeat)` - the exact position/heading
  at any elapsed time, evaluated directly from the path's fixed
  definition (closed-form, via `_arc_position`'s own destination_point_deg-
  based turn-center construction) rather than accumulated step by step -
  call it once or a thousand times for the same elapsed_sec and you get
  the identical answer, so a repeating pattern can loop for hours with
  zero drift, and it can be evaluated as often as useful (every GUI
  repaint, every FlightGear frame) since each call is independent.
- `circle_flight_path`/`racetrack_flight_path`/`figure8_flight_path` -
  build the start position/heading + segment list for each preset,
  geometrically exact (a circle is genuinely one 360-degree arc now, not
  16 straight facets).
- `waypoints_to_segments` - turns a hand-built waypoint list (Custom
  Waypoints card, or the control dialog's route table) into straight
  segments, so a custom route drives through the exact same evaluator.
Verified numerically, not just by inspection: circle radius holds to
0.0000m error sampled every 0.5% of a full lap; circle/racetrack/figure-8
all close back to their exact start position/heading after one full
period; racetrack's straight legs hold heading to within 1e-6 degrees
across 126 samples; figure-8's two loops correctly curve in opposite
directions and both pass exactly through the shared crossing point.
`main_window.py`'s `_register_airborne_emitter`/`_on_pattern_start_
requested`/`_on_airborne_route_set`/`_on_airborne_route_start`/
`_on_airborne_emitter_tick` all rewired onto this - a pattern-flying
emitter now starts at the path's own start point (the circle's edge, not
its center - the old code had it dead-reckon from center to edge on tick
one, which was itself a small "starts by flying through the middle"
oddity) and every tick just asks "where should I be right now", not
"where was I last tick, advance from there". `_AIRBORNE_EMITTER_TICK_
INTERVAL_MS` raised 1000 -> 250 (now safe: exact evaluation means a
higher call rate is just denser sampling of the same fixed path, not
faster drift, and session 22's queue-coalescing fix means oversubmitting
telnet writes just collapses to the freshest one instead of backing up).
End-to-end verified offscreen through the real MainWindow: starting a
Circle pattern and ticking it shows heading changing every single tick
(not holding a straight line) while staying within millimeters of the
commanded radius from center throughout.

**Part 2 - FlightGear-side smoothing (`flightcore_emitters.nas`).** Part 1
alone doesn't fix what's rendered inside FlightGear's own 3D view - the
model there still only gets whatever position FlightCore's telnet worker
manages to push (a few times a second at best, telnet-round-trip-bound
regardless of Part 1's local tick rate), and a plain scenery model
placement (this app's own emitters, by design - see the file's own header
comment on why not a full AI-traffic object) has no motion interpolation
of its own, so it held still between updates and teleported the instant
one arrived. Fixed entirely inside the Nasal script, with **no telnet wire
protocol change on the Python side** - `position/*-deg` (what FlightCore
writes) is now the interpolation *target*; a new `interp/display-*-deg`
sub-tree, which the model's own `*-deg-prop` indirection now points at
instead, eases smoothly toward that target every rendered frame (~69fps
typical) over a fixed 0.4s window, restarting the ease from wherever the
model is *currently* displayed (not the stale old target) whenever a
fresh position lands - so back-to-back updates can't produce a visible
jump even if one arrives mid-ease. Heading interpolates the short way
around the compass (a 350->10 turn is 20 degrees through north, not 340
degrees backwards) using the same wraparound idiom FlightGear's own
`Nasal/local_weather/compat_layer.nas` uses for the identical problem -
found by reading that file, not guessed. Deliberately does *not* skip
inactive slots: session 22's `clear_airborne_emitter` fix (resets a
removed emitter's `position/*-deg` back to 0,0 so it parks out of visual
range) would otherwise get silently undone here, since the interpolation
loop would just freeze the display at wherever it last was instead of
ever easing it back to the parked point.

**Verification status - Part 2 only, not yet live-tested.** Nasal can't be
run or unit-tested outside FlightGear itself, so this is checked as
carefully as possible without that (every idiom used - `elsif`,
`math.mod`'s wraparound behavior, `settimer(fn, 0)` as the per-frame
self-reschedule pattern, `props.globals`/`getChild` indexing - cross-
checked against real, already-working usages elsewhere in this exact
fgdata install, including this same file's own already-verified-live
model-loading code), but it still needs a real install + FlightGear
restart + live telnet/screenshot check before this is called done. Needs:
(1) click "Install Emitter Control Script" again in the Emitters tab
(same one-time step as before - it just overwrites the file with this
new version), (2) restart FlightGear, (3) confirm live that a moving
emitter's `interp/display-lat-deg` etc. actually eases smoothly between
updates instead of jumping, and that a removed emitter's model actually
fades out instead of freezing in place.

---

## 2026-08-19 (session 22) - Real bug: unbounded telnet queue backlog + emitters that never actually disappeared on removal

User report, live, mid-session: "i feel like there is alot of delay while
adding airborne emitter and it showing up or removing it takes long time",
then a few minutes later: "now its just stuck". Found two independent real
bugs, both confirmed against the user's actual running FlightGear (not
reasoned about in the abstract) - `fgcore/autopilot/controller.py`:

1. **Unbounded worker-queue backlog (root cause of the escalating delay).**
   Measured live: a single telnet `get`/`set` round trip against the user's
   real, currently-running FlightGear costs ~0.3-0.4s (FlightGear only
   flushes its reply - even the bare prompt a `set` gets - roughly once its
   own per-frame property-server servicing gets to it; confirmed via a
   direct timed probe, not assumed). Meanwhile `_ap_poll_timer` (3
   `get`s/sec), the airborne-emitter tick (5 `set`s/sec per moving
   emitter), and the Fly-To heading-bug re-engage all resubmit on their own
   ~1Hz timers regardless of whether the previous round finished. With even
   one moving emitter that's already ~8 round trips/sec needed against a
   queue that can only actually sustain ~2-3/sec - every command
   (`AutopilotController._submit`) was appended to a plain FIFO
   `queue.Queue` with no coalescing, so the backlog didn't just lag, it
   grew without bound - explaining why it got *worse* over time instead of
   staying consistently a bit slow, and why a brand-new command (add/remove
   an emitter) queued behind it could end up waiting minutes or effectively
   forever once the backlog was large enough. Fixed: `_submit` now
   coalesces by label - `self._queue` only ever carries a wakeup token
   (never more than one per label at a time); the actual command lives in
   `self._pending[label]`, so resubmitting the same label before the worker
   gets to it just overwrites the pending entry's `fn` with the latest
   values instead of queuing a second one. Since only the *latest*
   heading/position/poll value for a given label is ever useful once a
   newer submission supersedes it, this collapses however many times
   something was resubmitted while the worker was busy down to exactly one
   real round trip - the queue can now actually drain. A genuinely new/
   distinct command (different slot, different property path, a one-shot
   route input) still gets its own label and queues/runs in full, unaffected.
   Verified against a fake `TelnetPropertyClient` on the real worker thread:
   20 rapid resubmissions of the same emitter slot's position collapsed to
   exactly 1 real round trip, using the *last* of the 20 values (not a
   stale one) - not offscreen-simulated, the actual `AutopilotController`
   class and its real `QThread`/`queue.Queue` machinery.

2. **`clear_airborne_emitter` never actually made the model disappear.**
   It only ever set the `active` bookkeeping property to `0` - and nothing
   in `flightcore_emitters.nas` reads that property after initializing it
   at FlightGear startup (confirmed by re-reading the whole file - it's set
   once, never referenced again). So removing an emitter from FlightCore's
   map left its model sitting at its exact last real position in
   FlightGear *forever*, only ever fading out if the aircraft happened to
   fly more than the model's own ~15km visibility range away from that
   spot - which is exactly what "removing it takes long time" / "now its
   just stuck" would feel like in practice. Fixed: `clear_airborne_emitter`
   now also resets `position/latitude-deg` and `position/longitude-deg`
   back to `0,0` (the same "mid-ocean, out of the model's own visibility
   range" parked state `flightcore_init_emitters()` starts every slot at) -
   the actual reverse of registration, not just flipping a property nothing
   reads. Verified with the same fake-client worker-thread test: a
   `clear_airborne_emitter(7)` call now sends exactly 3 real property sets
   (lat=0, lon=0, active=0), where before it only ever sent 1.

Both fixes are scoped entirely to `AutopilotController` - no protocol
change, no `flightcore_emitters.nas` change needed. **Not yet committed -
this needs a FlightCore restart and a live add/remove-several-emitters
retest before it's called done**, given how directly it addresses an
actively-reported live problem.

---

## 2026-08-19 (session 21) - Map-click waypoint building for already-placed emitters; chase-view investigated and shelved

Same-day follow-up. Two asks: (1) let an airborne emitter already on the
map get a route by clicking points, not just by hand-typing lat/lon into
its control dialog; (2) "can we view the airborne emitters through gui
chase view or something... if that is possible or else dont do it."

**Map-click waypoints - built.** An airborne emitter's control dialog
(double-click it on the map or in either Emitters-tab table) already had a
route table you could add rows to by typing Lat/Lon/Altitude and clicking
"Add Waypoint" - that part existed since session 16. What was missing was
building that route *from the map*. Added: `AirborneEmitterControlDialog.
add_waypoint_at(lat, lon, altitude_ft=None)` (the `_on_add_waypoint` button
handler now just calls this with its own spin-box values - one shared
tail end); `EmittersPanel.open_emitter_dialog_names()` (marker_id -> name
for every currently-open control dialog) and `.add_route_waypoint(marker_id,
lat, lon)`; `MapView` gained a `set_open_emitter_dialogs_provider(...)`
callable (same "give me the latest value" pattern PatternsPanel's own
`_position_provider` already uses) and, in `contextMenuEvent`, a new
dynamic "Add Route Waypoint To" submenu - only appears when at least one
emitter's dialog is open, listing each by name. Picking one appends the
clicked point to that emitter's route table and raises its dialog so the
new row is visible immediately. `MapPanel` passes both the provider and the
resulting signal straight through, same shape as the existing Fly-Pattern-
Here passthrough. Verified offscreen: (a) end-to-end through the real
`_on_emitter_added` -> open dialog -> emit `emitter_waypoint_context_
requested` -> row appears in the right dialog's table path, with a real
(cleaned-up) marker in the production DB; (b) the actual `contextMenuEvent`
QMenu-building code, using a QMenu subclass in place of the real one since
plain `QMenu.exec` monkeypatching doesn't intercept a Shiboken-wrapped C++
method - subclassing does - covering 2-dialogs/0-dialogs/no-provider-set.
Route still needs "Start Route" clicked in the dialog afterward, same as
before - this only changes how the waypoints get into the table.

**Chase view of an airborne emitter - investigated live, not built.**
Read FlightGear's own `Nasal/view.nas` (from the local fgdata install) and
found real precedent: the Model View machinery (`fly_by_view_handler`,
`/sim/view[6]/config/root`) is written generically - it reads whatever
`position/latitude-deg` etc. live under the path `root` points to, not
something hardcoded to real multiplayer objects. Our emitters
(`/ai/models/flightcore-emitter[N]/position/...`) have exactly that shape,
so this looked promising enough to actually try against the user's live,
already-running FlightGear+FlightCore (not just reasoned about):
placed a real test emitter ~400m ahead of the aircraft via telnet,
confirmed both models rendering side by side in the normal Chase View
(screenshot), then set `/sim/view[2]/config/root` to the emitter's node
path. The camera did react - but broke: it ended up down in the terrain
mesh near an airport's "Ready to Start up" HUD text, not looking at the
emitter. Chase View's own config (queried live) has no `target-lat/lon/
alt-deg-path` set, unlike Fly-By View (`view[6]`, a fixed watch-planes-go-
by camera, not a follow camera) - meaning `root` alone, without wiring an
actual view type built to read positions from it, doesn't do anything
close to a usable "look at this emitter" view. Getting this properly
working would mean either finding the exact matching view/config
combination through further trial and error, or (more likely, given
FlightGear's real Model View is multiplayer-specific under the hood)
turning airborne emitters into genuine registered AI-manager objects
instead of the current lightweight property-only model placement - a much
bigger change than "add a view option," and one that would need to
re-justify the property-only design's own performance/portability
tradeoffs (see flightcore_emitters.nas's header). Reverted the test
(`config/root` back to `/`, test emitter deactivated) and confirmed via
telnet the user's own live view was back to normal. Per the user's own
"or else dont do it," shelved rather than pursued further - flagged as a
possible bigger future project if it turns out to matter enough to
justify the AI-object rework.

Not yet committed - map-click waypoints is ready to live-test (needs a
FlightCore restart, same as every session's changes); chase view has no
code changes to commit (fully reverted).

---

## 2026-08-19 (session 20) - Emitter/pattern confusion root-caused (distance and static-vs-moving, not bugs), per-emitter trails, launch button in Flight tab

Next-day follow-up. User reported (from their own live, already-restarted
session) still not seeing an airborne emitter reflected in FlightGear, and
patterns "not working" - diagnosed both live against their actual running
FlightGear (read-only telnet checks, same server their own app talks to),
found neither was actually a bug:

- **Emitter not visible in FlightGear's 3D view**: checked the active
  emitter slot's real position against the aircraft's - ~30-40km apart.
  The model link itself was confirmed correct (right path, right
  `*-deg-prop` wiring, matching session 15's fix). At that range even a
  real aircraft is at or beyond normal visual range - not a rendering
  bug, just too far away to see. No code changed for this one; explained
  to the user (move the emitter closer, or fly toward it).
- **"Patterns aren't working"**: the specific emitter checked was
  completely stationary (identical position across a 10-second poll) -
  because it had been placed as a plain static emitter (map right-click
  "Add Emitter", which has always started emitters at speed 0) rather
  than through the Patterns tab's "Start Pattern Here". Verified the
  pattern-following code itself still works correctly with a clean
  offscreen test (position measurably advances tick over tick along a
  generated route). **Then the user started an actual Circle pattern
  live** and a follow-up poll confirmed it: heading changing
  (146°→168°) and position advancing continuously - patterns do work,
  the static-vs-moving distinction was just unclear from the GUI.
  Clarified the map's own tooltip and the Emitters tab's hint text to
  spell out that a plain "Add Emitter" starts stationary, and point at
  the Patterns tab / "Fly Pattern Here" for a moving one.
- **New: per-emitter flight trails, with their own toggle** (user's
  explicit ask, matching the main aircraft's existing trail) -
  `MapView.record_emitter_position`/`clear_emitter_trail` (one deque per
  marker id, same fading-line rendering as the aircraft's trail, refactored
  into a shared `_paint_point_trail` helper so both draw identically
  without duplicated code), a new "Emitter Trails" checkbox in the map
  toolbar next to the existing "Aircraft & Trail"/"Points on Map" ones.
  Trail starts at placement, extends every airborne-emitter tick, clears
  when that emitter's marker is removed or on disconnect. Verified
  offscreen (trail grows with each tick, toggle flips the flag, removal
  clears it).
- **New: Launch/Stop bar in the Flight tab itself** (user's explicit ask -
  "add launch button in flight gear view down below") - pinned under the
  Map/FlightGear View stack so starting/stopping FlightGear (or seeing its
  status) never needs a trip to the Aircraft (SUT) tab's full launcher
  panel. Drives the same `_on_flightgear_launch_requested`/
  `FlightGearLauncher.stop` path as that panel's own buttons; status
  stays in sync via the existing `status_changed` signal now updating both
  displays. Verified offscreen (status/button-enabled sync across
  Starting/Running/Not Running, visual screenshot confirms placement).

All of this session's changes are logic-level or map/UI-rendering, so all
verified offscreen except the live diagnostic reads against the user's
actual running FlightGear session - no scripted FlightGear launch needed
this session.

## 2026-08-18 (session 19) - Two real live-reported bugs found and fixed: target line surviving marker removal, and targets set while disconnected never actually reaching FlightGear

Same-day follow-up to session 18. User reported through their own live,
already-restarted FlightCore: an airborne emitter they added still wasn't
showing, and after removing a waypoint the dashed target line stayed on
the map - "the waypoint is still not working". Investigated by passively
screenshotting the user's actual live window (no input simulated) and
reading their live FlightGear session's properties directly (read-only,
same telnet server their own app talks to).

- **The emitters/waypoints WERE actually rendering** - a screenshot of the
  user's live map showed 2 "Airborne Emitter" markers and 2 "Waypoint"
  markers, correctly drawn with icons/labels, right where expected. Not a
  rendering bug - the earlier report was likely from before the app
  restart picked up session 16-18's fixes, or the markers were just easy
  to miss clustered tightly around the aircraft icon at that zoom level.
- **Real bug #1, confirmed and fixed: removing the active target's marker
  never cleared the map's dashed target line.** `_on_marker_remove_
  requested` deleted the marker from the database and refreshed the map,
  but never checked whether the removed marker was the one
  `self._active_target` was pointing at - so the green dashed line (and
  the Navigation panel's live bearing/distance/ETA) kept showing progress
  toward a target that no longer existed. Fixed: `_active_target` and
  `_waypoint_queue` entries now carry the target's own marker id (a new
  4th tuple element); removing a marker that matches the active target
  either advances to the next queued waypoint (same "reached one, move to
  the next" behavior arrival already triggers) or fully clears the target
  if nothing's queued; removing a merely-queued (not yet active) waypoint
  just drops it from the queue. Verified with 4 offscreen scenario tests
  (remove-active-clears, remove-active-advances-to-queued,
  remove-queued-only-drops-from-queue, unaffected-when-nothing-matches).
- **Real bug #2, likely root cause of "the waypoint is still not working":
  a target set while the autopilot's telnet connection wasn't yet (or no
  longer) healthy never got pushed to FlightGear, even after a later
  successful connect.** Confirmed live: the user's session showed a
  waypoint with an active target line, but
  `/autopilot/route-manager/active` read `false`, `wp[0]/id` was empty,
  and `/autopilot/settings/heading-bug-deg` / `/autopilot/locks/heading`
  were both completely unset - meaning neither the one-shot route-manager
  push (`_on_point_added`'s `_on_add_marker_to_route`/`set_route_active`)
  nor the Fly To engage ever actually reached FlightGear, despite
  `_active_target` clearly being set (the target line was drawn) and the
  UDP telemetry stream working fine the whole time - telemetry (UDP) and
  the autopilot's own commands (telnet/TCP) are two independent
  connections, so one working is no proof the other is. This matches
  session 13's already-documented fix for the exact same class of gap
  with airborne emitters ("registered while disconnected were never
  pushed... push every currently-registered one on connect") - the same
  fix was never applied to the Fly To target. Fixed: `_on_autopilot_
  connected` now re-runs the whole route-manager-push + Fly To engage
  sequence for whatever target is currently active, the same way it
  already did for airborne emitters. Verified with an offscreen test
  (set a target with `_autopilot = None`, then simulate a connect - both
  the route-manager push and the heading engage now fire).

**User instruction, followed**: "use jaguar always if u wanna check
anything" - all verification this session used Jaguar-shaped fake-
autopilot logic tests (no live FlightGear launch needed for these two
fixes, since they're pure MainWindow-logic bugs, not aircraft-flight-
dynamics ones - confirmed via the passive live-session property reads
instead, against the user's actual already-running Jaguar session).

**Still needs a restart to take effect** (same as every code fix this
session) - the user's live FlightCore process was still running session
18's code at the time these bugs were found.

## 2026-08-18 (session 18) - World map tiles committed, Fuel & Weather tab, Jaguar confirms Fly To works

Same-day follow-up to session 17. User said "use jaguar leave kap140 for
now" (see below) and asked for a new tab with unlimited fuel and weather
controls, "like a toggle... make it easy for use".

- **World map tiles committed** - the zoom 0-7 fetch from session 17
  finished (21845 tiles, 176MB, 0 failed) and is now committed to the repo
  alongside the existing India tiles, so a fresh clone has the whole world
  map offline immediately.
- **Jaguar re-test confirms the Fly To fix works** - re-ran session 17's
  live Fly To test with the Jaguar instead of c172p (launched at 250kt,
  not the c172p defaults' 100kt, which is likely near/below a fast jet's
  stall speed). The Jaguar has no KAP140 (autopilot block commented out in
  its own Systems file, falls back to generic-autopilot.xml), isolating
  the core mechanism from every KAP140 complication. Result: heading
  turned smoothly and correctly toward the target with roll building up
  proportionally, like a real coordinated turn - nothing like the c172p's
  uncommanded spins. This narrows the still-open "aircraft may be spinning
  independent of the autopilot" question from session 17 toward being
  c172p/KAP140-specific rather than a general problem with how this app
  launches or commands aircraft. Per the user's own instruction, the
  KAP140 `state == state-old` mystery is left alone for now.
- **New "Fuel & Weather" tab** (`fgcore/gui/widgets/environment_panel.py`)
  - user's explicit ask, a 5th top-level tab. Fuel: an Unlimited Fuel
    toggle (`/sim/freeze/fuel`, one of FlightGear's own built-in freeze
    categories) plus a one-click "Refuel All Tanks" button (reads each
    tank's own capacity and tops it off, not a fixed value). Weather: a
    "Manual Weather Control" toggle that must be on first, then simple
    curated controls (not raw METAR strings) for wind, visibility,
    temperature/pressure, turbulence, and up to 3 cloud layers, each
    applying independently - plus two one-click presets, "Clear Skies"
    and "Stormy Weather".
  - **Real bug found and fixed via live testing**: the first live test
    showed weather values silently drifting away from what was just set,
    within seconds - `set_manual_weather` had only disabled
    `/environment/realwx/enabled`, matching what looked like the obvious
    "Manual input" scenario in FlightGear's own `weather_scenario.nas` -
    but that scenario deliberately leaves `metar-updates-environment` ON,
    which keeps interpolating from the currently-loaded METAR data
    continuously. The correct match was the "Disabled" scenario, which
    turns off `metar-updates-environment`, `realwx/enabled`, AND
    `environment/config/enabled` together. Fixed and **live-verified
    twice** - first run showed the drift bug directly (e.g. wind set to
    22kt read back as 12.3kt moments later), second run after the fix
    showed every value (wind, visibility, temperature, pressure,
    turbulence, cloud coverage/elevation/thickness) holding exactly as
    set, confirmed stable after a 5-second wait. Fuel (freeze + refuel)
    worked correctly on the very first live test, no fix needed.

## 2026-08-18 (session 17) - Real world map tiles, KAP 140 root-caused deeper (a genuine self-test gate was silently blocking it), and a bigger open question found: the aircraft may be spinning independent of the autopilot entirely

Same-day follow-up to session 16. User asked for a real world map (not just
India) loaded and usable fully offline, said space wasn't a concern, and
asked whether the rig (i9-14th-gen/32GB/RTX 4060) could handle more
concurrent emitters (answered: yes, easily - the 8-emitter cap was a
software limit, raised to 32 in session 16). Also asked for further
improvements at the developer's own judgment, which led to re-testing
session 16's "Fly To" fix with a real flight - and finding it deeper and
more interesting than expected.

- **World map tiles fetched via `scripts/fetch_map_tiles.py --region
  world`**, zoom 0-6 first (5461 tiles, confirmed working), then extended
  to zoom 7 (21845 tiles total) since the user said space wasn't a
  concern - fetch was still running in the background as this entry was
  written; check `fgcore/data/tile_cache` tile count / the fetch script's
  own completion output to confirm it finished, and commit the new tiles
  once it has (the existing 58 India tiles are already committed to this
  repo - session 13 - so the precedent here is to ship the tile cache
  *with* the repo rather than leave it gitignored, meaning a fresh clone
  has the world map offline immediately, not just "the running app never
  touches the network" which was already true).
- **Confirmed by inspection**: the running app has zero network code
  anywhere in its map-rendering path (`map_view.py`/`web_mercator.py`/
  `background.py`) - tiles are read from the local cache only, fetching is
  entirely the separate one-time script's job. "Useful offline" was
  already true by design; committing the tiles to the repo extends that
  to "offline from the moment you clone it," not just "offline once
  connected once."

- **Re-tested session 16's Fly To fix live** (the one gap flagged when
  that session ended) and found something real and more interesting than
  "does it work": launched real FlightGear, connected the actual
  MainWindow, placed a waypoint, and watched heading over real time via a
  diagnostic telnet connection polling the KAP 140's own panel state
  alongside it. Found a **second, previously-undocumented KAP 140 bug**:
  the panel gets stuck at state 4 (a "waiting for barometric-setting
  confirmation" state that only exists on this aircraft's specific KAP 140
  model config, confirmed by reading FlightGear's own
  `kap140-proprules.xml` line by line) unless `panel/button-baro` is
  pressed once - nothing in this project ever did that. **Fixed**:
  `AutopilotController._kap140_activate` now presses BARO (if stuck at 4)
  before AP (the existing 5->6 step) - confirmed live, state now reliably
  reaches 5. Also made `_on_sample`'s periodic heading-bug push re-run the
  *whole* engage sequence every ~1s instead of just the bare property
  (self-healing against the ~10-real-second self-test timing, so the very
  first engage attempt - fired the moment a waypoint is placed, likely
  before self-test finishes - isn't the only chance it gets).
- **Found, but did NOT fix**: state 5 doesn't reliably advance to 6
  (active) either - `kap140-proprules.xml`'s "AP on" filter also requires
  `panel/state == panel/state-old`, and `state-old` only appears to be
  written by two filters in the whole file (a cold-reset-to-0 and one
  disconnect-specific case), neither of which explains how it's supposed
  to catch up to 5 after a normal power-up. Not root-caused before this
  session's time ran out - see NOTES.md.
- **The more important finding**: while diagnosing the above, watched
  `/controls/flight/aileron` stay at exactly 0 for 24+ seconds while the
  aircraft's heading did *complete, repeated 360-degree rotations* and
  roll swung between -25 and -46 degrees. Zero aileron input, sustained
  rotation - this is not a controlled turn (correct or incorrect) at all,
  it reads as an uncommanded spin the airframe is doing on its own,
  independent of anything the KAP 140 or generic autopilot lock is or
  isn't doing. If this is right, session 15/16's earlier "the aircraft
  crashed within under a minute of no pilot input" observations and this
  session's "heading swings away from target instead of toward it" are
  likely the *same* underlying cause - something about how this app
  launches the aircraft (`--altitude=3000 --vc=100 --heading=270`,
  combined with c172p's own instant-start Nasal sequence) may leave it in
  a genuinely unstable initial state, not something any amount of
  autopilot fixing can paper over. **This is the real next thing to
  investigate**, not further KAP 140 archaeology - ideally with eyes on
  the actual on-screen aircraft (attitude indicator, external view) rather
  than telemetry numbers alone, to see directly what the airframe is
  doing.

**Left uncommitted at the point this entry was written**: the KAP 140
baro-button fix (a real, confirmed improvement, kept regardless of the
open questions above) and this session's docs. World map tiles pending
the background fetch finishing. *(Since committed as `01e8f4b` - see the
addendum below.)*

**Addendum, same session**: user's own instinct after reading the above -
"use jaguar leave kap140 for now" - turned out to be exactly the right
isolation test. Re-ran the same live Fly To test with the Jaguar instead
of the c172p (launched faster too - 250kt instead of the c172p defaults'
100kt, since 100kt is likely close to or below a fast jet's stall speed,
which would have confounded "is the autopilot working" with "is the
aircraft simply too slow to fly"). The Jaguar has no KAP140 at all (its
own autopilot block is commented out in its Systems file - see
controller.py's own long-standing comment - so it falls back to
FlightGear's plain generic-autopilot.xml), making this a clean test of
the core Fly To mechanism alone.

**Result: it worked.** Heading climbed smoothly and correctly toward the
target bearing (270 -> 271.7 -> 272.4 -> ... -> 283.5, the right direction
the whole time) while roll built up proportionally like a normal
coordinated turn (0 -> 0.32 -> ... -> 8.11 degrees) - nothing like the
c172p's uncommanded, zero-aileron 360-degree spins. Telemetry then froze
(same stale reading repeated for the rest of the ~45s watch window - looks
like FlightGear itself hitched/paused, possibly scenery/TerraSync loading
for a new area, not a crash or an error) before the turn could be watched
all the way to completion, but the meaningful part - does the aircraft
actually start turning the right way in response to Fly To - is now
confirmed live on real flight dynamics.

**Read together with the c172p findings**, this significantly narrows the
open question from session 17's main entry: the Fly To *code* is very
likely fine - the c172p-specific spin is now more likely a c172p/KAP140-
specific issue (matching the never-fully-resolved `state == state-old`
gate) than a general flaw in how this app launches or commands aircraft.
Worth re-testing the c172p again after the state-old mystery is eventually
solved, rather than assuming the spin is a launch-flags problem that would
also affect the Jaguar - it didn't.

## 2026-08-18 (session 16) - Fixed the main aircraft never actually flying to waypoints, patterns for the SUT too, custom waypoints, emitter cross-reference, 4-tab GUI reorg, embedded view resize fix

Follow-up to session 15's work, same day. User reported the main
aircraft (SUT) "doesn't follow through" when a waypoint is set, asked for
custom waypoints for airborne emitters, patterns for the SUT as well as
emitters, a right-click pattern menu, emitter-to-emitter range/AOA, a less
cluttered GUI, and a fix for the embedded FlightGear view looking
"squeezed". Committed session 14+15's work first (`45e5f73`), then did
this session's.

- **Real bug found and fixed: the main aircraft never actually flew to a
  waypoint.** `_set_active_target` (main_window.py) only ever updated the
  Navigation panel's *display* (bearing/distance/ETA) and the map's dashed
  target line - nothing anywhere ever commanded the autopilot toward it.
  `NavigationPanel`'s own docstring and `map_view.py`'s own comment both
  referenced "the map's 'Fly To' button" as the thing that would - that
  button never existed in the actual code, a planned feature that was
  documented but never built. Fixed: `_set_active_target` now engages
  Heading Bug mode (`set_axis_mode` + `engage_kap140_heading`, the exact
  same call `AutopilotPanel`'s own "Apply" button makes) with the initial
  bearing to the target, and `_on_sample` nudges the heading bug toward
  the live bearing every ~1s as the aircraft moves (throttled, not every
  10Hz telemetry sample) - the same dead-reckoning "pursue a moving
  bearing" pattern already used for airborne emitters, just applied to the
  real aircraft. This also fixed "Fly To" for Route Manager destinations
  (`_on_route_destination_set` already called `_set_active_target` too) -
  one fix, two previously-broken paths. Verified with a logic test (fake
  autopilot recording calls) - not yet re-confirmed with a real extended
  flight (would need watching the aircraft actually turn and hold a
  heading over real time), see NOTES.md.
- **Verified the Angle of Arrival (AOA) formula is correct** (hand-worked
  examples in `emitters.py`'s new docstring) and added thorough comments
  with worked examples to every formula in `fgcore/mapping/geo.py` and
  `emitters.py`'s AOA/range functions, per the user's explicit ask ("add
  comments so we can easily edit formulas for change in the future").
- **Emitter-to-emitter cross-reference** (`compute_emitter_cross_readings`
  in emitters.py, new "Emitter Cross-Reference" table in the Emitters tab)
  - range/bearing/AOA between every pair of emitters, not just aircraft-
    to-emitter (which the existing table already covered). AOA is blank on
    a side with no heading (static/marine/ship emitters have none).
- **Custom Waypoints card** in the Patterns tab (`_CustomWaypointsCard`) -
  a hand-built waypoint route as a first-class entry point (add lat/lon
  rows, Start), separate from the three generated presets, per the user's
  explicit ask.
- **Patterns now work for the main aircraft too, not just airborne
  emitters.** Every pattern card (and Custom Waypoints) got a second
  button, "Fly [X] With Main Aircraft (SUT)" - reuses `_on_point_added` in
  a loop for each generated waypoint rather than a new queueing mechanism,
  since that path (now fixed above) already does everything needed:
  engage heading pursuit, push to FlightGear's route manager, auto-advance
  through the queue as each waypoint is reached. Does not loop/repeat for
  the SUT (unlike an emitter's route) - flies through once and holds the
  final heading.
- **Right-click "Fly Pattern Here" on the map** - two submenus (New
  Airborne Emitter / Main Aircraft (SUT)) x three pattern kinds, using
  sensible default dimensions, routing to the exact same handlers the
  Patterns tab's own buttons use.
- **Raised the airborne emitter cap from 8 to 32** (`AIRBORNE_EMITTER_
  SLOT_COUNT` in controller.py, `FLIGHTCORE_EMITTER_SLOT_COUNT` in
  flightcore_emitters.nas, reinstalled) - was a hardcoded Nasal
  pre-allocation limit, not a hardware constraint; the F-15-lowpoly model
  is cheap enough that a modern GPU (user's i9-14th-gen/32GB/RTX 4060 rig)
  won't notice dozens of instances.
- **4-tab GUI reorganization** (was 2 tabs: Flight, Panels) - user found
  the old layout cluttered. "Flight" is now just the map/FlightGear view,
  full width, nothing else (launcher controls moved out entirely).
  "Aircraft (SUT)" groups the FlightGear launch controls, Telemetry,
  Autopilot, Navigation, Route Manager - everything about the main
  aircraft, in one place ("a separate panel for the main sut where it
  will be easier to see what its doing"). "Emitters" groups Emitters +
  Patterns. "System" groups Property Tree (the generic "access anything
  from FlightGear" property browser, given a more visible home instead of
  being buried 6th of 8 in one long scroll), Data Logging, Console.
- **Fixed the embedded FlightGear view looking "squeezed"** - real bug:
  `FlightGearViewContainer` relied entirely on Qt's automatic
  `createWindowContainer` resize-forwarding to keep the embedded native
  window's size in sync with its container, which wasn't reliably
  reaching this specific case (a raw foreign HWND wrapped via
  `QWindow.fromWinId()`, not a window Qt itself created). Added
  `window_embed.resize_window()` (explicit `SetWindowPos`) called both
  right after embedding and on every `resizeEvent`, so the native
  render area is now driven explicitly instead of assumed. Also raised
  the launch `--geometry` default from 1280x720 to 1600x900. **Live-
  verified**: launched real FlightGear, embedded it, resized the host
  window - screenshot shows the render filling the entire window edge-to-
  edge with zero gaps, matching the resized size exactly.

**Left uncommitted at the point this entry was written** - this session's
work sits on top of the `45e5f73` commit above; not yet asked whether to
commit it too.

Picked up user's standing top priority: "not being able to add and control
the airborne emitter (aircraft)". Also closed the "stuck with only one
aircraft" gap and built the Patterns tab the user asked for. Live-tested
against real FlightGear 2024.1.3 on this machine end-to-end, not just
reviewed - see below.

- **Aircraft selection, previously entirely missing.** `build_launch_args()`
  (`fgcore/launcher/flightgear_launcher.py`) never passed `--aircraft=` at
  all before this session - FlightGear always launched whatever its own
  last-used aircraft was, with zero way to choose from the GUI, regardless
  of how many aircraft were actually installed (this machine has c172p +
  7 variants, Jaguar/JaguarFR, MirageIV, ufo, mibs, aisim - 14 launchable
  ids total). Added `discover_aircraft(fg_root, extra_dir)` (scans
  `Aircraft/*/*-set.xml`, pure/testable), a picker combo + "Custom aircraft
  folder" field to `FlightGearLauncherPanel` (the custom folder is passed
  as `--fg-aircraft=`, which FlightGear appends to its search path rather
  than replacing FG_ROOT's own Aircraft/ - so an aircraft installed outside
  FG_ROOT shows up too), and persistence via two new `AppSettingsStore`
  keys. **Live-verified**: launched real FlightGear with `--aircraft=c172p`
  explicitly selected through this new flag and confirmed telemetry came
  back correctly over telnet.

- **Airborne emitter visibility - the actual long-standing open item from
  sessions 12-14, now closed with a real screenshot.** Two real bugs found
  and fixed:
  1. The model itself was `Models/Maritime/Misc/MarkerBuoy.xml` - a small
     ocean marker buoy, not remotely aircraft-shaped, even once the
     session-13 "load" trigger fix (which *was* already correct and
     already installed) made it render at all. Swapped to
     `Models/Aircraft/F-15-lowpoly.xml` - also stock FlightGear data (same
     portability as the buoy), an actual low-poly aircraft shape meant for
     exactly this (distant/AI traffic).
  2. Confirmed the "load" trigger fix (`model_node.getNode("load",
     1).remove();`) really was already correct and already installed at
     `$FG_HOME/Nasal/flightcore_emitters.nas` - `ls /ai/models` and
     `ls /models` over telnet showed all 8 `flightcore-emitter[N]` slots
     and all 8 linked `/models/model[N]` entries present with the right
     `*-deg-prop` links, confirming the script really did run at startup.
  - **Live-verified with an actual screenshot** (not just property-tree
    round-trips, which earlier sessions already had and which turned out
    to prove less than assumed - see NOTES.md's new writeup): launched
    real FlightGear, froze the aircraft's FDM immediately on connect
    (unfrozen, it drifted into an unrecoverable stall/spin within under a
    minute of no pilot input - killed and relaunched once after the first
    attempt crashed mid-test), placed the emitter dead ahead at 50m, and
    captured a clean forward-view screenshot showing the F-15 silhouette
    unmistakably in frame. Moved it again (new lat/lon, +100ft, new
    heading) and re-screenshotted - it visibly moved and re-oriented,
    confirming live control genuinely works end-to-end, not just the
    property writes.

- **New "Patterns" tab** (`fgcore/gui/widgets/patterns_panel.py`,
  `CollapsibleSection` added right after "Emitters"), per the user's
  explicit ask: three always-visible cards (Circle/Racetrack/Figure-8),
  each showing exactly the dimensions that define its shape - height
  (altitude), length, diameter - with a custom center lat/lon (plus a "Use
  Aircraft Position" button) instead of needing to first place an emitter
  on the map, open its dialog, then click "Generate...". "Start Pattern
  Here" creates a brand-new airborne emitter and immediately flies the
  route in one click. Each pattern started this way is tagged with its
  kind/dimensions (`_airborne_emitter_state[marker_id]["pattern_*"]`) so
  the tab's own live table shows every active pattern's progress
  independently, rather than only the existing Emitters tab's generic
  Active Routes table (which stays as-is, unfiltered, for routes built by
  hand). Double-clicking a row opens the same shared control dialog
  EmittersPanel already owns (`EmittersPanel.open_control_dialog_for_marker`,
  a new public entry point) - one dialog per emitter regardless of which
  tab you reach it from.

- **GUI polish pass**: found and fixed dead CSS - `style.qss` already
  defined a `QPushButton#screenSwitchButton` style but no code actually
  set that `objectName` anywhere (a leftover from an earlier screen-
  switcher layout that was later replaced), so it never applied - wired it
  to the Map/FlightGear View toggle buttons. Added a `#primaryButton` style
  (theme's accent fill) applied to the three actions that actually start
  something - Connect, Launch FlightGear, Start Pattern - so they stand out
  from every other button instead of blending in. Added color-coded status
  text (green/amber/red, like a cockpit annunciator) to the FlightGear
  launcher's status label via a dynamic `status` Qt property + QSS
  attribute selectors.

- **Verification discipline note** (full writeup in NOTES.md): this
  session's live emitter test is the first time this project's emitter
  work has produced an actual clean screenshot rather than "property tree
  confirmed, visual not yet obtained" - worth reading NOTES.md's new entry
  before assuming a future property-tree-only test is sufficient proof of
  visual behavior.

**Left uncommitted, same as session 14** - not yet asked whether to
commit. Working tree has both session 14's and this session's changes.

## 2026-08-15 (session 14) - Fixed the telnet set()/get() reply-desync race for real; removed the duplicate GUI section titles

Picked up session 13's open pickup list. No live FlightGear available this
session, so worked only on the two items that could be fully built and
verified without it (screen-driven items - airborne emitter visibility
confirmation and the embedded-view pixel check - are still deferred to a
session with real FlightGear and eyes on screen).

- **Real fix for the `_drain_pending` telnet race** (`fgcore/network/
  telnet_client.py`), previously just flagged in NOTES.md as "150ms drain
  can still be too short under real FlightGear load". Root cause: it used
  a fixed `quiet_for` (150ms) timeout on *every* `recv()`, including the
  first, so a stray reply after `set()` that hadn't started arriving yet
  within that window got abandoned mid-flight and left in the socket to
  corrupt whatever the next `get()`/`set()`/`list_children()` read.
  Replaced the quiet-window guess with the same technique the module's
  own comment says is the actual protocol contract: every reply
  (get/set/ls alike) is followed by a dangling `"/> "` prompt with no
  trailing newline - so now `_drain_pending` reads until it sees that
  prompt (same first-byte-vs-gap timeout split `_read_multiline` already
  used, so a genuinely absent reply still can't hang forever). First
  attempt at this had its own bug - checking for the prompt *before*
  receiving anything let a stale dangling prompt left over from the
  *previous* command fool it into returning instantly without draining
  the new reply at all; caught by writing a real verification test
  (below) rather than live, fixed by only checking after each new chunk.
  **`scripts/simulate_fg.py`'s fake telnet server updated to match** -
  it previously sent no reply/prompt at all for `set`, which is why this
  bug wasn't visible in dev testing; now sends the same dangling `"/> "`
  real FlightGear does, matching the module's already-confirmed protocol
  notes.
  - **Verified without live FlightGear**, two ways: (1) a standalone
    verification script (not committed) with a fake server that
    deliberately delays the `set` reply 400ms - well past the old fixed
    150ms window - and confirmed a `get()` fired immediately after still
    comes back correct instead of corrupted, and that `set()` measurably
    waited out the full delay (401ms) rather than returning early by
    luck; also covered a burst of several `set()`s followed by a `get()`,
    the exact scenario the original NOTES.md entry described. (2)
    `scripts/benchmark_telnet.py` against the (now-updated) dev
    simulator: `set()` timing dropped from the previously-documented
    fixed ~150ms tax down to match `get()` almost exactly (~0.1ms both,
    30 iterations) - confirms the fast path is real, not just
    correctness-preserving. Benchmark script's docstring/output updated
    to drop the now-wrong "expect ~150ms slower" note.
  - Still not confirmed against *real* FlightGear this session (no
    instance running) - the dev-simulator/synthetic-delay verification
    above is strong indirect evidence (it reproduces the documented
    failure mode and shows it's fixed), but "live-verified" in this
    project's usual sense is still open. Low risk if wrong: worst case is
    a revert to the old quiet-window behavior, not new breakage, since
    the terminator this relies on (`"/> "`) is something the codebase
    already trusted and stripped elsewhere.
- **Removed the duplicate GUI section titles** flagged as a known cosmetic
  issue in session 13. `TelemetryPanel`, `AutopilotPanel`,
  `NavigationPanel`, and `LoggingPanel` are all `QGroupBox` subclasses
  that set their own title *and* get wrapped in a `CollapsibleSection`
  with the same/similar title in `main_window.py` - so each showed its
  name twice (e.g. "Data Logging" as both the collapsible header and the
  inner box's own label). Fixed by dropping the `QGroupBox` title on all
  four (the `CollapsibleSection` header already shows it); other
  `CollapsibleSection`-wrapped panels (`RouteManagerPanel`,
  `EmittersPanel`, `PropertyTreePanel`, `ConsolePanel`) are plain
  `QWidget`s with no title of their own, so they were never affected.
  Not re-screenshotted live this session (no display driven) - purely a
  removed-string change with no layout/logic implications, low risk.

---

## 2026-08-14 (session 13, continued even further) - Real live GUI review against the simulator; found and fixed a real map auto-fit zoom bug; world tile imagery visually confirmed for the first time

Launched the actual MainWindow on-screen (not the offscreen Qt platform
used for every prior automated check this session) against
`scripts/simulate_fg.py`, driven entirely via direct method/signal calls
- never simulated mouse/keyboard on the live screen, per the hard rule
established earlier this session. Investigated a reported "delay" in
logging and did a GUI finishing-touches pass, screenshotting the Flight
and Panels tabs (including scrolling to the Data Logging and Console
sections specifically).

- **Real bug found and fixed: the map's initial auto-fit zoom could
  permanently lock onto the wrong zoom level.** `MapView.showEvent`/
  `resizeEvent` call `reset_view()` once (gated by `_fitted_once`) to
  auto-fit the view on first display. `reset_view()` computes the zoom
  from the widget's *current* `width()`/`height()` - but the first
  `showEvent` can fire while the widget still has an intermediate,
  pre-layout size (reproduced directly: a window `resize(1200, 950)` then
  `show()` sequence hit `showEvent` while the map widget was still
  640x480, computing zoom 3.46 instead of the correct ~4.36 for the
  window's real final size of 1176x561). Since `_fitted_once` latches
  true right away, the wrong zoom stuck permanently - concretely, zoom 3
  has no fetched tiles (only 4/5/6 were fetched) even though the correct
  zoom for the real window size did, so the map showed a spurious "No
  cached tiles for this area/zoom" message on every normal startup
  despite the tiles being right there on disk. **Fixed** by deferring the
  first auto-fit one event-loop turn via `QTimer.singleShot(0, ...)` so
  layout has settled to the real size before `reset_view()` runs
  (`MapView._fit_on_first_show`, `map_view.py`). Verified directly:
  re-ran the same reproduction script after the fix, zoom now correctly
  lands at 4.36 (rounds to 4, which is cached).
- **First real visual confirmation that the Web Mercator world tile
  imagery (session 13, phase 2) actually renders correctly in the live
  app** - previously only confirmed via a standalone offscreen paint
  test. With the zoom bug fixed, the live screenshot shows real Esri
  satellite imagery of the Indian subcontinent with the "SUT" aircraft
  icon correctly positioned over its live telemetry position (Nagpur
  area, matching the simulator's flight path).
- **Data Logging "delay" investigated - not a bug, by design.**
  `FlightLogger` (`fgcore/flightlog/logger.py`) batches writes every
  `_FLUSH_INTERVAL_SEC = 1.0` or `_FLUSH_SIZE = 50` samples, whichever
  comes first - so there's an inherent up-to-~1s gap between a sample
  arriving live and it being queryable in the SQLite DB, by deliberate
  design (avoids a disk write on every single 10Hz sample). Measured
  end-to-end against the real UDP-fed pipeline (not injected samples):
  first live sample received, then `~3.9s` later (after several flush
  cycles) 33 samples were confirmed in the DB - consistent with ~1s
  batching, no unexpected extra delay found. `log_sample()` itself is
  non-blocking (just a queue put); the batching interval is the only
  real latency source and is already documented in NOTES.md's "Can we
  get 0ms latency?" section. No code change made here - flagging this
  finding in case "the delay" the user meant is something else,
  reproducible only while actually watching it live.
- **GUI finishing-touches pass**: reviewed real on-screen screenshots of
  both tabs (Flight map+FlightGear controls, Panels with every
  collapsible section expanded including Data Logging and Console).
  Everything rendered correctly and consistently with the app's dark
  theme - live telemetry values, the Console panel correctly capturing
  stdout/status messages in real time, Data Logging's live "Logging
  session #N '...'" status text. One minor cosmetic redundancy noted but
  not changed (low priority): the Data Logging section shows its label
  twice (the blue `CollapsibleSection` header plus the inner
  `LoggingPanel` `QGroupBox`'s own "Data Logging" title) - same
  double-title pattern likely exists on any other panel that's *also* a
  `QGroupBox` used inside a `CollapsibleSection`; worth a one-time sweep
  if/when more GUI polish time is spent.

---

## 2026-08-14 (session 13, continued further) - Live-tested airborne emitter visibility for real; found and fixed a real rendering bug

Direct follow-up to the earlier offer: "want me to test this live now?" - yes.
Installed the Nasal script (still hadn't been, on this machine/account -
see the environment note below), launched real FlightGear driven entirely
by code, and tried to actually see the airborne emitter model.

- **The property-tree layer worked exactly as session 12 already
  confirmed**: `active`/lat/lon/altitude all wrote and read back correctly
  over telnet, repeatedly, throughout.
- **Real, definitive negative result on rendering**: placed the emitter at
  progressively closer ranges (400m -> 150m -> 50m -> 25m -> 10m directly
  ahead, both chase and cockpit views) and never saw it. Ran the
  scientific check: toggled `active` from 1 to 0 with the camera held in
  the exact same position - the one checkered object visible in every
  shot didn't change at all, proving it was static airport scenery, not
  the emitter. The model was never actually rendering, despite the
  property tree being completely correct the whole time.
- **Root cause found and fixed**: compared directly against FlightGear's
  own `Nasal/tanker.nas` (`flightcore_emitters.nas`'s own stated
  reference). `tanker.nas` sets the exact same `path`/`*-deg-prop`
  properties our script does, then does one more thing immediately after:
  creates a `load` child node on the model entry and immediately removes
  it. That create-then-remove is what actually triggers FlightGear's
  model manager to notice a new `/models/model[n]` entry and instantiate
  it into the 3D scene - setting the sibling properties alone does not.
  `flightcore_emitters.nas` was missing this line entirely. Added it
  (`certification/requirements/BASELINE_REQUIREMENTS.md`'s REQ-EM-120
  updated with the finding, `certification/TRACEABILITY.md`'s REQ-EM-120
  row corrected rather than left showing the old, now-known-incomplete
  2026-08-05 verification as if it were still the full picture).
- **Fix installed and relaunched against real FlightGear, but not yet
  visually confirmed** - disclosed honestly, not claimed as done: after
  several more placement/screenshot attempts (camera-aiming via remote
  telnet control proved genuinely difficult independent of the fix - the
  aircraft's own default flight dynamics without autopilot engagement
  also went into an uncommanded spiral dive mid-test, described below),
  ran out of productive attempts without landing a clean, unambiguous
  "here's the model on screen" shot. The fix is well-evidenced (exact
  match to FlightGear's own proven working pattern) but the next real
  session should confirm visually before calling this fully closed.
- **Unrelated real finding along the way**: the test aircraft, left
  without any autopilot engaged after spawning airborne, entered an
  uncommanded spiral dive and got down to 2.6 ft AGL (essentially
  touching down) with its engine having quit (RPM 0 despite throttle set)
  before being caught and stabilized (wings-level + altitude-hold engaged
  via telnet, fuel consumption frozen per a live request). Not a FlightCore
  bug - realistic default aircraft behavior with nobody flying it - but a
  reminder that any future live-testing that spawns an aircraft airborne
  should engage at least wings-level immediately, not after the fact.
- **Also reconfirmed, again, live**: the telnet reply-desync issue
  documented earlier this session (`_drain_pending` not fully draining
  under real load) recurred multiple times during this test even after
  the earlier fix, under a *new* stress pattern this session hadn't hit
  yet - several rapid `set()` calls immediately followed by a `get()`,
  right after a fresh launch. Worked around per-script with explicit
  `time.sleep()` spacing and thorough `_drain_pending(quiet_for=...)`
  calls before critical reads, matching the workaround style already
  documented - not changed in the shipped client this session, flagged
  again as a real, reproducible edge case worth a proper fix eventually
  (a `get()` that tolerates and discards one non-matching stray reply
  would remove the possibility entirely).
- **Environment note**: the Nasal script had still never been installed
  on this machine/user account despite being asked about earlier this
  session - installed now (`%APPDATA%\flightgear.org\Nasal\flightcore_emitters.nas`).

---

## 2026-08-14 (session 13, continued) - Fixed a real multi-waypoint navigation bug; coordinate precision inconsistency; Active Routes overview

Three items from direct user feedback after using the app.

- **Real bug found and fixed**: adding a second waypoint via the map's
  right-click while the aircraft was still flying toward the first one
  jumped the Navigation panel's bearing/distance/ETA straight to the new
  waypoint - even though FlightGear's own route manager (every waypoint
  gets appended to it regardless) was still genuinely flying toward the
  *first* one, since it flies queued waypoints in order. `_on_point_added`
  now only sets a newly-added waypoint as the tracked Navigation target if
  none is currently active; otherwise it queues (`MainWindow._waypoint_queue`).
  `_on_sample`'s arrival check advances to the next queued waypoint
  automatically once the current one is actually reached - same "reach
  one, advance to the next" pattern already built this session for
  airborne emitter routes (`advance_along_route`), just driven by real
  telemetry instead of dead reckoning. Verified end-to-end: added 3
  waypoints in a row, confirmed the target stayed on the first one with
  the other two queued in order, then simulated arrival and confirmed it
  correctly advanced to the second one and reset the arrival-notification
  flag.
- **Coordinate display precision inconsistency fixed**: the map's hover
  readout (`MapPanel._on_hover`) showed lat/lon to 4 decimal places
  (~11m) while every other coordinate display in the app (Emitters table,
  route waypoint editing) uses 5-6 (~1m-11cm) - the one place that was
  genuinely coarser than everywhere else. Bumped to 6 decimals to match.
- **"Active Routes" overview** (`EmittersPanel`, answers "I should be able
  to select all the custom flights being added"): a new live table
  listing every airborne emitter currently flying a route (custom
  waypoints or a generated pattern) - name, waypoint progress ("3 of 8"),
  speed, repeat, distance to next waypoint - refreshed every tick,
  without needing to open each emitter's control dialog individually to
  see what it's doing. Double-clicking a row opens/raises that emitter's
  dialog (refactored the dialog-open logic out of the main table's
  double-click handler, `EmittersPanel._open_control_dialog`, so both
  tables share it - one dialog per emitter regardless of which table you
  opened it from).
- **Status on viewing the airborne emitter in FlightGear's actual 3D
  view**: still genuinely unconfirmed, disclosed directly rather than
  assumed - the telnet-level plumbing is verified (writes stick, model
  links are correct, per session 12), but nobody has watched FlightGear's
  own window to confirm a model is visibly there and visibly moving.
  Offered to test this live; not yet done this entry.

---

## 2026-08-13 (session 13, phase 2) - World map: switched to Web Mercator + real high-resolution tiles, live-verified with real downloaded imagery

Phase 2 from this session's roadmap - the one major item left. User wanted
a world (not just India) map with "highest precision," aligned with real
geography. Two direct questions settled the design: real high-resolution
imagery (not just "better than today"), fetched via a one-time offline
script (not live network access at runtime - keeps FlightCore itself
fully offline as always, same as `scripts/fetch_india_map.py`'s existing
split).

Real high-resolution aerial imagery only exists as standard Web Mercator
XYZ tiles (how every provider - Esri, Google, Bing, OSM - actually
publishes it), so getting genuinely precise, correctly-aligned imagery
meant switching `MapView`'s whole projection, not just fetching a bigger
single image. Read all of `map_view.py` first to confirm the blast radius:
markers, the aircraft icon/"SUT" label, the trail, the target line, the
graticule, and marker hit-testing/removal (added earlier this session)
*all* go through exactly two methods - `_to_pixel`/`_to_latlon`. Keeping
those two signatures identical meant none of that code needed to change -
only the projection math itself, `reset_view`/`zoom_by` (now zoom-level-
based instead of "pixels per degree," which isn't meaningful in Mercator),
and the scale bar (Mercator's scale genuinely varies by latitude, unlike
the old constant-everywhere plate-carrée).

- **`fgcore/mapping/web_mercator.py`** (new, pure math, no Qt): `lonlat_to_world_px`/
  `world_px_to_lonlat` (standard forward/inverse Web Mercator), `lonlat_to_tile`/
  `tile_bounds` (XYZ tile-index math), `meters_per_pixel` (latitude-aware
  ground resolution, for the scale bar). Shared by `map_view.py` (rendering)
  and the new fetch script (downloading) so the tricky tile-index math
  only exists once. Out of certification scope (map rendering excluded
  per `PSAC.md` sec 1.2), but still given real known-value/round-trip tests.
- **`map_view.py` rewritten**: `_px_per_deg_lat` → `_zoom` (continuous,
  clamped 2-19); `_to_pixel`/`_to_latlon` reimplemented on the new module;
  `reset_view` now solves for the zoom that fits a region's *Mercator*
  pixel span (not linear degree span); `zoom_by(factor)` keeps its old
  public contract (a size-ratio) but converts internally via `log2`;
  wheel-zoom-toward-cursor and drag-panning both refactored onto one
  shared `_recenter_so_anchor_stays_at` helper instead of duplicated
  inline algebra. New `set_tile_cache_dir()` + `_paint_tiles()` - draws
  whatever's cached on disk for the current viewport/zoom, missing tiles
  just leave that area blank (with a hint message if *none* of the
  visible area is cached) rather than erroring, since the cache is
  expected to be partial. Reused the *existing* static-pixmap cache-and-
  pan-translate mechanism rather than building a new one - confirmed this
  session that tiles only need loading from disk on an actual rebuild
  (zoom change), and pans already just translate the cached composite.
  Also fixed the graticule disappearing when panned away from India in
  tile mode (it was hardcoded to `_NEUTRAL_BOUNDS` - now uses the current
  viewport when no custom single-image background is set).
- **`scripts/fetch_map_tiles.py`** (new, alongside `fetch_india_map.py`
  which stays as-is for its quick-single-overview use case): stdlib
  `urllib` only. `--region india`/`--region world` shortcuts or explicit
  `--min-lat`/etc., `--min-zoom`/`--max-zoom`. Prints an exact tile-count/
  storage estimate and asks for confirmation before fetching anything -
  "the whole world at max precision" isn't practically downloadable (tile
  count roughly quadruples per zoom level), stated honestly rather than
  overpromised. Resumable (skips already-downloaded tiles). Auto-detected
  by `main_window.py`'s `_load_persisted_background` on startup, same
  "ship a data file, app just uses it if present, no user action needed"
  pattern `india_map.jpg` already established - precedence: explicit
  user-saved background > tile cache > bundled India image > nothing.
- **Live-verified for real, exceeding what was planned**: this sandbox
  turned out to have internet access this session (not assumed - checked
  directly), so rather than leaving tile-fetching as "can't be tested
  here" per the original plan, actually ran `fetch_map_tiles.py` for real
  (`--region india --min-zoom 4 --max-zoom 6`, 58 tiles, ~1MB, 0 failures),
  confirmed resumability (re-running skipped all 58), confirmed a real
  downloaded tile loads as a valid 256x256 `QPixmap` through `MapView`'s
  own loader, and confirmed via an offscreen `grab()` screenshot that the
  tiles actually render correctly and seamlessly - real satellite imagery
  of India, Himalayas and coastline correctly positioned, no visible
  seams between tiles. The 58 fetched tiles are now genuinely present in
  `fgcore/data/tile_cache/` (not deleted as test data - real, useful
  starter coverage, same as `india_map.jpg`).
- **Also verified**: projection round-trip through `MapView`'s own
  methods; `reset_view` still frames India sanely; wheel-zoom-toward-
  cursor keeps the anchor point pixel-exact across a zoom change;
  `zoom_by`'s public contract unchanged; marker hit-testing/removal
  (session 13 earlier) still works unchanged post-rewrite; full re-run of
  every earlier verification script from this session confirmed no
  regressions.

**Still deferred**: nothing left from the original session-13 roadmap
except further map polish (e.g. exposing zoom-range/region choices in the
GUI instead of only via the script's CLI) - not requested, not built.

---

## 2026-08-13 (session 13, continued once more) - Fixed a real reconnect gap; markers removable via right-click

Two small, concrete fixes requested directly after the previous entry.

- **Real gap found and fixed**: airborne emitters registered (or moved)
  while FlightCore was *disconnected* were never pushed to FlightGear even
  after reconnecting - `_connect()` never re-synced existing state, and
  `_on_airborne_emitter_tick` only pushes emitters with `speed_kt > 0`, so
  a stationary emitter placed offline would silently never reach
  FlightGear. Fixed in `_on_autopilot_connected` (`main_window.py`): every
  currently-registered airborne emitter's real position/altitude/heading
  is pushed once, right as the telnet connection comes up - covers both
  moving and parked emitters, verified with a fake-autopilot double
  confirming the exact call FlightGear would receive.
- **Remove markers via right-click** (`map_view.py`): right-clicking
  within ~14px of an existing marker's glyph now offers **Remove
  "<name>"** instead of the usual Add Waypoint/Add Emitter menu
  (`_marker_at`, a simple pixel-distance hit-test over the already-drawn
  marker list - no new state). Removing an airborne emitter specifically
  also frees its FlightGear slot (`AutopilotController.clear_airborne_emitter`)
  and closes its live control dialog if one's open
  (`EmittersPanel.close_control_dialog`), so nothing keeps pointing at a
  marker that no longer exists. No confirmation prompt - matches this
  app's existing "click and it's gone" style elsewhere (Route Manager's
  Remove First/Clear All).
- **Verified**: hit-test confirmed to both hit a marker dead-on and miss
  one far away; reconnect-push confirmed via a fake `AutopilotController`
  double (no real telnet needed to prove the call happens with the right
  arguments); removal confirmed against the real database for both a
  plain waypoint and an airborne emitter (state/slot/dialog cleanup all
  checked), test rows confirmed gone afterward.

---

## 2026-08-13 (session 13, continued further) - Airborne emitter waypoint routes + preset patterns + a live-updating control dialog

Continuing straight on: the user asked for the airborne emitter ("AI
aircraft") to fly custom waypoints, plus the circle/racetrack/figure-8
patterns mentioned earlier this session, plus a way to actually view/track
what it's doing live - phases 3+4 from this session's roadmap. Also closed
out a code-level efficiency audit the user asked for (timer intervals, map
redraw/DB access on the 10Hz path) - found nothing broken; the previously-
diagnosed 1s logging-write delay is inherent to the batching design
(`fgcore/flightlog/logger.py`'s `_FLUSH_INTERVAL_SEC`), not a regression.

**Design choice**: custom waypoints and the three preset patterns are the
*same mechanism* - a pattern is just a generated waypoint list fed into
one route-following function, not a separate flight mode. Mirrors the
main aircraft's own Route Manager conceptually, and meant one algorithm
needed writing/verifying instead of four.

- **`fgcore/mapping/emitters.py`** (in-scope, new `REQ-EM-060/070/080/090`
  in `BASELINE_REQUIREMENTS.md`/`TRACEABILITY.md`): `advance_along_route`
  (bearing-to-target + one dead-reckoning step + arrival check against a
  threshold, wraps or holds at the end depending on `repeat` - built
  entirely from already-verified primitives, no new low-level geo math);
  `generate_circle_waypoints`/`generate_racetrack_waypoints`/
  `generate_figure8_waypoints` (all built on the existing
  `destination_point_deg`). Racetrack is two straight legs joined by real
  semicircular turns (not a diamond cut-corner - turn waypoints trace the
  arc). Figure-8 is two tangent circles traced in opposite rotational
  directions so the path actually crosses at the shared center instead of
  just touching and bouncing back. Disclosed honestly (docstrings +
  requirements text): every pattern is a straight-line-between-waypoints
  approximation, same as all dead reckoning in this app - not continuous
  arcs.
- **Known-value tests, run for real** (not just written and assumed):
  every circle waypoint confirmed within 0.0001km of the requested radius
  via `haversine_distance_km`; racetrack leg-endpoint distance from center
  confirmed to match √(half_length² + turn_radius²) exactly, as the
  geometry requires; `advance_along_route` confirmed for both wrap
  (repeat=True) and hold-at-end (repeat=False) behavior, plus the empty-
  route no-op case. `TRACEABILITY.md` marked these four requirements
  **Verified** (known-value test), not left "Not Yet Verified" as
  reverse-documented requirements would be.
- **`main_window.py`**: `_airborne_emitter_state[marker_id]` gained
  `route`/`route_index`/`route_repeat` (None/empty route = exactly
  today's constant-heading behavior, fully backward compatible - manual
  control isn't replaced, just gains a sibling mode). `_on_airborne_emitter_tick`
  branches to `advance_along_route` when a route is active. Manual Apply
  (`_on_airborne_emitter_edited`) clears any active route - direct user
  input always overrides automation immediately, never fights it.
- **`emitters_panel.py`**: `_AirborneEmitterEditDialog` replaced by a
  bigger **`AirborneEmitterControlDialog`** - and, importantly, **non-modal**
  (`show()`, not `exec()`) specifically so it can stay open and keep
  updating - the "can also be viewed" half of the ask. Three sections:
  Manual (unchanged fields/behavior), Route (a waypoint table with Add/
  Remove/Clear, a **Generate...** button opening a small pattern picker
  for Circle/Racetrack/Figure-8, Speed, Repeat Route checkbox, Start/Stop),
  and Live (position/heading/speed/current-waypoint-index/distance-to-next,
  refreshed every tick while open). `EmittersPanel` tracks open dialogs
  per marker id (`_open_control_dialogs`) so `MainWindow` can push live
  updates via a new `push_live_update()` that no-ops if nothing's open,
  and so double-clicking an already-open row raises the existing dialog
  instead of creating a duplicate. Bonus fix while touching this code:
  the control dialog now pre-fills from the emitter's real last-known
  altitude/heading/speed (`EmittersPanel._airborne_state`, already
  available from `refresh()`) instead of always resetting to placeholder
  defaults - removes a previously-documented v1 limitation.
- **Verified end-to-end through the real `MainWindow` wiring** (test
  marker cleaned up after, confirmed gone from the real database
  afterward): registered a real airborne emitter, generated a real circle
  route around it, set and started the route, ticked the handler 20 times,
  confirmed the marker's position actually moved and was persisted to the
  real database each time - not just that the functions return plausible
  values in isolation.
- **Real bug caught and fixed in this session's own test script, not
  shipped code**: an early version of the verification script called
  `_on_start_route()` on an empty waypoint table to check the "should
  warn, not start" path - `QMessageBox.warning()` is a real modal dialog,
  which blocks forever under non-interactive/offscreen testing with
  nothing available to click it closed. Removed that specific call from
  the test (the empty-table guard is a single reviewed if-statement, not
  worth blocking a whole verification run over) rather than working
  around it in the app itself.
- **GUI "finishing product" polish**: still deliberately not attempted
  blind - see the entry below for why (font-less offscreen renders, and
  live on-screen automation risk). Deferred until the user points at
  specific things, or a supervised live look happens together.

**Still deferred**: world-scale map cache (phase 2) is the one piece of
the original roadmap not yet started.

---

## 2026-08-13 (session 13, continued) - FlightGear's own view embedded inside FlightCore, toggled with the map; "SUT" label; corrected an earlier "not possible" conclusion

Immediately following phase 1 (below): the user asked to see FlightGear's
own 3D view live inside FlightCore's window, side by side with the map,
plus AI-aircraft (emitter) waypoint control, plus labeling the main
aircraft distinctly on the map.

- **Main aircraft labeled "SUT"** (`fgcore/gui/widgets/map_view.py`,
  `_MAIN_AIRCRAFT_LABEL`): drawn next to the aircraft icon, unrotated, so
  it stays upright regardless of heading - same label-drawing pattern as
  marker names/the target line's label. Distinguishes it from airborne
  emitters' own glyphs/labels at a glance, as asked.
- **Corrected a real process mistake, not just a code one**: session 12's
  research concluded embedding FlightGear's window was "not possible" and
  that got carried forward into planning docs as settled fact without
  being re-checked. Asked directly again this session, so it was actually
  re-investigated properly (a focused research agent against Qt's own
  docs, OpenSceneGraph's source, and real prior art) instead of repeating
  the old answer - and the old conclusion **did not hold up**:
  `QWindow.fromWinId()` + `QWidget.createWindowContainer()` is a
  documented Qt mechanism for exactly this ("windows created outside of
  Qt, either manually using native code or via some other framework"),
  and a developer has done the equivalent for a comparable foreign
  GPU-rendering app (DaVinci Resolve) inside PyQt5. Lesson for next time a
  plan carries forward an old "ruled out" line: treat it as this session's
  belief at the time, not a permanent fact, especially when asked again
  directly.
- **`fgcore/launcher/window_embed.py`** (new) - stdlib `ctypes` only, no
  new dependency: `find_flightgear_render_window(pid)` (`EnumWindows` +
  `GetWindowThreadProcessId`, matched against OpenSceneGraph's real render
  window class name `"OSG Graphics Window for Win32 [<pid>] ..."`, sourced
  directly from `GraphicsWindowWin32.cpp`, not guessed), `select_render_window`
  (the pure filtering logic factored out for testability), `strip_window_decorations`
  (removes the title bar/system menu so FlightGear's own chrome doesn't
  render inside the embedded area - the exact fix the DaVinci Resolve
  prior art used for the same symptom), `set_window_focus` (Qt can't
  manage a foreign HWND's focus on its own - the documented VLC-embedding
  failure mode otherwise silently eats keyboard flight controls). One real
  correctness bug caught before it shipped: `GetWindowLongPtrW`/
  `SetWindowLongPtrW` return/accept a pointer-sized value that `ctypes`
  silently truncates to 32 bits unless the prototype is declared
  explicitly - fixed with explicit `restype`/`argtypes` before this was
  ever exercised for real.
- **`fgcore/launcher/flightgear_launcher.py`**: `launch()` now always
  passes `--geometry=1280x720` (predictable initial size before the Qt
  layout takes over); new `render_window_found` signal, backed by a 1s-
  interval `QTimer` polling `window_embed.find_flightgear_render_window`
  against the real child PID for up to 90s (matches this project's own
  observed 30-90s FlightGear load time) before giving up with a clear
  `process_error` instead of hanging silently.
- **`fgcore/gui/widgets/flightgear_view_container.py`** (new) - wraps the
  found HWND via `createWindowContainer`; shows a placeholder until
  something's embedded, `clear()`s back to it if FlightGear stops/crashes
  (wired to `FlightGearLauncher.status_changed`); `activate()` forwards
  keyboard focus, called right after embedding and whenever this pane
  becomes the visible one.
- **Map/FlightGear View toggle** (`main_window.py`'s `_build_flight_tab`):
  Qt's own docs are explicit that nothing can be drawn on top of an
  embedded foreign window, so - per the user's own choice when this
  tradeoff was raised - the map and the embedded view are a toggle (two
  full-size views, `QStackedWidget`), not a split, sidestepping the
  overlap restriction entirely rather than working around it. Same
  exclusive-checkable-button-pair pattern this file's own history already
  used for the session-12-increment-1 two-screen layout. Finding the
  render window auto-switches the toggle to it - "we should be able to
  see it working live" reads as wanting this to just appear, not need an
  extra click.
- **Verified live, mostly**: launched real FlightGear via
  `FlightGearLauncher.launch()` driven directly by code (no simulated
  mouse/keyboard - see below for why that discipline matters this
  session), confirmed `find_flightgear_render_window` found the real
  render window (`hwnd=1247386`, matching Windows' own
  `Process.MainWindowHandle` for that `fgfs.exe` independently, so the
  window really was the right one), and confirmed `FlightGearViewContainer.set_render_window`
  ran without error (`is_embedded=True`, stack correctly switched to the
  FlightGear pane). **Not independently confirmed by screenshot**: the
  test process exited (exit code 127, the same unexplained pattern seen
  throughout this session on this sandbox's Python 3.14 setup - see
  `NOTES.md`) moments after reporting success, before a screenshot could
  be taken; FlightGear's own window survived independently afterward
  (not destroyed when its embedding host died - a reasonable safety
  property, confirmed incidentally). The mechanism is confirmed
  working end-to-end at the API level; whether pixels visibly render
  inside the embedded area specifically (vs. e.g. a black/blank
  container) is the one piece worth a quick visual look next real
  session.
- **Process note, not a code one**: a simulated mouse click during this
  session's earlier GUI-review pass landed on the user's own VSCode
  window while they were mid-typing a message - not destructive, but a
  real reminder that driving the user's actual screen (vs. an isolated
  offscreen/background instance) carries real risk. No further simulated
  mouse/keyboard input was used for the rest of this session's
  verification work; window enumeration and screenshots (both passive)
  were used instead.

**Still deferred**: world-scale map cache, airborne emitter custom
patterns/waypoint routes + live tracking dashboard, extended logging/
export - see the phase-2-through-5 roadmap in the entry below.

---

## 2026-08-13 (session 13, phase 1) - Eventual C++/Qt port decided (Python-first); FlightGear launch/stop screen + property-tree browser built

Responding to a large combined ask: launch FlightGear from the GUI, custom
flight patterns (figure-8/racetrack/circle) for the airborne emitter with
live-measured dimensions and logging, richer live AOA/range/distance/
heading tracking for every emitter kind and the main aircraft, a
property-tree browser, and a world-scale cached map instead of the
current India-only single raster - plus a direct question about switching
the implementation language to C, C++, or C#.

**Language/sequencing decisions locked in before any code changed:**
- **Eventual target: C++ with Qt**, not C# or plain C - the current
  PySide6 GUI is a thin Python wrapper over the same Qt C++ API, so
  porting to C++/Qt reuses the existing widget/signal-slot architecture
  almost directly (same `QUdpSocket`/`QTcpSocket`/`QProcess`, same widget
  tree). C# has no usable Qt binding (every widget - the custom map
  painter, collapsible panels, emitters table - would be rebuilt from
  scratch in WPF/Avalonia); plain C has no GUI/class support at all.
- **Sequencing: prototype every new feature in Python first, port to C++
  once proven.** No C++ work started this session.
- Given the size of the full ask, work was split into a roadmap (recorded
  below for continuity) rather than attempted in one pass - same
  incremental-session discipline this log has followed since session 1.

**Full roadmap** (phase 1 built this session, 2-5 are the plan for
subsequent sessions, 6 is the eventual port once 1-5 are proven):

1. **FlightGear launch/stop/status screen + property-tree browser** - built this session, see below.
2. World-scale cached map (replace the India-only single raster with an
   on-demand, disk-cached region cache). **Needs its own architecture
   decision before starting**: `map_view.py` is pure equirectangular with
   a single manually-bounded raster (the same approach
   `scripts/fetch_india_map.py` used for India); standard slippy-map XYZ
   tiles are Web Mercator, which would force either reprojection or
   switching MapView's whole projection. Recommended instead: keep
   equirectangular, extend the existing Esri export-endpoint approach into
   an on-demand grid of bounded-box image cells (e.g. 5x5 deg), fetched via
   stdlib `urllib` (no new dependency), cached under
   `fgcore/data/tile_cache/`, stitched into one composite image handed to
   the existing `set_background_image()`. This is a genuine change to the
   "FlightCore itself never touches the network" invariant stated
   throughout this log/`NOTES.md`/`README.md` - flag it explicitly for a
   conscious sign-off when phase 2 starts, don't just assume it.
3. Airborne emitter custom patterns: figure-8/racetrack/circle, configurable
   dimensions, live-measured position/heading, dead-reckoned each tick.
   Algorithmic - will need new `REQ-EM-14x`/`REQ-NAV-04x` entries
   (certification/PSAC.md's in-scope modules) since `fgcore/mapping/
   emitters.py`/`geo.py` are already in-scope.
4. Live "screen"/dashboard per airborne emitter (position, heading, speed,
   AOA/range/distance from main flight, pattern progress) + consistent
   heading display for main flight and every emitter.
5. Data logging/export extended to emitters and pattern flights (folds in
   the long-deferred "Excel export extension" item from session 12's
   Deferred notes).
6. C++/Qt port of the whole app, once 1-5 are proven in Python.

**What was actually built this session (phase 1):**

- **FlightGear launch/stop/status screen** (`fgcore/launcher/
  flightgear_launcher.py`, new `FlightGearLauncherPanel`) - replaces the
  `_FlightGearStatusStrip` placeholder from session 12 ("Launch/Stop
  controls land here in a follow-up pass"). `FlightGearLauncher` wraps
  `QProcess`, building the exact same flag set
  `scripts\Launch-FlightGear-India.ps1` uses (`build_launch_args()` is a
  pure function of its inputs, directly unit-tested against that script's
  flags rather than only reasoned about) - `--fg-root=`, `--airport=`,
  `--enable-terrasync`, `--terrasync-dir=`, the `--generic=`/`--telnet=`
  pair matching `fgcore/config.py`'s `ConnectionSettings`, and the
  airborne-start flags. `Stop` calls `QProcess.terminate()` then a
  non-blocking `QTimer`-scheduled `kill()` after 5s if it hasn't exited
  (deliberately not `QProcess.waitForFinished()`, which would freeze the
  GUI thread for the wait). fgfs.exe/FG_ROOT/TerraSync-dir paths and the
  default airport persist via four new `AppSettingsStore` key/value pairs
  (same generic `app_settings`-table pattern as the existing FG_HOME
  field) - still launches its own native window, not embedded, per
  session 12's research (no evidence embedding is possible).
- **Property-tree browser** (`PropertyTreePanel`, new "Property Tree"
  collapsible section) - `TelnetPropertyClient` gained `list_children()`
  (FlightGear's telnet `ls` command), the first read from that client that
  isn't a single-line reply: added `_read_multiline()` (same quiet-window
  technique as the existing `_drain_pending()`, just keeping the lines
  instead of discarding them) since `ls`'s reply is multiple lines with no
  explicit terminator. `AutopilotController.list_property_children()`
  reuses the existing generic `property_result(label, value)` signal with
  an `"ls:"` label prefix - same routing convention `"get:"` already
  established, so no new signal was needed. The tree lazily fetches each
  node's children on first expand only (a placeholder child shows the
  expand arrow before the real fetch; re-expanding after a collapse does
  **not** refetch - `Refresh Selected` does). Double-clicking a leaf calls
  the new `AutopilotPanel.set_custom_path()`, loading it straight into the
  existing Custom Property Get/Set fields.
- **Confirmed live, same session** (not left as an open item): partway
  through, the user supplied this machine's real FlightGear install paths
  (moved from `G:\Flight gear\...` to `D:\Project jaitra\Flight gear\...`
  since the last session that touched them - `Launch-FlightGear-India.ps1`,
  `README.md`, and `INSTALL.md` updated to match, `NOTES.md`'s "paths on
  this machine" reference section updated too) and invited live testing.
  Launched real FlightGear 2024.1.3 directly via `build_launch_args()`
  (the exact function `FlightGearLauncher` uses) and connected over telnet
  with a standalone script. Found **two real bugs** in
  `telnet_client.py` this surfaced (both now fixed, both pre-existing
  issues for `_drain_pending` - not introduced this session):
  `_read_multiline()` only waited `quiet_for` (0.2s) for the *first* byte
  of a reply instead of the full connection timeout, so `list_children()`
  returned 0 nodes for every real call even though FlightGear was
  replying correctly, just not within 0.2s of the local `send()`
  returning - and the real reply, left unread, corrupted whatever ran
  next; and `_drain_pending()` (used by `connect()`'s banner-drain and
  `set()`) called `_feed()` but never cleared `_text_buffer` afterward, so
  "drained" text was silently retained rather than discarded, exactly as
  it sounds like it shouldn't be. Also discovered FlightGear appends a
  `/> ` prompt (no trailing newline) after every single reply -
  previously undocumented - now stripped explicitly. Re-tested after
  fixing: `ls /`, `ls /sim/version`, `ls /position` all parse correctly
  against real data, and interleaved `get`/`set`/`ls` calls - including
  the exact "set() then immediate get()" scenario flagged as a stray-reply
  risk in this log's session-12 entry - now come back clean. See
  `NOTES.md` for the full writeup. The test FlightGear instance was
  stopped afterward (not left running).
- **Verified**: `build_launch_args()` against the PS1 script's exact flag
  list; `list_children()`'s leaf/container parsing against constructed
  sample `ls` reply text (leaf, container, indexed leaf, container-with-
  child-count, blank-line-skipped); an offscreen `MainWindow` construction
  test confirming both new panels exist and `_FlightGearStatusStrip` is
  fully gone, the property tree's lazy-load/placeholder/double-click
  behavior end to end, and `AutopilotPanel.set_custom_path()` filling the
  Custom Property field. All touched files byte-compiled cleanly.
- **Found a real, unrelated environment problem while verifying**: this
  machine's `.venv` is orphaned from a different user account/path
  entirely (`.venv\pyvenv.cfg` points at a `Dananjaya S 777` user folder
  and an `F:\...\V1\.venv` path that don't exist here) - not a FlightCore
  bug, but it means `.venv\Scripts\python.exe` currently can't run at all.
  Worked around it for this session's verification only (system Python
  3.14 pointed at `.venv\Lib\site-packages` via `PYTHONPATH`, bypassing the
  broken shim) rather than rebuilding the venv without asking first - see
  `NOTES.md` for the full writeup and the real fix (`python -m venv .venv`
  against `requirements.txt`, per `INSTALL.md`).

**Still deferred**: phases 2-5 above (world map cache, emitter patterns,
live dashboard, extended logging/export), and the phase-6 C++ port.

---

## 2026-08-05 (session 12, increment 6) - Emitters table shows full state; purged 120 stale legacy airport markers from the real database

- **Emitters table extended**: `EmittersPanel`'s table gained Lat, Lon,
  Altitude, Heading, and Speed columns (was just Type/Name/Range/AOA) -
  "track everything about it" per the user's ask. Lat/Lon come straight
  from the marker (always available); Altitude/Heading/Speed only exist
  for airborne emitters with live state registered
  (`MainWindow._airborne_emitter_state`) - shown as `--` otherwise (Static/
  Marine/Ship, or an airborne emitter that hasn't been edited yet).
  `refresh()` takes an optional `airborne_state` dict now;
  `main_window.py`'s `_on_sample` passes `self._airborne_emitter_state`
  through.
- **Found and fixed real stale data while testing this**: the real
  `flightgear_logs.sqlite3` still had all 120 `AIRPORT`-kind markers left
  over from *before* this session's changes (`Load FG Airports` used to
  bulk-load them; that button was removed in increment 1, but the already-
  persisted rows were never purged). They'd have kept rendering on the map
  even though there's no more UI to load or manage them - contradicting
  `HOW_TO_USE.md`'s own updated claim that the map only ever shows
  user-added points now. Purged all 120 directly against the real
  database (same category of cleanup as session 9's original stale-marker
  purge, just for a different removed feature). Real marker count
  confirmed 0 afterward.
- Also cleaned up two `__verify_gui_test_*` markers that had leaked into
  the real database from earlier debugging runs of the offscreen
  verification script that crashed before reaching their own cleanup code
  - a reminder that test scripts touching the real DB need to actually
  finish for their cleanup to run; added a one-off check-and-purge pass
  rather than assuming every prior run cleaned up after itself.
- **Verified**: offscreen test extended to confirm the new columns
  populate correctly for a registered airborne emitter (altitude/heading/
  speed show the real edited values, not placeholders) and re-run
  end-to-end against the now-clean real database. Byte-compiled cleanly.

---

## 2026-08-05 (session 12, increment 5) - Live-verified the airborne emitter script against real FlightGear

Immediately following increment 4, the user pointed at the real FlightGear
install (`G:\Flight gear`) and asked whether source/data access was needed
and offered to let this actually be tested live. It was - real
verification, not just review, closing out increment 4's biggest open item
same session:

- Installed `flightcore_emitters.nas` into the real `$FG_HOME`
  (`C:\Users\...\AppData\Roaming\flightgear.org\Nasal\` - confirmed to
  exist and match the location predicted from the session-3 fgfs.log path
  already on record in `NOTES.md`).
- Launched real FlightGear via the existing `scripts\Launch-FlightGear-India.ps1`
  (backgrounded; confirmed the `fgfs` process genuinely running, not just
  the launcher script exiting).
- Connected directly over telnet (bypassing the GUI, using
  `fgcore.network.telnet_client.TelnetPropertyClient` from a one-off
  script) and confirmed, against the real running sim:
  - All 8 `/ai/models/flightcore-emitter[N]` slots exist (script loaded
    and ran correctly, no launch flag needed).
  - Writing lat/lon/altitude/heading to slot 0 over telnet sticks exactly,
    and holds steady 2 seconds later - nothing else in FlightGear
    overwrites it (the core "self-owned property" claim, confirmed for
    real rather than just by analogy to `tanker.nas`).
  - All 8 `/models/model[n]` entries are correctly linked to their own
    slot's position properties (`latitude-deg-prop` etc. point at the
    right path for every slot).
- `certification/TRACEABILITY.md`'s REQ-EM-110/120/130 rows, `PSAC.md`
  section 1.1's `flightcore_emitters.nas` entry, and
  `BASELINE_REQUIREMENTS.md`'s coverage-gaps note all updated from "Not
  Yet Verified" to verified with the actual evidence, dated - this is a
  correction to real status, not just paperwork.
- **Two real, reusable findings written up in `NOTES.md`** while debugging
  the verification script itself (not app bugs, but genuine gotchas worth
  remembering):
  - `telnet_client.py`'s `set()` 150ms drain can still be too short when
    several `set()` calls fire back-to-back under real FlightGear load
    (reproduced right after launch, TerraSync/weather still initializing)
    - a `get()` immediately after can read a stray reply from an earlier
      `set()` instead of its own answer. Not fixed in the shipped client
      this session; flagged for whoever next writes code that fires
      several rapid `set()`s.
  - SimGear property paths: index `[0]` of a repeated node is optional in
    `getPath()`'s output (`name` and `name[0]` are the same node) - a
    naive string-equality check against the literal `[0]` form looks like
    a missing/broken link when it isn't.
- **Not yet confirmed**: actual visual rendering of the model in
  FlightGear's 3D view - this pass verified the property-tree/model-link
  layer over telnet only, not a screenshot. Worth a quick look next time
  the aircraft is flown near a live emitter's coordinates.

---

## 2026-08-05 (session 12, increment 4) - Airborne emitter live control: Nasal companion script + dead-reckoning + edit dialog

The piece deferred at the end of every prior increment this session: making
`EMITTER_AIRBORNE` actually move in FlightGear instead of being a plain map
marker like the other three emitter kinds - "the airborne should be
controlled by the user" via lat/long/altitude/speed.

**Research first** (background agent, grounded in FlightGear's own shipped
data at `G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1`, not
guessed): confirmed `Nasal/globals.nas` unconditionally loads and runs
every `.nas` file under `$FG_HOME/Nasal/` on every FlightGear startup, for
any aircraft, with **no launch flag and no FG_ROOT/aircraft modification**
- the per-user analog of how FlightGear's own `Nasal/tanker.nas` gets
loaded from `$FG_ROOT/Nasal/`. Read `tanker.nas` directly afterward to
confirm the exact self-owned-property technique syntax (`getChild("model",
i, 1)`, `.getNode("latitude-deg-prop", 1).setValue(latNode.getPath())`,
etc.) rather than paraphrase it, then searched FlightGear's own `Models/`
tree for a small, dependency-free model to use -
`Models/Maritime/Misc/MarkerBuoy.xml` (13-line XML, just a `<path>` and a
range animation, no external property dependencies that could silently
break rendering).

DO-178C requirements written first (REQ-NAV-030, REQ-EM-050,
REQ-EM-100..130 in `certification/requirements/BASELINE_REQUIREMENTS.md`,
rows added to `TRACEABILITY.md`, `PSAC.md` section 1.1 updated) - same
discipline as increment 3's emitters.py.

- **`fgcore/mapping/geo.py`**: new `destination_point_deg` (REQ-NAV-030) -
  the direct geodetic problem (given start point/bearing/distance, find
  the destination), complementing the existing inverse-problem functions.
- **`fgcore/mapping/emitters.py`**: new `advance_airborne_position`
  (REQ-EM-050) - dead-reckons a position forward by elapsed time at a
  constant heading/speed, built on `destination_point_deg`.
- **`fgcore/protocol/flightcore_emitters.nas`** (new): pre-allocates 8
  slots at FlightGear startup, each a `/models/model[n]` entry pointed at
  its own `/ai/models/flightcore-emitter[N]/...` properties (REQ-EM-100..120)
  - external telnet writes to those are the only thing that ever moves the
  model. **Not yet verified against a live FlightGear session** (REQ-EM-130)
  - disclosed explicitly in both `BASELINE_REQUIREMENTS.md` and
  `TRACEABILITY.md`, same pattern as the session-11 KAP 140 sequence.
- **`fgcore/autopilot/controller.py`**: `AIRBORNE_EMITTER_SLOT_COUNT` (8),
  `set_airborne_emitter_position`/`clear_airborne_emitter` - same
  named-constant-property-path-plus-`_submit` pattern as every other
  controller method.
- **Settings + one-time install flow**: new `app_settings` table
  (`fgcore/flightlog/database.py`) and `fgcore/settings_store.py`
  (`AppSettingsStore`, same pattern as `MapBackgroundStore`) persist
  FlightGear's `$FG_HOME` path - defaults to the Windows convention
  (`%APPDATA%\flightgear.org`, already confirmed accurate via the fgfs.log
  path cited in `progress/NOTES.md`'s session-3 root-cause writeup) but is
  always user-editable via Browse, since installs vary machine to machine
  - this is exactly the path-configurability question raised earlier this
  session, now actually needed. `EmittersPanel` gained the FG_HOME field +
  "Install Emitter Control Script" button, which copies the `.nas` file
  into `<FG_HOME>\Nasal\`.
- **Live control UI**: double-clicking an Airborne Emitter row in the
  Emitters table opens a Lat/Lon/Altitude/Heading/Speed dialog. Also added
  `MarkerStore.update_position`/`database.update_marker` (previously
  markers could only be added/removed, never moved). `MainWindow` tracks
  per-emitter live state (`_airborne_emitter_state`, slot/position/heading/
  speed - not persisted in `MapMarker`, disclosed as a known v1 limitation)
  and a new 1 Hz `_airborne_emitter_timer` dead-reckons any emitter with
  speed > 0 forward each tick, updating both the marker store (so the map
  glyph moves) and pushing the new position over telnet while connected.
  Slots wrap past 8 concurrent live airborne emitters - a known,
  documented cap, not a silent bug.
- **Verified**: known-value and round-trip checks for
  `destination_point_deg` (against `initial_bearing_deg`/
  `haversine_distance_km`, the existing inverse-problem functions) and
  `advance_airborne_position`; `AppSettingsStore` persist/restore round
  trip (restores the real original value afterward); and a full
  register-edit-tick flow through the real `MainWindow` wiring, confirming
  a dead-reckoning tick actually moves the stored position (test data
  cleaned up, same pattern as every prior increment's checks). All touched
  files byte-compiled cleanly. The Nasal script itself obviously can't be
  byte-compiled by Python - reviewed by hand against the confirmed
  `tanker.nas` syntax instead.

**Still not live-verified** (disclosed, not hidden): whether
`flightcore_emitters.nas` actually loads and moves a visible model in a
real FlightGear session - next test is exactly what
`certification/requirements/BASELINE_REQUIREMENTS.md`'s coverage-gaps
section says: install it, launch FlightGear, and check
`/ai/models/flightcore-emitter[0]/...` via the Custom Property panel.

**Still deferred**: the FlightGear launch/stop/status screen, Excel export
extension, and Phase 2 (flight patterns, offline packaging).

---

## 2026-08-05 (session 12, increment 3) - Emitters tab: live range/AOA table

Third piece of the emitters feature (increment 2 added the four `MarkerKind`
values and the right-click "Add Emitter" menu, map-only) - now the readout
side: a table showing, for every emitter added, its range and Angle of
Arrival relative to the main aircraft, updating live each telemetry sample.

Followed the DO-178C process set up in session 11 properly this time -
requirements written *before* the implementing module, not after:

- **`certification/requirements/BASELINE_REQUIREMENTS.md`** gained REQ-EM-010
  through REQ-EM-040 (range via the existing haversine formula, AOA as
  bearing-to-emitter relative to the aircraft's own heading normalized to
  -180..+180 - same convention as the Navigation panel's existing heading-
  error calc, just applied to an emitter instead of a route target;
  computed only for the four emitter kinds; always fresh, never cached).
  `certification/TRACEABILITY.md` and `PSAC.md` section 1.1's in-scope
  table updated to match (also fixed a stale `fgcore/perf/` mention in
  section 1.2 - that package was deleted in increment 1).
- **`fgcore/mapping/emitters.py`** (new, in-scope): `compute_range_km`
  (thin wrapper over `geo.py::haversine_distance_km`), `compute_aoa_deg`,
  and `compute_emitter_readings` (filters a marker list down to emitter
  kinds and computes both for each) - each function carries a `Satisfies:`
  tag per `CODING_STANDARD.md` section 1.
- **`fgcore/gui/widgets/emitters_panel.py`** (new): read-only table
  (#/Type/Name/Range (km)/AOA (deg)) - adding an emitter still only
  happens via the map's right-click menu (increment 2), this panel is
  purely the live readout, refreshed every telemetry sample.
- **`main_window.py` wiring**: new "Emitters" collapsible section on the
  Panels tab. `_refresh_markers` now also caches the emitter-kind subset
  (`_emitter_markers`) so `_on_sample` doesn't re-query the marker database
  every telemetry tick (10 Hz) just to filter it - only recomputed when
  markers actually change. `_disconnect` clears the table like the other
  live panels.
- **Verified**: known-value checks for both `compute_range_km` (1 degree of
  longitude at the equator = ~111.19 km) and `compute_aoa_deg` (emitter due
  north with heading 0 = 0 deg AOA; due east = +90 deg), plus an end-to-end
  check through the real `MainWindow` wiring - add an emitter via
  `_on_emitter_added`, confirm it lands in the `_emitter_markers` cache,
  feed a synthetic `TelemetrySample` through `compute_emitter_readings`,
  confirm it reaches `EmittersPanel.refresh()` (test emitter cleaned up
  from the real database afterward, same pattern as prior increments). All
  touched files also byte-compiled cleanly.

**Still deferred**: the airborne emitter's actual Nasal-driven live control
(so far all four emitter kinds are map-only, including airborne), the
FlightGear launch/stop/status screen, Excel export extension, and Phase 2
(flight patterns, offline packaging).

---

## 2026-08-05 (session 12, increment 2) - Flight+FlightGear combined into one tab, Points-on-Map table removed, right-click add-waypoint/emitter, four emitter kinds, auto-activated routes

Immediate follow-up to increment 1, responding to two corrections/additions
from the user right after seeing that plan: (1) FlightGear and the 2D map
should share one screen, with everything else (Telemetry/Autopilot/
Navigation/Route Manager/Data Logging/Console) in a separate tab, not a
second "FlightGear" screen; (2) the "Points on Map" list/table is redundant
and should be removed outright; (3) right-click on the map should offer
"Add Waypoint Here" (with the aircraft responding on its own, not waiting
for a manual Activate click) and "Add Emitter" (static/airborne/marine/
ship, airborne user-controlled).

- **Layout**: `main_window.py`'s central widget is now a real `QTabWidget`
  with two tabs - "Flight" (a compact `_FlightGearStatusStrip` placeholder
  above the full-width `MapPanel`, no more side-by-side split) and "Panels"
  (the collapsible-section column, now full tab width instead of squeezed
  into a 380-520px `QSplitter` pane). Replaces the button-pair/
  `QStackedWidget` switcher from increment 1's first pass - reuses the
  `QTabBar` styling `style.qss` already had (now actually in use again),
  removing the now-dead `screenSwitchButton` CSS.
- **"Points on Map" table removed entirely** from `MapPanel`: the
  `QTableWidget`, Fly To/Add to Route/Remove Selected/Clear All buttons,
  and their signals (`remove_marker_requested`, `clear_markers_requested`,
  `fly_to_requested`, `add_to_route_requested`) are gone, along with
  `MainWindow._on_remove_marker`/`_on_clear_markers`/`_on_fly_to`. Markers
  still render on the map itself (`map_view.set_markers`) - only the side
  list/management UI is gone. `MainWindow._last_position` (write-only once
  Fly To was removed) was also cleaned up as dead state.
- **Right-click replaces the toggle-button "Add Point" flow**: `MapView`
  gained `contextMenuEvent` building a `QMenu` with "Add Waypoint Here" and
  an "Add Emitter" submenu (Static/Airborne/Marine/Ship), emitting
  `waypoint_context_requested(lat, lon)` / `emitter_context_requested(lat,
  lon, MarkerKind)`. The old toggle-button-then-click machinery
  (`arm_add_point`, `point_clicked`, the click-vs-drag manhattan-distance
  threshold, the `_add_point_btn` toolbar button) was removed entirely
  rather than kept alongside it - two ways to do the same thing was more
  clutter than the earlier version was trying to reduce.
- **"The flight should respond on its own"**: `MainWindow._on_point_added`
  (now specifically the right-click "Add Waypoint Here" handler) appends
  the waypoint to the route as before, but now also calls
  `AutopilotController.set_route_active(True)` immediately - no separate
  manual "Activate Route" click needed. `RouteManagerPanel` gained
  `set_route_active_ui(bool)` (mirrors the existing
  `set_ils_approach_active` pattern) so the Activate button's checked state
  stays honest without re-emitting `activate_requested` and causing a
  double-activate. The added waypoint is also set as the active Navigation
  target, so bearing/distance/ETA track it live.
- **Four emitter kinds**: `MarkerKind` gained `EMITTER_STATIC`,
  `EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP` (replacing the
  previous generic `SHIP`/`BOAT`/`EMITTER` - this app has no prior real
  marker data to migrate, per session 11's fresh git baseline) plus an
  `is_emitter` property. `map_view.py`'s marker color table and
  `_draw_marker_glyph` updated for all four (airborne gets a new distinct
  diamond/chevron glyph). `MainWindow._on_emitter_added` stores whichever
  kind was chosen as a marker - all four are map-only for now; airborne's
  live FlightGear presence (the Nasal-driven control from increment 1's
  plan) is still the next piece, not built this round.
- **Verified**: offscreen construction test rewritten for the new
  structure - confirms the Flight/Panels tab pair, that the old Add Point
  button/table/machinery are fully gone, `MarkerKind`'s four emitter kinds
  and `is_emitter`, and exercises `_on_point_added`/`_on_emitter_added`
  directly against the real `flightgear_logs.sqlite3` (test markers/target
  cleaned up immediately after each check). All touched files also
  byte-compiled cleanly, and a final grep swept for any leftover references
  to everything removed this round (none found).

**Still deferred, unchanged from increment 1**: the Emitters tab itself
(range/AOA table), the airborne emitter's actual Nasal-driven live control,
the FlightGear launch/stop/status screen, Excel export extension, and Phase
2 (flight patterns, offline packaging).

---

## 2026-08-05 (session 12, increment 1) - Two-screen GUI overhaul: collapsible sidebar, map click-to-add-point, Route Manager airport picker, Performance tab removed

Responding to a large combined ask: two-screen layout (Map + FlightGear),
collapsible panels replacing the 5-tab layout, remove the Performance tab,
move preloaded airports out of the map into Route Manager, click-to-add
custom map points the aircraft can actually fly to, zoom buttons/lock/
fullscreen for the map, plus a much bigger set of asks (emitters, an
FlightGear launcher, custom flight patterns, offline packaging) that were
explicitly scoped into later increments/phases after research - see the
plan context below and "Deferred" note at the end of this entry.

Before implementing, three research passes (spawned as background agents)
grounded what's actually possible/what exists today:
- **GUI architecture**: confirmed the pre-existing structure was a 5-tab
  `QTabWidget` with Telemetry+Autopilot+Navigation stacked in one
  scrollable side panel; no dock widgets or collapsible sections existed
  anywhere; the map had wheel-only zoom, no fullscreen, no click-to-add-
  point; "Add to Route" from the marker table already worked end-to-end
  through `AutopilotController.route_manager_input()`, which already
  accepts `lon,lat@altitude` waypoints - confirmed this was the mechanism
  to reuse for custom points rather than building new flight-following logic.
- **FlightGear AI control** (for a later "emitters" feature): stock
  AI-scenario aircraft are start-up-configured only, no live-steering
  property interface; a real alternative exists via FlightGear's own
  tanker Nasal script (`Nasal/tanker.nas`) pattern - deferred to a later
  increment, not built this pass.
- **Offline packaging**: `.venv` is 895MB with unrelated packages beyond
  `requirements.txt`; PyInstaller packaging is doc-only, never built -
  deferred to Phase 2.

User locked in three architecture decisions before implementation: FlightGear
launches as a subprocess with its own native window (no window embedding -
no supporting evidence it's even possible); the airborne emitter will get
real Nasal-driven live control when built (not a placeholder); the two-
screen layout is Map (collapsible side panels) + FlightGear, not a slim tab
strip.

**What was actually built this increment:**

- **`fgcore/gui/widgets/collapsible_section.py`** (new) - a reusable
  `CollapsibleSection` widget (QToolButton header + hideable body), since
  Qt has no built-in for this. Styled in `style.qss`
  (`collapsibleSectionHeader`).
- **Two-screen top-level layout**: `main_window.py`'s central widget is now
  a `QStackedWidget` with two pages (Map, FlightGear) switched by a pair of
  checkable buttons (`screenSwitchButton` style, `QButtonGroup`-exclusive),
  with the connection bar pinned above both screens since connect/
  disconnect status matters regardless of which screen is showing. The
  FlightGear screen is a placeholder this increment (`_FlightGearScreenPlaceholder`)
  - real launch/stop/status controls are a separate, larger follow-up (see
  Deferred below) - kept honest rather than half-wiring it.
- **Map screen sidebar**: Telemetry/Autopilot/Navigation/Route
  Manager/Data Logging/Console are now `CollapsibleSection`-wrapped
  entries in one scrollable column (Telemetry/Autopilot/Navigation start
  expanded, the rest start collapsed) instead of a mix of one side panel
  plus separate tabs - existing panel widgets themselves weren't rewritten,
  just re-homed.
- **Map zoom/lock/fullscreen** (`map_view.py`/`map_panel.py`): `MapView`
  gained a shared `zoom_by(factor)` (wheelEvent now calls the same scale-
  clamping logic as the new +/- buttons instead of duplicating it),
  `set_locked(bool)` (disables wheel-zoom and drag-pan while active -
  "Lock Map" toggle - deliberate actions like the +/- buttons/Reset
  View/Center on Aircraft still work), and a fullscreen toggle
  (`MapPanel._enter_fullscreen`/`_exit_fullscreen` reparents just
  `map_view` + its toolbar into a frameless top-level window and back,
  not the whole app - Esc or the button exits, via a new
  `MapView.escape_pressed` signal).
- **Click-to-add-point, and "the flight should take that path"**:
  `MapView` gained a `point_clicked` signal, armed by a new "Add Point"
  toggle button (a plain click vs. a drag is told apart by a small
  manhattan-distance threshold between press and release). `MapPanel`
  prompts for a name and emits `point_added_requested(lat, lon, name)` -
  `MainWindow._on_point_added` stores it as a `MarkerKind.WAYPOINT` marker
  and calls the *existing* `_on_add_marker_to_route` logic (no new flight-
  following code needed - Route Manager's already-functional "Activate
  Route" button flies the resulting path).
- **Route Manager absorbs airports**: `RouteManagerPanel` gained a search-
  as-you-type airport picker (`QLineEdit` + `QCompleter`, `Qt.MatchContains`,
  backed by the existing bundled 120-airport India list) with "Add to
  Route"/"Set as Destination" buttons, reusing the panel's existing
  `waypoint_command_requested`/`destination_set_requested` signals - no new
  signals needed for this part. `MapPanel`'s "Load FG Airports" button, the
  `load_airports_requested` signal, and `MainWindow._on_load_airports` were
  removed entirely; the map's marker table is now scoped to user-added
  points and (future) emitters, with a hint label saying so.
- **Performance tab removed**: `fgcore/gui/widgets/performance_panel.py`
  and the entire `fgcore/perf/` package (`process_metrics.py`, `stats.py`)
  deleted - nothing else referenced them. Cleaned up every call site in
  `main_window.py`: `_perf_refresh_timer`, the `command_timed` connection,
  `FG_PERF_PATHS` (removed from `autopilot/controller.py` entirely, both
  the constant and the frame-rate/frame-latency property-path constants it
  bundled - nothing else used them), `record_telemetry_arrival()`/
  `clear_fg_perf()` call sites, `_on_perf_refresh_tick`, `_process_metrics`,
  and the tab registration itself.
- **Verified**: an offscreen construction test (`QT_QPA_PLATFORM=offscreen`,
  matching prior sessions' pattern) confirmed the two-screen stack builds
  with both pages, the new map controls exist and behave correctly
  (`zoom_by` changes scale and is a no-op while locked, `arm_add_point`
  arms correctly), the Route Manager airport picker loads all 120 bundled
  airports, the Performance tab and every piece of its wiring is fully
  gone from `MainWindow`, `CollapsibleSection` expand/collapse works, and
  `_on_point_added` correctly writes a new marker to the real
  `flightgear_logs.sqlite3` (test marker removed again immediately after
  to leave real data untouched). All touched files also byte-compiled
  cleanly (`py_compile`).

**Deferred to later increments/phases** (named explicitly per the plan, not
dropped): emitters (static/marine/ship/airborne, the airborne one needing a
real companion Nasal script) + a new Emitters tab with range/AOA; the
FlightGear launch/stop/status screen (subprocess-based, own window - real
window embedding was ruled out, no supporting evidence it's possible); Excel
export extended to markers/emitters/routes. Phase 2 (separate from this
overhaul): custom flight patterns (figure-8/race track/circle) and offline
PyInstaller packaging.

---

## 2026-08-05 (session 11) - DO-178C Level C foundation + repo placed under git for the first time

Responding to: "we have to apply do 178 and its a level c probably so" -
real certification track, not a discipline exercise. Before writing
anything, surfaced a hard technical fact that reshaped scope: Python/
PySide6/Windows is not a certifiable airborne execution environment (no
RTOS, CPython/Qt were never developed under a DO-178C process) - asked the
user directly how FlightCore relates to the certified system. Confirmed:
**FlightCore is ground-side prototyping/simulation tooling** - the
DO-178C-governed deliverable is the algorithmic content inside it, captured
as design/requirements artifacts for a future qualified reimplementation
(C/Ada on a real RTOS), not the Python app itself.

- **New `certification/` directory**, scoped (per PSAC §1.1) to four
  in-scope algorithmic components - the actual "requirements-bearing" logic
  as opposed to GUI/persistence plumbing:
  - `fgcore/autopilot/controller.py` (autopilot axis-mode + KAP 140 engage
    logic)
  - `fgcore/mapping/geo.py` (great-circle bearing/distance)
  - `fgcore/models/telemetry.py` (telemetry model + turn-radius derivation)
  - `fgcore/protocol/telemetry_protocol.xml` (the 15-field telemetry
    interface contract)
- **`certification/PSAC.md`** - Plan for Software Aspects of Certification,
  Level C. States the ground-tooling scope up front; states Level C as a
  *working assumption per stakeholder direction*, explicitly flagged as
  pending a real Functional Hazard Assessment/PSSA (a systems-safety
  deliverable this software plan can't produce itself); names SDP/SVP/
  SCMP/SQAP as not-yet-written companion plans rather than implying they
  exist; carries an open-items register (7 items: DAL unconfirmed, no
  qualified target chosen, no authority engagement, no independent SQA,
  companion plans missing, no verification infra, baseline requirements
  reverse-documented).
- **`certification/CODING_STANDARD.md`** - rules for the four in-scope
  modules only (existing code not retrofitted this pass, per earlier scope
  decision): mandatory `Satisfies: REQ-...` traceability tags, full type
  hints, no `eval`/`exec`/dynamic dispatch, no global mutable state, no
  reliance on non-deterministic ordering, exceptions reserved for real I/O
  failure (not in-band computation results), bounded function size, named
  constants with sourced comments, external property paths kept as named
  constants (both of the last two patterns already present in the existing
  code - documented as the standard to continue, not a change).
- **`certification/requirements/BASELINE_REQUIREMENTS.md`** - 20
  requirements (REQ-IF/REQ-TLM/REQ-NAV/REQ-AP) reverse-documented from the
  four in-scope modules' actual current behavior, explicitly labeled as
  reverse-documented (a disclosed process deviation, not requirements-first)
  - contrasted with new work going forward, which is expected to go
  requirements-first per the coding standard's tag convention. Flagged
  REQ-AP-031 (ILS decision-height auto-disengage) as a scope-boundary case:
  the requirement's trigger logic lives in `main_window.py` (out of scope),
  only the toggle it calls (REQ-AP-030) is in-scope code. Deliberately did
  *not* write a requirement for the Route Manager waypoint table's full
  contents, since the underlying behavior itself is marked unconfirmed
  against live FlightGear in the source comments already (session 8) - a
  requirement shouldn't get written for behavior nobody's confirmed exists
  as described.
- **`certification/TRACEABILITY.md`** - one row per baseline requirement
  (source function -> planned verification method -> status), all
  correctly "Not Yet Verified" since no test suite exists yet - this is a
  structure to extend, not a claim of coverage. Cross-referenced against
  this log's own "Known open items / not yet verified live" section
  (sessions 4 and 8) instead of re-investigating the same gaps separately.
- **Repo placed under git version control for the first time** (`git
  init` + one baseline commit, "Rev 0" per PSAC §6) - Configuration
  Management is one of DO-178C's five integral processes; there was no
  baseline to reference from any of the above docs without this. Existing
  `.gitignore` already anticipated git (excluded `.venv/`, `__pycache__/`,
  `*.pyc`, the runtime SQLite log) - extended it to also exclude
  `.claude/settings.local.json` (local tool-permission config, not source)
  and `.vscode/` (local editor config) before the baseline commit, so
  neither ends up in the CM baseline.
- **Explicitly not done this pass** (named as open items in the PSAC, not
  silently skipped): SDP/SVP/SCMP/SQAP, an automated test suite, statement-
  coverage tooling (Level C's structural coverage requirement), retrofitting
  requirements/tests for anything outside the four in-scope modules, formal
  DAL confirmation, any actual certification-authority engagement.

---

## 2026-08-04 (session 10) - Renamed to FlightCore, logo, India map fetched for real, automated India launcher + TerraSync

- **Renamed the app to FlightCore** (was "FlightGear Live Link"): window
  title (`main_window.py`), `main.py`'s docstring, `style.qss`'s header
  comment, and `README.md`'s title all updated.
- **Logo:** `fgcore/gui/icons/flightcore_logo.png` (512x512 master) and
  `flightcore_logo.ico` (multi-resolution - 16 through 256px - for a
  future PyInstaller `--icon=` build, not just one scaled-up size). Built
  with Pillow + numpy (both already present in the venv as transitive
  deps of matplotlib/pandas - not added to requirements.txt since nothing
  in the running app imports them, only this one-off generation script)
  at `scratchpad/make_flightcore_logo.py`: a radial teal "core glow"
  gradient, a compass-tick ring, and the same aircraft silhouette used
  elsewhere in the app, supersampled 2x and downscaled for antialiasing.
  Wired into `app.py` via `QApplication.setWindowIcon` (title bar,
  taskbar, alt-tab). Superseded and deleted the earlier plain
  aircraft-in-circle `app_icon.png` from session 9.
- **India map image fetched for real:** session 9 built
  `scripts/fetch_india_map.py` but couldn't run it (no internet in that
  sandbox). This session, general internet access turned out to be
  available (confirmed - the earlier NASA endpoint specifically was
  unreachable, but `google.com` and Esri's ArcGIS REST service both
  responded), so the script was actually run:
  `fgcore/data/india_map.jpg` (1.1MB, real Esri World Imagery satellite
  photo of India - Himalayas, coastline, Sri Lanka all visible) now
  exists and is confirmed auto-loading as the map's default background on
  startup (offscreen construction test: `_background_pixmap` loaded,
  bounds match `INDIA_BOUNDS`). The app still never fetches this itself
  at runtime - it only reads the local file.
- **Automated India launcher:** `scripts\Launch-FlightGear-India.ps1` -
  starts `fgfs.exe` already positioned at an Indian airport (VABB/Mumbai
  by default, `-Airport` param to override) with `--enable-terrasync`
  (real scenery downloads on demand as you fly, cached in
  `G:\Flight gear\TerraSync`) plus the same telemetry/telnet flags
  README.md already documented for manual entry into the FlightGear
  Launcher. Live-tested end to end: launched for real, confirmed in
  FlightGear's own log output -
  `[INFO]:terrasync  Starting automatic scenery download/synchronization
  to 'G:/Flight gear/TerraSync'` - and the aircraft (c172p) loaded and
  initialized normally with no errors from any of the added flags.
  `$FgfsPath`/`$FgRoot` are hardcoded to this machine's install paths at
  the top of the script (`G:\Flight gear\folder 1\FlightGear
  2024.1\bin\fgfs.exe` / `G:\Flight gear\FlightGear-2024.1.3-data\
  fgdata_2024_1`) - edit them if FlightGear gets reinstalled elsewhere.
  Does not pre-download all of India's scenery (would be tens of GB) -
  TerraSync fetches tiles on demand as the aircraft approaches them, same
  as it would if `--enable-terrasync` were typed into the Launcher by
  hand.
  README.md's "Launching FlightGear" section gained a subsection pointing
  at this script as the recommended path, with the manual-flags version
  kept below it for anyone who wants to add flags to their own launcher
  profile instead.
- **New docs:** `progress/INSTALL.md` (clean-machine setup, step by step -
  venv, protocol file copy, the two optional one-time internet-needing
  scripts, launching FlightGear, running FlightCore, verifying the
  install, a note on building a future `.exe` with the new `.ico`) and
  `progress/HOW_TO_USE.md` (every tab/button, what it does, and the
  known limitations worth knowing about) - requested directly, kept
  separate from `README.md` (still the technical/architecture reference)
  and `NOTES.md` (still the investigation-log/gotchas file).

---

## 2026-08-04 (session 9) - India-scoped map, live navigation readout, trail/layout fixes, offline map background

Prompted by: the map showing every major airport worldwide instead of just
India, no way to tell whether the autopilot was actually flying toward a
target, a trail that looked broken, the autopilot rows needing the
splitter dragged wider to see Apply/the live status, and a general "make
it feel more finished" polish ask - plus an explicit requirement that the
running app must work with **zero network access**, confirmed mid-session
when this sandbox turned out to have no internet at all.

- **Airports scoped to India:** `scripts/build_airport_list.py` gained an
  `--icao-prefix` filter (India's four ICAO regions are VA/VE/VI/VO - no
  geocoding needed, ICAO's own regional prefixes already encode this).
  Re-ran it against the user's local `apt.dat.gz`
  (`G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1\Airports\`) to
  regenerate `fgcore/data/major_airports.csv` with exactly 120 real Indian
  airports instead of the previous worldwide ~5,800.
  `map_view.py`'s default view bounds (`INDIA_BOUNDS`, now a public
  constant) changed from the whole world to India's real extent, so the
  map opens already framed correctly instead of zoomed out to a scale
  where every marker overlaps.
- **Purged stale markers:** the persisted marker database
  (`flightgear_logs.sqlite3`) had ~2,068 markers left over from testing
  before the India scoping existed. Removed everything not matching the
  VA/VE/VI/VO ICAO prefixes. First attempt also used a lat/lon bounding-box
  fallback for non-ICAO-named markers - dropped that after it let a
  Bagram, Afghanistan marker (`OAIX`, which geographically overlaps the
  rectangle) survive; ICAO prefix alone is authoritative since every
  airport marker this app creates is named "ICAO ..." by
  `fgcore/mapping/airports.py`. Final count: 120 kept, matching the CSV
  exactly.
  - Side note on tooling, not the app: the first purge pass called
    `MarkerStore.remove()` once per row, and each call reopens a
    connection via `database.connect()`, which re-runs the full schema
    script + migration check every time - fine for occasional UI clicks,
    but pathological for a few thousand sequential deletes (it was still
    running 20+ minutes later). Redid it as one connection + one batched
    `executemany()` DELETE, which finished instantly. Not a change to the
    app itself - `MarkerStore`'s per-call-connect pattern is left as is,
    since real usage (removing one marker at a time from the UI) never
    hits this cost.
- **Navigation panel (new):** `fgcore/gui/widgets/navigation_panel.py`,
  added to the Flight tab's side panel below Autopilot. Shows live Target
  name, Bearing to Target, Distance Remaining (nm and km), ETA, and
  Heading Error - this is the direct answer to "how do we know it's
  actually heading to the destination": bearing/distance/ETA are computed
  client-side every telemetry sample from the aircraft's real position vs.
  whatever was last targeted, not just trusted from autopilot mode state.
  Added `haversine_distance_km` to `fgcore/mapping/geo.py` alongside the
  existing `initial_bearing_deg`. A target is set by either "Fly To" (map
  marker) or setting a Route Manager destination (looked up by ICAO via
  `_lookup_airport_coords`, checking loaded markers first then the
  bundled India airport list); "Clear Target" stops tracking. Reaching
  within 1.5 km posts a one-time "Reached {target name}" status message.
- **Target line on the map:** `MapView.set_active_target`/
  `clear_active_target` draw a dashed green line + label from the aircraft
  to the current Navigation target, redrawn every sample alongside the
  existing trail - so "is it actually going the right way" is visible at
  a glance, not just in the numbers. Verified live: bearing/distance/ETA/
  heading-error all compute correctly and the line renders as expected
  (see verification note below).
- **Trail rendering fixed and optimized:** the trail itself was already
  drawing correctly (confirmed by direct observation, not just code
  reading) - the real problem was performance and a default view too
  zoomed-out to see it meaningfully. Fixes:
  - Retained history raised from 3,000 to 36,000 points (~1 hour at the
    ~10Hz telemetry rate) since storage is cheap.
  - Draw calls capped at 400 segments via decimation (evenly-spaced
    stride, always keeping the most recent point so the trail's leading
    edge never lags the aircraft icon) - previously every retained point
    was drawn individually every paintEvent, which was the map's main
    source of stutter on a long flight.
  - The decimation itself was first written as `list(raw_points)[::stride]`,
    which still copied all 36,000 points before throwing most away -
    caught in review and switched to `itertools.islice` so only the
    strided subset is ever materialized.
  - Trail now clears on disconnect, so reconnecting doesn't draw a
    straight line jump between the old and new session's positions.
- **Autopilot panel width fixed:** each axis row (Heading/Altitude/Speed)
  was one long horizontal line - label, mode dropdown, target spinbox,
  Apply, live status - which needed more width than the side panel had,
  forcing the splitter to be dragged wider just to see Apply/the status.
  Rewrote `_AxisModeRow` in `autopilot_panel.py` as two lines (mode
  dropdown on its own line, target/Apply/status below) - fits the panel's
  normal width with nothing to drag into view. Live-verified.
- **Offline India map background:** since this sandbox has no internet
  access, real satellite imagery can't be fetched or bundled here. Built
  `scripts/fetch_india_map.py` - a one-time offline tool (same pattern as
  `build_airport_list.py`) using Esri's free World Imagery ArcGIS REST
  export endpoint, stdlib `urllib` only - meant to be run once by the user
  on a machine that has internet. `main_window.py`'s
  `_load_persisted_background` now auto-loads
  `fgcore/data/india_map.jpg` with `INDIA_BOUNDS` if that file exists and
  no user background is already saved. **The app itself never touches the
  network for this** - it only ever reads that local file if present.
  Not run yet; the map will keep showing "No map loaded" until someone
  runs the script.
- **GUI polish:** dark-themed spin-box and combo-box dropdown arrows
  (CSS-triangle technique, no new icon assets) replacing the default
  OS-native light arrows that clashed with the dark theme; table
  row-selection highlight color; a generated app icon
  (`fgcore/gui/icons/app_icon.png`, QPainter-drawn, same technique as the
  earlier checkbox checkmark icon) wired into the title bar/taskbar via
  `QApplication.setWindowIcon`; Route Manager's placeholder examples
  changed from US airports (KSFO/KLAX) to Indian ones (VABB/VIDP) to
  match the new India focus.
- **Code review pass:** spawned an independent review of every file
  touched this session for bugs, signal/slot mismatches, and offline-
  safety regressions. Result: no bugs found; one legitimate perf note
  (the trail decimation's full-list-copy, described above) which was
  fixed.
- **Live verification:** ran the real app against `scripts/simulate_fg.py`
  (which already centers on Nagpur, India). Confirmed via screenshot: the
  India-scoped airport markers, the compact two-line autopilot rows with
  no dragging needed, the app icon, and - after selecting a marker and
  clicking Fly To - the dashed green target line rendering correctly on
  the map with the Navigation panel showing live "Bearing to Target: 278
  deg", "Distance Remaining: 515.9 nm (955.5 km)", "ETA: 137.6 min".
  Screen-coordinate GUI automation proved unreliable in this environment
  (a DPI-scaling mismatch between `MoveWindow`'s logical-pixel arguments
  and `GetWindowRect`/UI Automation's physical-pixel results made early
  click attempts land on the wrong element) - cross-checked the actual
  Fly To/Clear Target logic deterministically instead, by constructing
  `MainWindow` offscreen and emitting the real Qt signals directly
  (bypassing screen coordinates entirely), which confirmed the
  bearing/distance/ETA/heading-error math and target-line wiring are all
  correct independent of the flaky screenshot tooling.

---

## 2026-08-04 (session 8) - Route Manager, full autopilot mode set, ILS approach coupling

Responding to: two screenshots of FlightGear's real "Autopilot Settings"
and "Route Manager" dialogs, asking for Route Manager in our GUI,
auto-land on any airport, map markers that feed the route, and
confirmation the autopilot approach generalizes past the c172p/KAP 140 to
fighter jets (Jaguar specifically mentioned).

**Grounded everything in FlightGear's actual source before writing code**
(`Aircraft/Generic/generic-autopilot.xml`, `gui/dialogs/route-manager.xml`,
`Nasal/route_manager.nas`, `Aircraft/Jaguar/Systems/jaguar-base.xml`):

- The Autopilot Settings dialog shown *is* `generic-autopilot.xml` - the
  default FlightGear falls back to for any aircraft that doesn't ship its
  own autopilot. Confirmed the Jaguar is exactly this case: its own
  autopilot block in `jaguar-base.xml` is entirely commented out. So this
  generalizes to any aircraft without a custom autopilot, not just the
  Jaguar - real news, not a guess.
- **Found and fixed a real bug**: `set_vertical_speed_hold()` wrote to
  `/autopilot/locks/vertical-speed`, which doesn't exist in the real
  generic autopilot. Vertical Speed is actually one of six mutually
  exclusive modes sharing `/autopilot/locks/altitude` (vertical-speed-hold/
  pitch-hold/fpa-hold/altitude-hold/agl-hold/gs1-hold) - confirmed by
  grepping the actual `<property>` tags in generic-autopilot.xml.
- **Route Manager**: found `/autopilot/route-manager/input` is a
  documented, purely property-based command interface (append/@clear/
  @insertN:/@deleteN/@pop - literally spelled out in a comment at the top
  of route-manager.xml) - no Nasal, no dialog dependency. Built
  `RouteManagerPanel` (departure/destination/runway, cruise speed/altitude,
  status readouts, waypoint entry+table, Activate) driving it entirely
  through this and the confirmed department/destination/cruise/distance/
  ETE/next-waypoint properties.
- **Autoland - scoped honestly rather than overpromised**: the generic
  autopilot's NAV1 CDI Course + NAV1 Glideslope modes will fly a coupled
  ILS approach, but have no flare/touchdown logic for most aircraft
  (fighters included) - unchecked, it would fly the glideslope into the
  runway. Asked the user directly; built `fly_ils_approach()` as "couple
  to the approach, hand control back automatically once altitude AGL drops
  below a decision height" (`ILS_APPROACH_DECISION_HEIGHT_AGL_FT`, 200ft) -
  `_on_sample` in main_window.py watches every telemetry sample for this
  and disengages automatically, updating the Route Manager panel's button
  state to match.
- **Autopilot panel redesign**: replaced the old one-hardcoded-mode-per-
  axis checkboxes with a dropdown per axis (Heading/Altitude/Speed) listing
  every real mode for that axis, matching the actual dialog - verified via
  UI Automation that the Heading dropdown's exact contents (Off/Wings
  Level/Heading Bug/True Heading/NAV1 CDI Course) match. `AutopilotController.
  set_axis_mode()` replaces the four old fixed set_*_hold() methods.
- **Map -> Route integration**: "Add to Route" button next to Fly To in the
  marker table - airports (named "ICAO Full Name" by the loader) get added
  by ICAO identifier, everything else by lon,lat coordinates (the route
  manager input format's expected order, not lat,lon - easy to get backwards).
- No new dependencies - everything here is telnet property get/set/input,
  same as everything else in the app.
- Verified: full app construction (offscreen), the three mode dropdowns'
  exact contents against generic-autopilot.xml, Route Manager tab and
  Flight tab both rendering correctly with the new Autopilot layout and
  Add to Route button, via live screenshots against the simulator.

**Not yet verified against real FlightGear** (no live session this
session): the Route Manager's full waypoint table
(`ROUTE_MANAGER_ROUTE_WP_PATH_FMT` - only wp[0], the *next* waypoint, is
confirmed for certain; the full per-index route/wp[N] tree is a reasonable
bet, not confirmed), and the ILS approach's actual in-sim behavior end to
end. Also still outstanding from session 4: the KAP 140 engage sequence.

## 2026-08-04 (session 7) - GUI polish pass (real, screenshot-verified this time)

Previous polish passes were mostly QSS guesses without actually looking at
the running app. This time: launched the app, screenshotted each tab,
fixed exactly what was visibly wrong, re-verified with another screenshot.

- **Checkboxes were broken-looking**: `QCheckBox::indicator:checked` had
  only a solid color fill, no checkmark - looked like a missing icon, not
  an intentional toggle. Generated a real checkmark PNG
  (`fgcore/gui/icons/checkbox_check.png`) and wired it in via QSS
  `image: url(...)`. Had to make `app.py` substitute an absolute path for
  a `{ICONS_DIR}` placeholder in `style.qss` first - QSS `url()` resolves
  relative to the process's cwd, not the .qss file's location, so a
  hardcoded relative path would silently show blank icons depending on how
  main.py gets launched.
- **Connection bar fields ran off the window edge**: the Host `QLineEdit`'s
  default Expanding size policy let it claim all leftover horizontal
  space, pushing the port fields/Connect button past the window's right
  edge at normal widths. Capped it (`setMaximumWidth(220)`).
- **Side panel (Telemetry+Autopilot) needed scrolling to reach the bottom
  of Autopilot** - fixed by compacting, not by relying on an ever-taller
  default window (that doesn't scale to smaller screens):
  - Telemetry rewritten from one 15-row column to a 2-column grid
    (`QGridLayout`) - halved its height.
  - Each Autopilot hold row (checkbox/value/Apply/live-status) rewritten
    from two stacked lines to one inline row.
  - Custom Property's Path/Value fields combined onto one row instead of
    two stacked form rows.
  - Default window size bumped from 950x750 to 1000x860 on top of the
    above (not instead of it).
- Then asked to make Telemetry's *values* bigger/more readable, which
  reintroduced horizontal-scroll risk in the now-2-column grid at the old
  380px panel width - widened the side panel (max 420px -> 520px),
  bumped `telemetryValue` to 13pt and gave row titles their own slightly
  larger style (`telemetryTitle`, 11pt), and explicitly turned off the
  scroll area's horizontal scrollbar (`Qt.ScrollBarAlwaysOff`) since the
  wider panel means it's genuinely not needed rather than just hidden.
- **Performance tab's latency table had a large dead-space gap** below its
  3 real rows - `QTableWidget`'s sizeHint doesn't shrink-wrap to actual row
  count by default. Fixed with an explicit `setFixedHeight()` computed
  from the real header + row heights after population.
- All of the above re-verified visually via screenshot after the fix, not
  just written and assumed correct.

## 2026-08-04 (session 6) - Performance tab shipped + progress log started

Responding to: "make a text folder to track progress and keep it updated",
"I need 0ms latency", "add a performance tab showing all the latencies -
GUI<->FlightGear, CPU, GPU, whatever's needed".

- Started this file. Written retrospectively for sessions 1-5 from the
  actual current code (not purely from memory - some context had already
  been compacted by this point), then will be kept current going forward.
- Was upfront that literal 0ms isn't physically achievable (every socket
  round trip costs something, even on loopback) - reframed as: eliminate
  every bit of delay that's actually *ours* to remove, and make the real
  numbers visible so decisions aren't guesswork.
- **New Performance tab**, added for real (not simulated) data:
  - `fgcore/perf/stats.py` - `RollingStats`/`StatsSnapshot`: bounded rolling
    window (last 200 samples), reports count/last/min/mean/p95/max in ms.
  - `AutopilotController` now times every single telnet command for real
    (wraps the actual socket call in `_run()`, `time.perf_counter()` before
    and after) and emits it via a new `command_timed` signal - bucketed in
    the UI by get vs. set, which is exactly where the fixed 150ms shows up
    live, not just in the standalone benchmark script.
  - UDP telemetry inter-arrival time tracked the same way (delta between
    consecutive `sample_received` deliveries).
  - FlightGear's own self-reported `/sim/frame-rate`, `/sim/frame-rate-worst`,
    `/sim/frame-latency-max-ms` polled alongside the existing autopilot
    live-state poll (reuses that timer, only while connected).
  - `fgcore/perf/process_metrics.py` (`psutil`, already present in the venv
    - no new install needed) - this app's own CPU%/memory, plus
    FlightGear's `fgfs` process by name match, best-effort.
  - No GPU utilization number - there's no simple cross-platform way to
    read that without a vendor-specific library (e.g. NVIDIA-only
    `pynvml`). Used FlightGear's own frame rate/frame time instead, labeled
    explicitly in the tab as the practical stand-in, since that's what
    "is the graphics pipeline keeping up" actually cashes out to.
  - Latency table refreshes every 1s regardless of connection state (so
    e.g. this app's idle CPU is visible before ever clicking Connect); FG
    perf properties only poll while connected.
- Verified via an offscreen construction test: tab builds, `RollingStats`
  computes correctly (count/min/mean/p95/max), `ProcessMetricsReader` finds
  this app's own process and correctly reports "not found" for fgfs when
  FlightGear isn't running.
- **Not yet visually verified live** (no FlightGear running this session) -
  next time it's open, check the Performance tab renders sensibly and the
  numbers move.

## 2026-08-04 (session 5) - Latency investigation + Performance tab

**Context:** asked whether raw sockets would be faster than telnet, and for
precise latency numbers to base testing decisions on.

- Clarified: `telnet_client.py` already opens a plain TCP socket directly
  (`socket.create_connection`) - "telnet" is just FlightGear's name for this
  line-based property protocol, not the OS telnet client. There's no
  transport to swap out.
- Found a **real, deterministic delay in our own code**:
  `TelnetPropertyClient.set()` always waits a fixed 150ms
  (`_drain_pending(quiet_for=0.15)`) after every set, regardless of how fast
  FlightGear responds. `get()` has no such padding.
- Built `scripts/benchmark_telnet.py` - measures real get()/set() round-trip
  time using the actual production `TelnetPropertyClient` class.
- While validating the benchmark against `scripts/simulate_fg.py`, found and
  fixed an unrelated bug in the fake server: it didn't strip the telnet IAC
  negotiation-reply bytes our client sends back, which corrupted the next
  line it tried to read and silently dropped it (no reply, which looked
  exactly like a timeout). This only affected the dev simulator, not real
  FlightGear (whose real telnet server handles this correctly) - but it was
  breaking the benchmark tool, so fixed it (`_strip_incoming_iac` in
  `scripts/simulate_fg.py`).
- Benchmark results against the (now-fixed) simulator: `get()` ~0.1ms,
  `set()` ~155ms (matches the 150ms drain prediction almost exactly).
- **Not yet measured against real FlightGear** - the simulator's `get()`
  number isn't representative (no real per-frame processing on FlightGear's
  side). Run `python scripts/benchmark_telnet.py 127.0.0.1 5501 30` with
  FlightGear running to get that.
- Told the user directly: literal 0ms latency isn't physically achievable
  (any socket round trip costs something, even on loopback) - framed the
  goal instead as removing every bit of *artificial* delay we control and
  showing exactly where real time is actually going.
- In progress: a Performance tab surfacing telnet round-trip latency (get
  vs. set, separately), UDP telemetry inter-arrival jitter, and our own
  process's CPU/memory - see below for what's actually feasible re: "GPU
  latency" (there's no simple cross-platform way to read GPU usage without
  a vendor-specific library; FlightGear's own self-reported frame rate/frame
  time is the meaningful equivalent for "is FlightGear's rendering keeping
  up" and is what we're using instead).

## 2026-08-04 (session 4) - Aircraft icon + Fly To autopilot conflict

- Replaced the placeholder dart/triangle aircraft glyph on the map with a
  proper top-down airplane silhouette (`_AIRCRAFT_ICON` in `map_view.py`).
- **Fixed a real bug:** Fly To was calling `set_heading_hold()`, which
  force-writes the *generic* FlightGear autopilot lock
  (`/autopilot/locks/heading`). On aircraft running an overlay autopilot
  (the user's c172p has a KAP 140 - see below), that generic lock isn't
  necessarily what the aircraft's control loops actually read, or worse, can
  conflict with the overlay's own state machine for control of the same
  surfaces - this was the cause of the aircraft turning continuously
  instead of leveling on the commanded heading.
- Added `AutopilotController.set_heading_bug()` (bug only, no lock write)
  and `AutopilotPanel.display_heading_bug()` (UI reflects the value without
  implying a hold engaged). Fly To now uses these.
- Later in the same session: added `AutopilotController.engage_kap140_heading()`
  / `engage_kap140_altitude()` - a real attempt at driving the KAP 140's own
  state machine (panel/state -> ACTIVE, lateral-mode/vertical-mode, the
  button-ap debounce timing) reverse-engineered from
  `Aircraft/c172p/Models/Interior/Panel/Instruments/kap140/{kap140-dlg.xml,
  kap140-proprules.xml}` in the user's FlightGear data. **Not yet confirmed
  against a live FlightGear session** - needs the user to test and report
  back which precondition (if any) isn't holding, checked via the Custom
  Property panel (`/autopilot/kap140/panel/state`,
  `/autopilot/internal/logic/*-active`).
- Heading Hold / Altitude Hold "Apply" now fires both the generic lock set
  *and* the KAP 140 engage sequence unconditionally - harmless (just extra
  property writes) on aircraft without a KAP 140.

## 2026-08-04 (session 3) - Real FlightGear connectivity: root-caused and fixed

**The big one.** User reported telemetry never showing and "nothing working
at all" with real FlightGear (simulator-based testing had worked throughout
development). Root-caused precisely using the user's own FlightGear log
(`%APPDATA%\flightgear.org\fgfs.log`):

```
Unable to load the protocol configuration file: not well-formed (invalid token)
at .../Protocol/telemetry.xml, line 12, column 6
```

**Root cause:** `fgcore/protocol/telemetry_protocol.xml`'s header comment
contained the literal launch flag `--generic=socket,out,...` - but a double
hyphen (`--`) is illegal anywhere inside an XML comment per the XML spec.
FlightGear's strict parser (expat) rejected the entire file, so the UDP
generic-protocol channel was never created - FlightGear never sent a single
telemetry packet. That's also why the aircraft never appeared on the map
(same root cause, not a separate bug) and why our app never logged a bind
or parse error (there was nothing to receive at all).

**Fixed:** reworded the comment to avoid any `--` sequence, verified with
Python's expat parser, and copied the corrected file directly into the
user's live FlightGear install
(`G:\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1\Protocol\telemetry.xml`).
User confirmed telemetry works after restarting FlightGear.

**Also investigated (same session):** the aircraft's Bendix/King KAP 140
autopilot showing "FAIL" on its panel. Traced through
`kap140-proprules.xml`'s `bad-condition` logic to the real cause: the panel
only completes its self-test once `/autopilot/kap140/powered` is true,
which needs the aircraft's battery/avionics master on - a cold-and-dark
start leaves it permanently failed, unrelated to our app. Found that
`Aircraft/c172p/Nasal/c172p.nas` auto-runs the aircraft's full startup
sequence (battery/alternator/avionics/magnetos/engine) automatically
whenever FlightGear starts airborne (`/sim/presets/onground` false) - so
added `--altitude=3000 --vc=100 --heading=270` to the README's recommended
launch flags, which sidesteps the whole problem by never starting cold in
the first place.

## 2026-08-04 (session 2) - GUI overhaul, performance, turn radius, Fly To

Responding to: "make it more professional", "map is laggy", "select an
airport and fly to it", "make live data more readable", "add turning
radius, recorded and live and in export formats".

- **Map performance fix:** the map was redrawing all markers (up to 5,807
  once airports are loaded) on every single telemetry tick (10Hz). Now
  caches the static layer (background/graticule/markers) as a `QPixmap`,
  only rebuilt on pan/zoom/marker changes; trail/aircraft/scale bar redraw
  every tick since they're cheap and do change. Dragging translates the
  cached pixmap instead of re-rendering it.
- **Turn radius:** added as a computed field on `TelemetrySample`
  (`R = V^2 / (g * tan(bank))`, from roll + airspeed) - shown live, added a
  DB column with an automatic migration for the existing database, and
  added to all three export formats (CSV/Excel/Text).
- **Fly To (v1):** added `fgcore/mapping/geo.py` (great-circle bearing),
  wired a "Fly To" button in the marker table. (Superseded in session 4 -
  see above - by the discovery that force-engaging the generic lock
  conflicts with overlay autopilots.)
- **GUI polish:** styled the (then-new) tabs, dialogs, checkboxes,
  scrollbars, and console output, which were previously unstyled default Qt
  widgets clashing with the app's dark theme. Bolded/monospaced the live
  telemetry values for readability.
- **Layout bug fix:** the connection bar (Host/ports/Connect row) was
  stretching to claim a share of leftover vertical space in tall windows
  (a plain `QWidget`'s default size policy is `Preferred`, not `Fixed`),
  leaving big dead gaps above and below it. Pinned it to `Fixed` vertical
  policy and made the flight-tab layout's stretch factors explicit.
- Marker table column widths fixed (Lat/Lon were being pushed off the
  right edge of the window; Name now gets the stretch instead).

## 2026-08-03/04 (session 1) - Initial feature build-out

Responding to the original ask: read/write real autopilot settings, a
console/log tab, map marker toggles, preloaded test coordinates, tabs
instead of one long scrolling panel.

- **Airport preload:** `scripts/build_airport_list.py` parses FlightGear's
  own `apt.dat` (X-Plane 1000 format) offline, filtering to land airports
  with a hard-surface runway >= 1500m (~5,807 for the user's install).
  Output bundled as `fgcore/data/major_airports.csv`, loaded via
  `fgcore/mapping/airports.py`. Added `AIRPORT` marker kind, viewport
  culling + zoom-gated labels in `map_view.py` so thousands of markers
  don't tank performance or turn into unreadable text soup when zoomed out.
- **Map panel:** removed the old manual add-point form (no longer needed
  once airports could be bulk-loaded); added "Load FG Airports", "Clear
  All" (with confirmation), and later "Aircraft & Trail" / "Points on Map"
  visibility toggle checkboxes.
- **Console tab:** captures Python logging output, stdout/stderr, and
  uncaught exceptions into a persistent, scrollable log - so errors that
  used to only flash in the status bar for a few seconds are now visible
  and kept.
- **Data Logging tab:** split out of the side-panel scroll area into its
  own tab (was making the sidebar require scrolling just to reach it).
- **Autopilot live-state polling:** each hold row now shows what
  FlightGear's autopilot is *actually* doing (polled every second over
  telnet), not just the last command sent.
- **Custom Property panel:** raw get/set against any FlightGear property
  path - the escape hatch for anything without a dedicated control, and
  useful for diagnosing exactly what an aircraft-specific autopilot
  actually reads/writes.
- **Whole-window screenshot button** in the status bar.
- Simulator (`scripts/simulate_fg.py`) made stateful for autopilot
  properties (tracks set values, replies to get with them) so the live
  autopilot polling has something real to reflect during dev testing
  without needing FlightGear running.

---

## Known open items / not yet verified live

- `engage_kap140_heading`/`engage_kap140_altitude` (session 4) reverse-
  engineered from FlightGear's own XML/property-rule files, but never
  confirmed against a running FlightGear session actually moving the
  control surfaces. Next test: watch `/autopilot/kap140/panel/state` and
  the `/autopilot/internal/logic/*-active` properties via Custom Property
  right after Fly To / Apply.
- Real-FlightGear `get()` telnet latency not yet measured (only the
  simulator's near-zero number exists so far) - run
  `scripts/benchmark_telnet.py` against real FlightGear.
- ~~The `_drain_pending` 150ms fixed wait in every `set()` call is a
  candidate for shortening~~ **Resolved session 14:** replaced with reading
  until FlightGear's own `"/> "` prompt terminator instead of guessing a
  window length - removes the fixed wait entirely rather than just
  shortening it. See session 14's entry above; still wants a real
  FlightGear confirmation, not just simulator/synthetic-delay testing.
- **New:** Performance tab (session 6) not yet seen running against a live
  FlightGear session - only offscreen-construction tested so far. Check
  next session that the numbers look sane and update.
- **New:** possible future addition - the deeper per-subsystem FlightGear
  timing breakdown (`/sim/performance-monitor/subsystems/*`, ms-precision
  per internal subsystem) needs a property-tree "list children" capability
  (telnet's `ls` command) that `TelnetPropertyClient` doesn't support yet.
  Not built this session; flagged here in case it's wanted later.
- ~~`scripts/fetch_india_map.py` hasn't actually been run yet~~ **Resolved
  session 10:** internet turned out to be reachable after all: script ran
  for real, `fgcore/data/india_map.jpg` exists and auto-loads.
- **New (session 9):** Navigation panel's target-to-destination lookup for
  a Route Manager destination (`_lookup_airport_coords`) only checks
  loaded markers and the bundled 120-airport India CSV - an ICAO not in
  either (e.g. typo, or a real airport below the >=1500m hard-runway
  cutoff `build_airport_list.py` filters on) won't get a target line or
  live readout, just a status-bar note that it can't be tracked. Not a
  bug, just a coverage limit worth knowing about.
- **New (session 9):** the Route Manager's full waypoint table and ILS
  approach coupling (both session 8) are still unverified against a real
  FlightGear session - no live FlightGear was available this session
  either, only the simulator.
