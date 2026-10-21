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

**Every map point you've placed (waypoints, emitters of any kind) is
cleared automatically each time FlightCore starts up** - "a neat new
session" every launch, rather than carrying over whatever was on the map
last time. This does *not* touch your logged flight sessions - Data
Logging/Replay history is untouched, only the map's own markers reset. If
you want a map layout to persist across restarts, there isn't a way to do
that right now - it's an intentional trade for always starting clean.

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

### Map + 3D / FlightGear View / Replay toggle

Below the FlightGear launch controls, three buttons - **Map + 3D**,
**FlightGear View**, and **Replay** (moved here from the System tab in
session 28) - control the same screen area's FlightGear-view/Replay
pane, plus (for **Map + 3D**) two independent, standalone windows for
the 2D map and the 3D battlespace view (see "3D Map" below). **Map + 3D**
switches to a placeholder page in the main window explaining this, and
opens/raises both windows if either was closed. **FlightGear View** is
FlightGear's own live 3D view, embedded directly inside FlightCore's
window (not a separate window) - it still can't be shown alongside
anything else in that same pane, since Qt itself doesn't allow drawing
anything on top of an embedded foreign window, a genuinely different,
more restrictive mechanism than the 3D Map's own Cesium view. **Replay**
is the Replay setup panel (session picker, Load, Drive-FlightGear
toggle, readout - see "Replay" below). Once FlightGear finishes loading
after **Launch FlightGear**, the toggle switches to **FlightGear View**
automatically. If FlightGear stops or crashes, that pane shows a
placeholder ("FlightGear is not running...") instead of a dead/black
area - switch back to **Map + 3D** any time, launching/stopping doesn't
affect it.

**Session 76: Map and 3D Map merged into one side-by-side split**
(previously two separate toggle buttons/pages), briefly a fixed
`QSplitter` inside the main window.

**Session 77: Map and 3D Map each moved into their own standalone,
top-level window** instead of sharing a fixed split - so either can be
dragged to a second monitor, resized, or maximized on its own without
affecting the other or the main FlightCore window. Both open
automatically when FlightCore launches (matching the previous
always-visible default) and reopen automatically the moment you click
**Map + 3D** if you closed one by hand - closing a Map/3D window just
hides it, it doesn't destroy the map/3D state underneath, so nothing is
lost by closing and reopening. If you close FlightCore's main window,
both Map/3D windows close with it.

**Session 78 (first attempt, reverted): `QDockWidget`-based docking.**
Tried making the floating windows `QDockWidget`s so dragging would dock
them, forcing full window-frame flags the moment one floats. Confirmed
broken the moment it was actually launched: the floating window filled
the whole screen with no minimize, maximize, restore, or close controls
at all - a `QDockWidget`'s floating state manages its own window flags
internally and was overriding the forced ones. Reverted.

**Session 78 (shipped): plain floating windows + a manual Dock/Pop Out
button.** Each of the **Map** and **3D View** windows is an ordinary
top-level window again (like session 77, so minimize/maximize/
restore/close all just work - nothing is fighting them this time), with
a small header bar above the map/3D content itself holding one button:
**"Dock to Main Window"**. Click it and that panel moves into a
side-by-side area inside FlightCore's own window (switching to **Map +
3D** if you weren't already there) and its floating window closes; the
button now reads **"Pop Out"** - click it again to send the panel back
to its own independent, maximizable window. The two panels dock/pop out
completely independently - map docked while 3D floats, or any other
combination, is fine. This trades away drag-and-drop docking (which a
real `QDockWidget` would give for free, but which is exactly what broke
the window chrome above) for a single reliable button. **Not yet
visually confirmed live** - the 3D view (a `QWebEngineView`) has always
been expected to behave normally as an independent top-level window, but
neither the multi-window arrangement nor the dock/pop-out toggle has
actually been watched render on a real desktop yet.

**Session 78: a third window joined this pattern - RWR Scope** (see the
**SUT RWR / Emitter RWR** entry below for what it shows). Same
"Dock to Main Window"/"Pop Out" button, and has its own **Reopen RWR
Scope Window** button next to the existing Map/3D reopen buttons if you
pop it out and then close it. Fixing this properly required a small but
real bug fix: the button's handler used to hardcode "if this panel isn't
Map, it must be 3D View" to find which floating window to show/hide,
which only worked for exactly two panels - adding this third one without
fixing that would have made its button silently toggle the 3D View's
window instead of its own. Now uses a proper lookup that works for any
number of panels.

**2026-10-01: all three (Map, 3D View, RWR Scope) now start DOCKED into
the main FlightCore window by default**, not as separate floating
windows - one single window on launch instead of three, with each
panel's own **"Pop Out"** button still available any time you want to
drag one to its own window/second monitor (click it again to bring it
back). Also fixed a small gap found while making this change: closing
FlightCore used to properly shut down the Map and 3D View floating
windows but never the RWR Scope one (missed when it was added) - it's
now included in that same shutdown cleanup.

**2026-10-21: the popped-out windows now draw their own title bar**
instead of relying on the OS's native one - a user report that the 3D
View's own popped-out window had no minimize/maximize/close controls at
all (even after trying explicit native window flags first) turned out
to be a real, Qt-acknowledged limitation of embedding a browser engine
in a plain top-level window on Windows, not something fixable by
asking for different flags. Each pop-out window now has its own dark
header bar with **–** (minimize) / **□** (maximize/restore) / **✕**
(close) buttons - drag that bar to move the window, double-click it to
maximize/restore, same as before. One difference from a native window:
no drag-to-resize from the window's edges (maximize/restore still
works) - not otherwise needed, so not added.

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
  View** to either **Map + 3D** or **Replay** (or FlightGear stopping/
  crashing) now force-restores the cursor and drops any stray mouse
  capture automatically - **also worth confirming live**.

### 3D Map (session 67 Stage 1a, session 68 terrain/zoom, session 69 live entities, session 70 emitter coverage rings + smooth motion, session 74 real 3D models)

A new battlespace-visualization view, separate from FlightGear's own 3D
view above - see `PRD.md`/`architecture.md` at the project root for the
full plan (line-of-sight analysis, custom aircraft models, terrain
elevation data), and `EXPLAINER.md` for a plain-English walkthrough of
Cesium/DTED/STK if you need to explain any of this to someone else.
The **3D View** window (opened via **Map + 3D**, see above) shows a
rotatable/zoomable 3D Earth (mouse-drag to
orbit, scroll to zoom - scroll speed increased in session 68, right-drag
to pan, or use the **+ / -** zoom buttons in the bottom-right corner)
with satellite imagery, opening on a tilted (not straight-down) view so
it actually reads as 3D. (Session 68's first tilt attempt was too steep
and could show a blank view instead of the globe on some window shapes -
fixed same session with a shallower, safer tilt.)

**Session 68: real terrain, in one place so far.** Around Delhi
specifically (a small validation patch, roughly 77.0-77.3 E, 28.4-28.8
N), the ground now shows genuine elevation - real hills, not a flat
surface - built from actual SRTM/DTED elevation data. Everywhere else in
India still renders flat for now; full coverage is a follow-up once this
mechanism is confirmed working for you live. A labeled red/green/blue
East/North/Up axis triad is drawn at that same validation location, so
it's easy to find and to get your bearings once the camera is tilted.
**Session 87**: Karnataka (74.0-78.6 E, 11.5-18.5 N - a rectangular crop,
so it also catches thin slivers of neighboring states at the edges) now
has the same real terrain too, merged into the same tile set as the
Delhi patch rather than replacing it - both show real hills now, the
rest of India is still flat. This is the 3D view's own VISUAL terrain
only - the separate LOS/detection-math side (coverage %, Detection %
columns, the colored SUT-to-emitter lines) still only has real elevation
data for the original Delhi patch; that part of the app doesn't know
about Karnataka's terrain yet.

**Session 69: the SUT and every airborne emitter now show live**, updating
in real time exactly as they move on the 2D map - each as a colored dot
with a short line showing which way it's pointed and a text label. Not
an actual 3D aircraft shape yet - see "Not there yet" below for why.

**Session 70: static/marine/ship emitters are now visible in the 3D view
too** (previously only the SUT and airborne emitters showed up here at
all), each colored to match its kind on the 2D map (red = static, orange
= airborne, light blue = marine, purple = ship). Any emitter with a
configured detection range now also draws a translucent coverage-range
ring on the ground around it, sized to that real range - the visual
equivalent of the range circle already drawn on the 2D map. An emitter
with no configured range simply shows no ring. This is a purely visual
step (borrowed from how STK's own 3D view renders sensor coverage) - it
doesn't compute or show actual line-of-sight yet.

**Session 70 continued: motion is smooth now.** The SUT and every emitter
used to snap instantly to each new position - most visible on the
airborne emitters' 20Hz updates. Positions now interpolate smoothly
between updates instead of jumping (a fixed ~0.3s smoothing window, so
there's a small, deliberate, barely-noticeable lag behind the true
live position in exchange for motion that actually reads as continuous).

**Session 70 continued: the axis triad now follows the SUT**, instead of
sitting fixed at the Delhi terrain-validation point regardless of where
the aircraft actually is (before your first telemetry sample arrives
each run, it still shows there as a sensible default). Two new buttons,
**X** / **Y** / **Z**, sit at the top-right of the 3D view next to the
zoom controls - click one to snap the camera to look straight along that
axis (X = face east, Y = face north, Z = straight down), instead of
hunting for the angle by hand with mouse-drag orbit. **Fixed same
session**: these buttons initially always pivoted on the SUT (or the
fixed Delhi point before the SUT existed) no matter where you'd actually
navigated/zoomed the camera to - now they pivot on wherever you're
currently looking, so navigating somewhere else first and then clicking
X/Y/Z looks along that axis from there, not back at a fixed "start
point." **Fixed session 85**: the point these buttons pivot on was still
picked against the smooth mathematical ellipsoid (sea level everywhere),
not the real loaded terrain - wherever real elevation data has meaningful
relief, the X/Y/Z views now pivot on the actual ground/hillside under
screen-center instead of an imaginary flat sea-level point there.

**Session 71: real line-of-sight lines.** Every placed emitter now draws
a dashed line to the SUT once both have a known position - **green means
visible, red means terrain is blocking the line** (real Az-El horizon-
mask/terrain math against the actual Delhi elevation data, not a
straight-line-distance guess). Updates about once a second (real terrain
sampling per pair - no benefit updating faster than you can read it).
Ground/marine/ship emitters use each one's own detection mast height
(set in the "Add Emitter" dialog); airborne emitters use their live
altitude. Outside the Delhi validation patch (no real terrain there yet),
this falls back to always-visible rather than guessing. This first pass
only checks SUT-vs-each-emitter, not emitter-vs-emitter - a tracked
follow-up, not an oversight.

**Session 73: emitters now draw LOS lines to each other too, not just to
the SUT.** Every pair of placed emitters gets its own dashed line (same
green-visible/red-blocked convention, same ~once-a-second update), so
with three or more emitters placed you'll see a full mesh of lines
between them in addition to each one's line to the SUT. Deleting an
emitter now correctly clears its lines against every other emitter it
was paired with, not only its line to the SUT.

**Session 74 (Stage 1c): real 3D models instead of dots.** The SUT and
every emitter now show as an actual 3D model that points the way it's
flying and banks/pitches with it - the colored dot and heading line
disappear once the model has loaded (the text label stays, so same-kind
entities can still be told apart). Until a model finishes loading (a
moment after the view opens), the old dot/line still shows as a
fallback. The **Models...** button above the 3D view opens a dialog to
import your own `.glb` model per entity kind (SUT, static/airborne/
marine/ship emitter) and adjust its scale - changes apply live, no
restart needed. Only binary glTF (`.glb`) files are supported: from
Blender, use File > Export > glTF 2.0 and set Format to **glTF Binary
(.glb)** - not the "glTF Separate" or "glTF Embedded" (`.gltf`) options,
which will be rejected. A file that isn't a valid model is rejected with
an error message rather than silently doing nothing. If a model imports
fine but then fails to load in the 3D view itself, the reason is logged
in the **Console** tab.

**Using your own real aircraft model for the SUT**: yes, this is exactly
what the **SUT (Main Aircraft)** row in **Models...** is for - if you
have a Blender model of the actual aircraft (e.g. from your office),
export it as **glTF Binary (.glb)** (File > Export > glTF 2.0, Format =
**glTF Binary (.glb)**), then **Models...** > **SUT (Main Aircraft)**
row > **Import Custom...** > pick the file. Check **"Embed textures"** (or
your Blender version's equivalent export option) before exporting so
textures travel inside the one `.glb` file - otherwise it may load
untextured. The **Scale** field on the same row is there if it comes in
too big or too small, and **Reset to Default** puts the bundled
`Cesium_Air.glb` biplane back if you ever want to revert.

**Session 78: kind-appropriate bundled defaults**, replacing the single
Cesium_Air.glb biplane every kind used to share before you imported your
own. Each kind now defaults to something that actually looks the part
until you replace it, all in `fgcore/models3d/defaults/` (sources/
licenses in that folder's `THIRD_PARTY_LICENSES.md`):
- **SUT**: `Cesium_Air.glb` (unchanged - a small biplane, Apache 2.0)
- **Static Emitter**: `military_tank.glb` - a CC0 tank (OpenGameArt)
- **Airborne Emitter**: `military_fighterjet.glb` - a CC-BY-SA fighter
  jet (OpenGameArt), visually distinct from the SUT's own biplane
- **Marine Emitter**: `ocean_buoy.glb` - an ocean buoy (CC0/Poly Haven)
- **Ship Emitter**: `dutch_ship_medium.glb` - a sailing ship (CC0/Poly
  Haven)

**Immediately swapped Static/Airborne to actual military-styled models**
after a follow-up ask - the first pass above (tower, drone) shipped
before a proper search happened. A free, redistributable, genuinely
military-looking model turned out to be much harder to source than a
generic one: most of what's out there for radar sites/warships/fighter
jets on free catalogs (found several good CC0 candidates - an actual
F-15, a Dutch patrol boat, a French aircraft carrier) is only available
as Blender's own `.blend` source format, which needs Blender itself
installed to convert to `.glb` - not available in this environment. Only
Static (a tank, COLLADA source) and Airborne (a fighter jet, OBJ source)
turned up in an already-exported format convertible without Blender.
Marine and Ship stay as their civilian shapes (buoy, sailing ship) for
now - genuinely military options exist but only in `.blend`, so they're
a real future win if this project ever gets Blender available to convert
with (or if you export one yourself and hand over the `.glb` - the same
"Models..." import always accepts your own file regardless).

The fighter jet model is untextured (its source `.obj` referenced a
texture file that wasn't actually included in the download, and had too
few real UV coordinates to texture it properly anyway) - it'll render as
flat-shaded gray geometry, which still clearly reads as a jet silhouette.

These are still just test placeholders, not a claim of tactical
accuracy - swap any of them for your own model via **Models...** at any
time, same as before. **Not yet visually confirmed live** - same as
every other 3D Map feature, these have been validated as well-formed
`.glb` files and correctly wired to their kind, but not yet watched
actually rendering in the running app.

**Needs live confirmation - please check this once (this part can't be
tested automatically, the 3D view only really renders in the running
app):**
1. Launch the app, place one static emitter and one airborne emitter
   (with a pattern that includes a turn and a climb), and switch to
   **Map + 3D**.
2. Confirm the SUT and both emitters each show a real 3D aircraft model,
   not a dot.
3. Confirm each model's **nose points the direction it's actually
   moving** (compare with its track on the 2D map) - not sideways or
   backward.
4. Watch the airborne emitter through a turn: it should visibly **bank
   into the turn** (right wing down in a right turn), not just slide
   around flat. During a climb its nose should tilt **up**.
5. Click **Models...**, import a custom `.glb` for one kind, and confirm
   it replaces that kind's model in the 3D view right away, without
   restarting.
6. Import a deliberately-invalid file (e.g. a renamed `.txt`) and
   confirm a clear error appears instead of nothing happening.
If the nose points 90 degrees off or the bank goes the wrong way, note
which - the heading/roll convention was checked against Cesium's own
math outside the app, but not yet by eye on a live flying model.

**Needs internet the first time it's opened each app run** - the 3D
engine (CesiumJS) currently loads from an online CDN rather than being
bundled with the app (self-hosting it, like the 2D map's own tile cache,
is a tracked follow-up, not done yet). Once loaded, Chromium's own cache
means reopening the tab again in the same run doesn't re-fetch it. The
terrain tiles themselves, once generated, are ordinary local files and
need no internet at all.

**Session 75 (Stage 2): a new "Coverage" toggle button, top-left of the
3D view next to the existing zoom/axis controls, shows a live, combined
visibility-coverage overlay for every placed emitter at once** (static,
airborne, marine, ship - all kinds together, not one at a time). Off by
default. Click it on and the ground gets draped with a color overlay
built from a grid of sample cells (70x70, covering the area around all
placed emitters - the camera view doesn't affect it) - each
cell colors in wherever at least one placed emitter has a real, terrain-
unobstructed line of sight to it, and stays uncolored/transparent where
every emitter's view is blocked. This goes beyond Stage 1d's existing
per-pair dashed LOS lines (SUT-to-emitter, emitter-to-emitter), which
still work exactly as before and aren't replaced by this - the overlay
is a combined "what can any emitter see" ground-surface view instead of
individual line pairs. Updates continuously as emitters move (a small
slice of the grid's cells is recomputed every frame rather than the
whole grid at once, so it stays responsive instead of stalling on a
big recompute); if an emitter is placed or moves outside the current
grid's area, the grid automatically rebuilds, growing to cover both the
old area and the new position (it only grows, never shrinks back, so an
airborne emitter flying a pattern doesn't keep blanking the overlay by
repeatedly crossing a tight boundary). Moving the camera never rebuilds
it. Because the grid is always 70x70 cells regardless of how big an area
it covers, placing emitters far apart (especially a distant airborne
emitter) stretches every cell and noticeably coarsens the coverage
detail near any one area. Ground emitters (static/marine/ship) are
treated as sitting 10m above the real terrain at their position (the
same default mast height the 2D LOS lines use; a per-emitter mast height
override isn't applied to this overlay yet). Click **Coverage** again to turn it off - this fully stops the
per-frame update loop, not just hides the overlay, so it costs nothing
while unused. Real terrain heights back this (batch-fetched once per
grid rebuild via Cesium's own terrain-sampling API and cached, not
resampled every frame), reusing the same straight-line LOS algorithm
`fgcore/los/engine.py` already uses for Stage 1d's lines, ported to
JavaScript for the per-frame hot path. **Terrain-only occlusion is a
real, accepted limitation**: unlike a human eye, the overlay does not
treat the 3D models added in Stage 1c as obstructions, so a model
sitting between an emitter and a ground cell doesn't block that cell's
coverage the way a real hill would - only terrain elevation blocks the
view. Like Stage 1a's own terrain, real elevation data (and therefore
meaningful, non-flat coverage results) currently only exists in the
Delhi validation patch (roughly 77.0-77.3 E, 28.4-28.8 N) - elsewhere,
the ground is flat, so coverage there isn't a meaningful test of the
occlusion logic.

**Needs live confirmation (Stage 2 Coverage overlay) - please check
this once; the offscreen test harness used for the rest of this stage's
own verification can't render Cesium's actual output or measure real
frame rate, so none of this has been watched live yet:**
1. Click **Coverage** to turn it on.
2. Place several emitters (including at least one **Airborne** one)
   near the Delhi validation patch (roughly 77.0-77.3 E, 28.4-28.8 N)
   so line-of-sight against real hills is actually being tested, not a
   flat fallback. Include at least one static/marine/ship emitter and
   confirm it shows coverage around itself too, not just the airborne one.
3. Confirm the ground visibly colors (green) in the areas those
   emitters can actually see, and stays uncolored/transparent in areas
   terrain blocks them - not colored everywhere, and not blank
   everywhere.
4. Fly or move the airborne emitter and confirm the colored area keeps
   updating live as it moves, rather than freezing on its position at
   the moment Coverage was turned on.
5. Click **Coverage** again and confirm the overlay fully disappears.
6. With Coverage on and a realistic number of emitters placed, check
   real frame rate/responsiveness on your own hardware - this is the
   one part of this stage that genuinely could not be measured in the
   offscreen test harness, and it's what actually validates (or
   invalidates) the grid size and per-frame cell-slice constants chosen
   during development (a 70x70 grid, 200 cells recomputed per frame).
   If it feels sluggish, that's exactly the kind of feedback needed to
   retune those numbers.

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
  **Points on Map**, **Planned Patterns** (the dashed outlines showing
  each pattern's true shape), and **Replay** (hides the loaded session's
  route/position/replayed-emitters as one group - unchecking it does NOT
  pause or stop playback, only what's drawn on the map, so you can keep a
  replay running in the background while looking at something else, or
  compare a live flight against the map without the recorded one
  cluttering it).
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
    ring (both on the 2D map and the 3D view) could never actually be
    turned on for any emitter, and nothing had a real height for
    line-of-sight calculations to use. Set range to 0 for no ring.
  - **Fly Pattern Here** submenu (New Airborne Emitter / Main Aircraft
    (SUT)) - Circle/Racetrack/Figure-8, right here, no trip to the
    Patterns tab needed. Picking one pops a small dialog (session 36,
    user ask: "make an option where can set how big the pattern should
    be") to set dimensions/altitude/speed/repeat before it starts,
    pre-filled with sensible defaults - Cancel starts nothing. For the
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
  applies per basemap layer (Satellite/Standard/Terrain, below) - zoom
  out on Satellite still reaches the whole planet (it was fetched at
  world scope), but Standard/Terrain (fetched for India only so far)
  floor out at India's own edge instead of growing blank margin past it.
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

**Each airborne emitter now gets a permanent "E1"/"E2"/"E3"... label and
its own distinct color the instant it's added (session 54)** - stable for
as long as that emitter exists, even as others are added/removed around
it, and used consistently everywhere it appears: the map (marker, trail,
and planned-pattern preview all match), the table's own "#" column below
(colored badge), and the Active Routes/Cross-Reference tables' name
columns. Before this, every airborne emitter shared one color and could
be genuinely hard to tell apart on the map with several running at once.
The map also now shows a small legend (top-right, appears once there's
something to show) listing every airborne emitter's label/name/color,
the SUT, and the planned-pattern-vs-actual-trail line styles.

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
  Computed from real slant range, real terrain occlusion (the same
  1Hz-throttled line-of-sight check that already feeds the 3D view's
  colored LOS lines), and the SUT's own aspect-dependent radar cross-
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
  - **Radar profile** (session 76): a new combo next to **Aircraft** on
    the FlightGear launcher panel on the **Aircraft (SUT) tab** sets the
    SUT's own radar-cross-section preset - **Small fighter**, **Large
    aircraft** (the default), or **Low-observable** - each with its own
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
       (roughly 77.0-77.3 E, 28.4-28.8 N - real terrain data lives here,
       see "3D Map" above) with **Radar type** set to one of the three
       presets (not None).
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
  columns right after **Detection %**, for **airborne emitters only**
  (always "--" for Static/Marine/Ship - they have no antenna array).
  This is a *different physical mechanism* from **Detection %**: it
  models a Radar Warning Receiver passively picking up a transmission
  directly, not a radar detecting a reflection - so it's a plain
  **Yes/No**, not a percentage, and it depends on the 8-antenna array
  geometry from the earlier antenna-array-geometry work (which side of
  the aircraft the signal comes from, and whether that side's antenna
  is blind at that elevation) as well as each side's own preset range.
  - **SUT RWR**: does the SUT's own antenna array detect this emitter's
    transmission (uses the emitter's own **Radar type** preset).
  - **Emitter RWR**: does this emitter's own antenna array detect the
    SUT's transmission (uses the SUT's new **Transmit profile** preset,
    below) - i.e. can the emitter "hear" the SUT coming.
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
  **RWR Scope window** (session 78 - sub-project B3, the last piece of
  the three-part RWR decomposition): a small circular display, like a
  cockpit Radar Warning Receiver indicator, opens as its own window
  alongside Map and 3D View (see the dock/float window notes above). 8
  wedges around a center aircraft dot, nose always pointing up (it's
  heading-relative, so it turns with you automatically). Each wedge's
  shading shows whether that direction is covered by a top-mounted or
  belly-mounted antenna; a wedge lights up bright red only while **SUT
  RWR** (above) is currently **Yes** for an emitter in that direction -
  hover a lit wedge to see which emitter(s) ("E1", "E2", ...) are there.
  Shows only the **SUT RWR** direction (your own aircraft's instrument) -
  **Emitter RWR** has no scope of its own, since that's a different
  aircraft's own receiver for every different emitter; it stays a table
  column. **Not yet visually confirmed live** - same caveat as SUT
  RWR/Emitter RWR above. **Please check once:** with an airborne emitter
  detected (per the check above), confirm a wedge actually lights up on
  the scope in roughly the right direction, and confirm it turns back off
  once the emitter flies out of range or out of view - a wedge that stays
  lit after the emitter is gone was a real bug found and fixed this
  session, worth specifically watching for.
  **EOIR %** (session 80 - first of three follow-on sub-projects, see
  `PROGRESS_LOG.md`): a new column, for **airborne emitters only** (same
  "--" rule as SUT RWR/Emitter RWR for Static/Marine/Ship). Yet another
  *different* physical mechanism from both Detection % (radar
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
    waypoint (or leg/turn phase, for a Circle/Racetrack/Figure-8 pattern -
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
  covers that) - AOA is blank on a side with no heading (Static/Marine/
  Ship have none). Its own **Detection %** column (session 76) always
  shows "--" - emitter-vs-emitter detection probability is out of scope
  for this sub-project (see the Detection % entry above).

### Patterns

A dedicated way to fly Circle/Racetrack/Figure-8 (or a hand-built Custom
Waypoints route) without first placing an emitter, opening its dialog, and
clicking Generate - each card shows exactly the dimensions that define its
shape (diameter, or length/diameter, or loop diameter, plus orientation
where relevant), a center lat/lon (**Use Aircraft Position** fills it from
where you currently are, if connected), altitude, speed, and whether to
**Repeat** forever or fly it once. Default dimensions were raised session
33 (circle 10km diameter, racetrack 15km x 8km, figure-8 8km loop
diameter) - room enough for a fast aircraft's real turn radius at typical
pattern speeds. Two buttons per card:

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

- **Fuel**: **Unlimited Fuel** toggle (freezes fuel burn), **Refuel All
  Tanks** (one-click, works whether or not unlimited fuel is on).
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
