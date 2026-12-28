# FlightCore - How to Use

Everything the app actually does, window by window. For getting it
installed in the first place, see `INSTALL.md`.

---

## Connecting

1. Launch FlightCore (`python main.py`). It opens the **Welcome** window
   first (see "Startup: the Welcome window" below), which launches
   FlightGear for you automatically if fgfs.exe/FG_ROOT are already set
   (Scenario Properties > FlightGear - set them there once; they're
   remembered). If they aren't set yet, or you'd rather start FlightGear
   yourself, use `.\scripts\Launch-FlightGear-India.ps1` (starts you over
   India with real scenery downloading and every flag FlightCore needs
   already set) or your own setup with the flags from `README.md`'s
   "Launching FlightGear" section.
2. Create or open a scenario (or Quick Fly) in the Welcome window. The
   workspace opens and **connects automatically** using the Host/Telemetry
   UDP port/Telnet port from **Tools > Connection Settings...** (defaults
   `127.0.0.1`, `5500`, `5501` - they match the auto-launch,
   `Launch-FlightGear-India.ps1` and the README flags out of the box).
   Those three values are not saved between runs. **Connect** and
   **Disconnect** are the button on the right of the status bar - use it to
   reconnect after changing them.
3. Live Telemetry should start updating within a second or two. If
   nothing happens: check the **Console** dock (Tools > Console) for the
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

## Startup: the Welcome window

While FlightCore loads (a few seconds, longer on the first start after a
reboot) a **splash screen** shows the FlightCore logo, what it is loading
and a progress bar. It closes by itself when the Welcome window appears;
clicking it just hides it early.

FlightCore then opens on a **Welcome** window instead of the workspace. It
checks whether FlightGear is already running (and connects if so), and
offers these buttons. If FlightGear isn't running, it starts once you pick a
scenario, **at that scenario's start point** (see below):

- **Create a Scenario...** opens the New Scenario wizard: name,
  description, folder, start and stop time (UTC), SUT aircraft, and the
  start position - **in the air** at a point with altitude, speed and
  heading (the default for a new scenario: over the default airport at
  3000 ft and 250 kt), or **on a runway** at an airport (an optional runway
  field; blank lets FlightGear pick the active runway, and the aircraft
  faces down that runway). An in-air start uses FlightGear's own in-air
  positioning, so the aircraft starts flying at that speed (since session
  110; before, an in-air start from the ground could dive into the
  ground). The autopilot is not engaged: the aircraft flies hands-off
  until you or a route/pattern takes over. Fields with a problem are
  outlined in red with the reason underneath; the **Create** button saves
  the scenario file and opens the workspace.
- **Open a Scenario...** and the **Recent scenarios** list open saved
  `.json` scenario files, including files saved before this update (their
  emitters and SUT settings load; the period and start position take
  defaults).
- **Quick Fly (Live Mode)** first asks where to start: latitude, longitude,
  altitude, speed and heading (press **Fly**). The box remembers what you
  entered for next time; the first time it is filled with the map centre at
  3000 ft and 250 kt. It then starts an unsaved scenario there and unpauses
  FlightGear straight away, like the old Live Mode: no stop time, fly and
  add emitters as you go.
- **How to Use FlightCore** opens this file. **Exit** quits.

- **FlightGear starts on its own, at the start point.** As soon as the
  window opens it checks whether FlightGear is **already running**
  (something answering on the telnet port, e.g. one you started with
  `Launch-FlightGear-India.ps1`). If so, it connects to that one instead
  of starting a second copy, and moves the aircraft to the scenario's start
  point when you open one. Otherwise FlightGear is launched when you
  create, open or Quick Fly a scenario, **directly at its start point**: an
  in-air start begins in the air at the start point's position, altitude,
  speed and heading (towards waypoint 1 when the scenario has a route), so
  FlightGear never loads at an airport first; a runway start begins on
  that airport's runway. The rest comes from Scenario Properties >
  FlightGear (fgfs.exe, FG_ROOT, TerraSync folder, the scenario's SUT
  aircraft, chase view, Auto Start Engine(s), emitter feed). The
  FlightGear tab's own **Launch** button also starts at the open
  scenario's start point.
- **Waiting for FlightGear to finish loading.** "FlightGear: Running"
  only means the program has started. FlightGear can take a minute or
  more to load before it can be controlled, so the status line says
  "waiting for it to finish loading..." until FlightGear actually
  answers on its telnet port. After 2 minutes FlightCore stops waiting and
  says so; the buttons still work and connect again when used.
- If fgfs.exe/FG_ROOT aren't set yet, FlightGear doesn't start, or it
  stops while loading, the status line says so and the window stays usable.
- If the saved FG_HOME folder looks wrong (missing, not a folder, or inside
  the temp folder), a banner offers **Use the default folder** or
  **Dismiss**.
- Closing the Welcome window with its title-bar X quits FlightCore and
  stops the FlightGear it launched (a FlightGear you started yourself is
  left running).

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

### Move SUT Here... (map right-click)

The map's right-click menu offers **Move SUT Here...** first, always (it
isn't tied to any mode any more). It sets the SUT's altitude/heading/speed
and moves it there - no takeoff, no taxiing, no manual positioning first.
Since session 110 this uses FlightGear's own in-air positioning (the same
as an in-air scenario start), which rebuilds the flight model at the new
speed and heading and takes a moment; the earlier direct move left the
aircraft with its old velocity. The "Teleport aircraft to start" checkbox on
pattern starts uses the same in-air positioning (see Patterns). It still needs
FlightGear connected (this app has no flight physics
of its own). Works for any kind of scenario afterward: add emitters, start a
pattern, or just fly manually from that point. It is also the fallback when
a runway start can't be placed: the status bar shows FlightGear's reply,
and this menu entry puts the SUT where you want it.

## The workspace

Once a scenario is open, the main window looks like STK's: a menu bar, two
toolbars, an Object Browser on the left, the 2D map and FlightGear side by
side in the middle, a Timeline along the bottom and a status bar.

**Menu bar**
- **File**: New Scenario... (Ctrl+N), Open Scenario... (Ctrl+O), Open Recent,
  Save (Ctrl+S), Save As... (Ctrl+Shift+S), Close Scenario, Open Recorded
  Flight (Replay)..., Exit.
- **Edit**: Rename... (F2), Delete (Del), Properties... (Alt+Enter) for the
  object selected in the Object Browser or on the map.
- **View**: one entry per dock (below), and **Layout**.
- **Insert**: Insert Object... (Ctrl+I) and one entry per object type.
- **Scenario**: Scenario Properties..., SUT Properties..., Reset to Start.
- **Analysis**: Coverage Figures of Merit, Chains (both open the Emitters
  dock), Flight Log Sessions..., Export PDW dump...
- **Tools**: Connection Settings..., FlightGear Settings..., Install Emitter
  Control Script, Platform Library..., Stop FlightGear, Property Tree,
  Console.
- **Window**: Reset Layout.
- **Help**: How to Use FlightCore, About FlightCore.

**Toolbars**: the first holds New, Open, Save and Insert Object; the second
is the animation toolbar (see "Animation toolbar and scenario time").

**Object Browser** (left): the tree of everything in the scenario - see
"Object Browser and Properties windows".

**The 2D Map, the 3D View and FlightGear** are three docks in the middle of
the window (session 123). By default the **2D Map** and the **3D View** sit
side by side, half the width each, and **FlightGear** is a tab behind the 2D
Map (click its tab, or **View > Layout > FlightGear**; **View > Layout > Map**
brings the map back to the front).
- **Drag a dock by its title** to another edge of the middle area, or onto
  another dock to share its tabs (for example the 3D View behind the 2D Map).
- **Close** a dock with its X: **View > Layout > Map / FlightGear** reopens
  the 2D Map or FlightGear, **View > 3D View** reopens the 3D View.
- The **2D Map** can also float as its own window (double-click its title).
  FlightGear and the 3D View don't float; the 3D View has its own **Pop out**
  button instead.
- The **3D View opens by itself** when FlightCore starts, unless you closed
  it last time.
- When the 2D Map is narrow its two button rows scroll sideways.
- Leaving the FlightGear tab hides its embedded window but FlightGear keeps
  running; the tab reads **FlightGear (running)** while it does. If
  FlightGear isn't running, its tab shows a **Launch FlightGear** button;
  launching never switches tabs.
- FlightGear's drawing rate is capped so it doesn't slow the 3D View
  (they share the graphics card): 30 frames a second while its tab is
  showing, 20 while hidden. Its flight model still runs at full rate;
  only the picture is drawn less often.

**Docks**: Telemetry, Autopilot, Navigation, Patterns, Emitters, RWR Scope
and Property Tree on the right, Data Logging, Replay and Console at the
bottom. They are hidden until you tick them in **View**; each can be docked,
tabbed or floated. The Timeline dock is open by default.

**Status bar**: transient messages on the left; on the right, the scenario
name, FlightGear's process state, the connection state, the
**Connect**/**Disconnect** button and the **Screenshot** button.

**Window > Reset Layout** puts every dock, toolbar and the layout back to the
default (2D Map and 3D View side by side, FlightGear behind the 2D Map). The
window layout (sizes, docks, and where the 2D Map, 3D View and FlightGear
sit) is remembered between runs.

## Object Browser and Properties windows

**The tree.** Top row: the scenario. Under it the **SUT** (your aircraft),
which has a **Route** row (it opens SUT Properties > Basic > FlightGear Route), then the
groups **Aircraft**, **Facilities**, **Ships**, **Marine craft** and
**Map points** (waypoints, destinations, airports). Each emitter has a
**Radar** and an **EOIR** sensor child row. Each row shows the same icon its
marker has on the map.

**Selection is shared with the map**: click a row and the marker is
highlighted on the map; click a marker on the map and its row is selected.
Clicking empty map keeps the current selection (every pan starts with a
click on empty map).

**Finding an object: double-click its row** (or right-click > **Zoom To**).
The 2D Map centres on it and yellow rings pulse round it for a couple of
seconds, so it stands out among many emitters; when the 3D View is open its
camera turns to look at it too. (Double-clicking the Scenario row or the
SUT's Route row still opens their Properties.)

**Right-click** a row for **Properties...**, **Rename...**, **Delete**,
**Zoom To** and (for aircraft) **Follow in 3D**. Shortcuts: **F2** renames,
**Del** deletes, **Alt+Enter** opens Properties (also under the Edit menu).

**Properties windows** don't block the rest of the app: you can keep flying,
move the map and open several at once. Each has a page tree on the left and
the page on the right, grouped the way STK groups them (**Basic**, **2D
Graphics**, **3D Graphics**). Clicking a group name shows its first page.
- Scenario Properties (Scenario menu): **Basic** > **Time** (start and stop),
  **Units** (see below), **Terrain** and **Description** (name and notes); **2D Graphics** >
  **Global Attributes** and **Fonts**; **3D Graphics** > **Global
  Attributes**, **Fonts** and **Models** (the Platform Library);
  **Environment**; **RF** > **Environment** (rain), **Radar Cross Section**
  and **Radar Clutter**; **FlightGear**.
- SUT Properties (Scenario menu): **Basic** > **Start Position** and
  **Route**; **Signature**; **Attachments**.
- Facility, Ship and Marine craft: **Basic** > **Position**, **AzElMask** and
  **Description**; **Attachments**; **2D Graphics** > **Range**; **3D
  Graphics** > **Model**.
- Aircraft: **Basic** > **Definition**, **Route** and **Description**;
  **Attachments**; **2D Graphics** > **Range**; **3D Graphics** > **Model**.
- Radars, sensors, antennas, transmitters and receivers each have their own
  window (see their sections below).
- Map points (waypoint, destination, airport) have a small name-only window.

### Units (Scenario Properties > Basic > Units)

Each scenario chooses how numbers are shown and typed, like STK's
Basic > Units. The choice is saved in the scenario file and applies as soon
as you press Apply or OK, everywhere at once: property pages, route tables,
dialogs, the map's cursor readout, scale bar and range-ring labels, the
Telemetry panel, the Emitters results, the RWR scope, status messages and
reports.

| Choice | Options (first is the default) |
|---|---|
| Distance | km, nautical miles (nmi), statute miles (mi) |
| Altitude | Feet in the air, metres on the ground; All metres; All feet |
| Speed | kt, km/h, m/s, mph |
| Position | Decimal degrees, degrees-minutes-seconds, MGRS |

- **Altitude** covers flight altitudes (the SUT, routes, waypoints,
  aircraft, patterns, cloud bases, rain top). **Heights on the ground**
  (mast height, ground elevation, terrain heights, fixed antenna altitude,
  viewshed height) use metres unless you pick All feet. **Climb** follows
  altitude: ft/min with feet, m/s with metres.
- **Short distances** (visibility, "within 120 m", cross-track error,
  terrain-edit widths, turn radius in the Telemetry panel) use metres with
  km and feet with nautical or statute miles.
- **Position**: the format combo on a Facility/Ship/Marine **Position** page
  is the same setting, so changing it there changes the scenario's choice
  (and marks the scenario modified). A scenario saved before Units existed
  starts with the format you last chose on a Position page.
- **Nothing is converted in the file.** Ranges stay in km, flight altitudes
  in ft, ground heights in m and speeds in kt inside the scenario, the
  database and FlightGear commands, so switching units back and forth never
  changes a stored number, and a scenario with nautical miles opens the same
  on another PC.
- **Not switched** (as in STK): dB, dBm, dBi, frequencies, pulse times,
  angles in degrees, antenna sizes and body-mask mount offsets (equipment
  sizes in metres), radar unambiguous velocity (m/s), the terrain import
  dialog's height unit (it describes the file), the Autopilot panel's
  target box (FlightGear's own value for the chosen mode: ft, ft/min,
  degrees, kt or Mach), and the pattern "Dimensions" text kept in the flight
  log (km). Latitude/longitude columns in tables stay decimal degrees.
- With the defaults a scenario looks as before, except: the Telemetry
  panel shows vertical speed in ft/min (was fps) and its turn radius in
  metres (was feet), latitude/longitude as one **Position** line; the Route
  Manager's distance column shows km (was FlightGear's nm); the rain top is
  shown in feet (was km).

**What the new pages show:**
- **Terrain** lists every DTED tile line of sight uses (file, level, corners,
  post spacing) and any file it skipped. **Import Terrain...** (it was
  Import DTED...; DTED files still go to the DTED import), **Terrain Editor**
  and **Download Region Scenery...** are the Tools > Terrain commands;
  **Reload** re-scans the terrain folder. See **Terrain Import and Editing**.
- **Global Attributes** has a tick box for each map layer (SUT aircraft and
  trail, emitter trails, points on map, planned patterns, replay, sensor
  coverage, comm links). They are the same switches as the map's Show boxes
  and the View menu: change one and the other follows.
- **3D Graphics > Global Attributes** has the 3D View's toolbar switches
  (beams, access, reasons, cut beams, fence, viewshed, trails, routes,
  contours, labels) and the Rings choice. The page and the toolbar are the
  same switches. They are saved with the scenario and come back when it
  opens; a scenario saved before this keeps the toolbar as you last left
  it. **Contours** hides every object's extra range rings in 3D (their 2D
  rings stay). Edit mode is not saved.
- **2D Graphics > Fonts** and **3D Graphics > Fonts** set the **Small**,
  **Medium** and **Large** fonts: font, size (points on the map, screen
  pixels in 3D), Bold, Italic. The fonts come from those installed in
  Windows. On the map, Small is the grid labels, Medium the object labels,
  route labels and legend, Large the "No map loaded" message. In 3D,
  object labels use Medium and access labels Small. The 3D page also has
  the **Text outline** (None, Thin, Thick) and its colour, the halo that
  keeps labels readable over terrain. Saved with the scenario.
- Each object's **2D Graphics > Attributes > Label font** (Medium by
  default) picks Small or Large for its label, on the map and in 3D. Its
  contour distance labels use one size smaller.
- **Position** (Facility, Ship, Marine craft) shows the **ground height**
  under the site from DTED (or says there is no terrain data, so sea level is
  used) and the **antenna height above sea level** (ground plus mast). Both
  follow your edits before you Apply.
- **AzElMask** charts the terrain horizon around the antenna: for each
  azimuth, the lowest elevation angle a target must be above to be seen past
  the terrain, out to the radio horizon of a 20 km-high target (about 600 km
  for a 10 m mast). It is the mask line of sight uses, so it shows the applied
  position: Apply first after moving the platform. Under the chart: the highest
  and lowest angles and their azimuths, the mask's build status, and the
  **3D viewshed** box (see "Terrain and Body Masking" below).
- **Description** holds free-text notes. Notes are saved in the scenario file.
- **Range** holds the detection range ring: it moved from Basic to
  **2D Graphics > Range** on the emitter Properties window. The Add
  Emitter dialog shows it in a **Range Ring** box.

Buttons are **OK**, **Cancel** and **Apply**. Closing the window with its X
acts as Cancel. A field with a problem is outlined and explained underneath,
and Apply is greyed out (with a tooltip saying why) until something changes.
A window opens wide enough for its widest page, never wider than the screen.

## Insert Object

**Insert > Insert Object...** (Ctrl+I, also on the toolbar) opens the Insert
Object dialog; the other Insert entries open it with that type already
chosen.

- **Types:** Aircraft, Facility, Ship, Marine craft, Waypoint, Destination,
  plus the attached types **Radar** and **Sensor** (see "Radars and sensors
  on platforms" below).
- **Methods:** **Click on 2D Map** (click the map after Insert; Esc cancels),
  **Define Properties** (type the position; Properties opens next),
  **From Airport Database** (pick one of FlightCore's airports) and
  **Insert Default** (the centre of the 2D map with the Platform Library's
  defaults). Aircraft, Facility, Ship and Marine craft offer all four.
  Waypoint offers the first three (no Insert Default). Destination offers
  only From Airport Database, because FlightGear's route manager takes a
  destination airport.
- Aircraft also asks for a starting **Altitude**.
- **Naming:** the type plus the lowest unused number: "Facility 1",
  "Facility 2", and so on.
- The new object is **selected** (on the map and in the Object Browser) and
  its **Properties window opens**, except for Insert Default, waypoints and
  destinations. A waypoint still asks for the altitude and speed to fly to it
  and joins FlightGear's route; a destination is set on the route manager
  (connect first).

## Animation toolbar and scenario time

### Scenario route and Start Scenario

A scenario can hold the aircraft's whole flight: start somewhere in mid-air,
fly a route with its own altitude and speed at each waypoint, and stop at the
end.

1. **Start point**: **Scenario > SUT Properties... > Basic > Start Position**,
   choose **Airborne**, and set the position, start altitude and start speed.
   (A route needs an airborne start.)
2. **Route**: **SUT Properties > Basic > Scenario Route**. Press **Pick on
   Map...**, click the waypoints on the 2D Map in order, then right-click >
   **Finish Route** (Esc cancels). The points fill the table. You can also
   type rows in, or use **Add** (a point 5 km on), **Remove**, **Move Up** and
   **Move Down**.
   - **Altitude** and **Speed** per waypoint. A blank altitude is filled in
     evenly between its neighbours; a blank speed keeps the previous leg's
     speed. A waypoint's speed is the speed flown on the leg that ends there.
   - The **last waypoint is the end**; it must have an altitude (the end
     altitude).
   - **Climb (ft/min)** shows the climb or descent each leg needs. It turns
     red above 1000 ft/min: the aircraft may arrive below or above the
     waypoint's altitude and keep climbing or descending after it.
   - Press **Apply**. With a route, the aircraft starts pointed at waypoint 1
     (the Start Position heading is used only without a route).
3. **On the 2D Map** the route shows as a dashed cyan line from **Start**
   through numbered waypoints with their altitudes (a filled-in altitude is
   shown in brackets). While the scenario sits at its start you can **drag a
   waypoint** to move it; the change marks the scenario as modified (save it
   to keep it).
4. **Opening the scenario** (or **Reset to Start**) puts the aircraft at the
   start point, in the air, paused, and shows a green **Start Scenario**
   button on the toolbar.
5. **Start Scenario** (or Play) un-pauses FlightGear, starts the clock and
   every airborne emitter, and the aircraft flies the route: smooth turns, a
   steady climb or descent along each leg arriving at each waypoint's
   altitude, and each leg's speed. Pause and Play work mid-run.
6. **At the last waypoint** everything pauses and the status bar says
   "Scenario finished". **Reset to Start** puts everything back for another
   run. The scenario's stop time still applies, whichever comes first.

Without a route, Start Scenario simply un-pauses.

- **Reset to Start** (also **Scenario > Reset to Start**): the aircraft goes
  back to the start position, the clock to the scenario's start time,
  airborne emitters to the starts of their routes, the Timeline empties, and
  the scenario is paused.
- **Play/Pause** and **Slower**/**Faster** (1x, 2x, 4x, 8x) need FlightGear
  connected; while disconnected they are greyed out and their tooltip says
  "connect to FlightGear first".
- The **UTC clock** follows FlightGear's own clock (/sim/time/gmt), so a
  pause or speed change made in either one shows in both.
- **FlightGear always starts at local noon** (session 123): it is launched
  with `--timeofday=noon`, and a scenario start, Reset to Start or Quick Fly
  sets FlightGear to noon at the start position's longitude on the
  scenario's start date. The toolbar clock still shows the scenario's own
  start time (for example 22:00 UTC); FlightGear's sky simply shows noon,
  and both run on together from there. A **Time of Day** button on the
  Environment page still moves both clocks to that time of day.
- Changes made inside FlightGear itself - its **P** key and its **a**/**A**
  speed keys - show up on the toolbar within about a second. The speed label
  shows FlightGear's real rate (for example "16x"); Faster/Slower step on from
  the nearest of 1x/2x/4x/8x.
- **Airborne emitters** stop when the scenario is paused and speed up with
  the scenario, the same as FlightGear.
- When the clock passes the scenario's stop time, FlightGear pauses and a bar
  appears: **Scenario period ended at ...**. **Extend by 1 hour** moves the
  stop time on (saved with the scenario); **Keep flying (no stop time)**
  carries on until you reset or reopen the scenario.
- **Replay:** when a recorded flight is loaded the same toolbar switches to
  Replay: step back / step forward, **Play in reverse**, a slider to seek,
  replay speed 0.5x-20x, and **Exit Replay** to return to live.

## Timeline

A dock along the bottom with one row per emitter on the scenario's time axis.
- A **red** bar is a time when the emitter detects the SUT (radar detection
  or EOIR at 50% or better).
- An **amber** bar is a time when the SUT's RWR detects that emitter.
- The bars **grow while the scenario plays** and stop while it is paused or
  telemetry is stale.
- A cyan cursor marks the current time.
- The wheel scrolls, **Ctrl+wheel** zooms, and the **Zoom in**, **Zoom out**
  and **Fit** buttons do the same.
- **Reset to Start**, and opening or creating a scenario, clear it.
- In **Replay** the rows say "not recorded" (a recording keeps positions, not
  detections), and clicking the Timeline seeks the replay to that time.

## Look & feel

One theme file (`fgcore/gui/theme.qss`) styles the whole app, with a dark
background and a cyan accent. Text is Segoe UI; live numbers (telemetry,
readouts, the clock) are Cascadia Mono, falling back to Consolas. The icons
are FlightCore's own, drawn with a thin dark outline so they stay readable
on a light background too. The Start menu and desktop shortcuts, the
taskbar button (also when pinned), the setup program, its entry in
Windows' installed apps and the 3D viewer (fc3d.exe) all show the
FlightCore logo, not Python's or a blank program icon. A field with a problem is outlined in red with the
reason written underneath it, and a greyed-out control says why in its
tooltip.

## FlightGear and the map

FlightGear's 3D view is the FlightGear dock of the workspace, a tab behind
the 2D Map by default (see "The workspace" and **View > Layout**). If
FlightGear isn't running it has a **Launch FlightGear** button.

### FlightGear launch/stop

Launches `fgfs.exe` directly as its own subprocess/window (not embedded -
same as running it by hand, just one click instead of typing flags) with
the same telemetry/telnet/TerraSync/airborne-start flags
`Launch-FlightGear-India.ps1` uses.

1. Open **Scenario Properties > FlightGear** (or **Tools > FlightGear Settings...**) and set **fgfs.exe** and **FG_ROOT** (the data folder) via Browse - these
   persist across restarts, same as the Emitters section's FG_HOME field.
   **TerraSync scenery cache** is optional (created automatically if set).
2. Set the **Airport** (ICAO, defaults to `VABB`). FlightGear 2024.1's
   airport database has no **VOBL** (Kempegowda), Mysuru or Hubballi; for
   Bengaluru use **VOBG** (HAL). Given a code it doesn't know, FlightGear
   quietly starts at KSFO (San Francisco), so since session 111
   FlightCore asks before launching with one.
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
   **Offline scenery only** (off by default, session 111): starts FlightGear
   with its scenery downloader switched off (`--disable-terrasync`) and
   reads only the scenery already in the TerraSync folder
   (`--fg-scenery=`). Tick it when there's no internet, after downloading
   the region with **Tools > Terrain > Download Region Scenery...** (see
   "Offline terrain" below). Launch-time only, like Auto Start Engine(s).
   **FlightGear paths and offline scenery (offline installers):** when no
   FlightGear path is saved, FlightCore uses the FlightGear installed with
   it (the FlightCore setup's "FlightGear" component: program, data and
   TerraSync scenery under the install folder). Offline scenery only is now
   on by default and stays as you set it afterwards. See INSTALL.md.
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

### Offline terrain (Tools > Terrain)

Two separate things use terrain, and each has its own offline data:

- **FlightGear's 3D view** draws the ground from FlightGear's own scenery
  tiles. Normally FlightGear downloads them live while you fly.
- **FlightCore's maths** (line-of-sight, radar detection, RWR, EO/IR,
  Coverage, Chains) reads DTED elevation files from
  `terrain_data\dted\` in the project folder.

**Tools > Terrain > Download Region Scenery...** downloads FlightGear's
scenery for a region ahead of time into the TerraSync folder set in
FlightGear Settings: ground mesh, objects, the 3D models they use, and
world airport data. Pick **Karnataka** or **Custom box** and type the
south/west/north/east edges, then **Download**. Karnataka is 40 tiles,
about 270 MB. Every file is checked against FlightGear's own checksum,
files already there are skipped, and **Cancel** stops after the current
file, so **Download** again resumes. Then tick **Offline scenery only**
in the launcher and FlightGear flies there with no internet. Checked
live: launched offline at VOBG, the scenery loaded in 36 s, and
FlightGear's ground height there was 881.4 m against 881.0 m from the
DTED.

**DTED for the maths.** Karnataka ships as DTED Level 2 (1 arc-second,
about 30 m posts): 39 tiles, about 1 GB, in `terrain_data\dted\e074\` to
`e078\` (the 40th tile, 11N 74E, is open sea). It's built from the
Copernicus GLO-30 elevation model (ESA/EU, free, no login), copied post
for post with no resampling. Git doesn't hold it (too big), so copy the
project folder, `terrain_data` included, to move FlightCore to another
machine. Everywhere else the bundled Delhi patch is used, and outside
both the ground counts as sea level.

**Tools > Terrain > Import Terrain...** (this command was called Import DTED
before E2; it still takes DTED, and now also GeoTIFF, `.hgt` and the other
formats listed under **Terrain Import and Editing**) copies your own `.dt0`,
`.dt1` or `.dt2` files into `terrain_data\dted\imported\`, renamed by the tile's
own header (e.g. `imported\e077\n12.dt2`). Line-of-sight uses them
straight away. Where two files cover the same 1-degree tile, the finer
one wins (Level 2 over Level 1). A file that isn't valid DTED is skipped
and named in the result message.

**Tools > Terrain > Terrain Status...** shows how many DTED tiles are in
use, by level, and the area they cover. **Show Details** lists every file.

Not covered: FlightGear's 3D view doesn't use your DTED. It builds its
ground from its own scenery tiles (made from SRTM elevation), and
turning DTED into FlightGear scenery needs FlightGear's TerraGear
toolchain. So DTED drives the maths and FlightGear's scenery drives the
picture. Both come from satellite elevation data, so they agree closely,
but not post for post.

To build DTED for another region, see
`fgcore\los\terrain_prep\README.md`.

### Replay

Plays back a previously logged session's recorded flight - on the map, and
optionally inside FlightGear's own 3D view too. Read-only against the log
database - loading or playing a replay never writes a telemetry row. Open
**File > Open Recorded Flight (Replay)...** to show the **Replay** dock, pick
the session there, and play it with the animation toolbar:

- **Refresh** to list logged sessions (same list Data Logging uses), pick
  one, **Load** - draws its full recorded path on the map as a dashed
  purple line, switches the animation toolbar to Replay, and (session 28) also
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

**The animation toolbar** is the transport (only live once a session is
loaded): step back/forward, **Play in reverse**, **Play/Pause**, a slider to
seek, a speed of 0.5x-20x (a seek or step always jumps immediately), and
**Exit Replay**, which clears the replayed route/SUT/emitters off the 2D map
and the FlightGear ghost(s) and returns to live.

### The map

- **Scenario options tree** (directly above the map, in both modes):
  drag or click-to-arm Emitters, Waypoints and Patterns
  onto the map - see "The scenario options tree" under "Startup: the
  Welcome window" near the top of this file.
- **Compass** (session 89): a small "N"/"E" indicator in the map's
  top-left corner, always on - the map never rotates (only aircraft/
  emitter icons spin to show heading), so this is a fixed reference, not
  something that updates live.
- **Scale bar** (bottom-left corner): its length follows the zoom and the
  latitude. It is always a round 1, 2 or 5 times a power of ten (50 m,
  200 m, 1 km, 20 km, ...), between about 80 and 200 pixels long, labelled
  in metres below 1 km and in kilometres from 1 km up.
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
    pattern starts. Since session 131 the checkbox is also on every
    card in the Patterns dock (all six kinds), and a teleport now
    **pauses**: FlightGear is moved to the pattern's start point,
    pointing along the pattern's first leg, at the altitude and speed
    you set, and waits there paused. The toolbar shows a **Start
    Pattern** button (Play does the same): press it to unpause, engage
    Speed/Altitude Hold and start flying the pattern. Stop SUT Pattern
    while it waits cancels it. The status bar briefly reads "Teleporting to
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
    the same way in every scenario. Panning while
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

## Live panels

**Telemetry**, **Autopilot** and **Navigation** are docks, opened from **View**.
The **Route Manager** is **Scenario > SUT Properties... > Basic > FlightGear Route**.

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

### Planned routes for airborne emitters

An airborne emitter (Aircraft) can carry its own planned route, like an STK
aircraft: it is saved with the scenario, flown from **Start Scenario**, and
put back by **Reset to Start**.

1. Open the aircraft's **Properties > Basic > Route**.
2. **Route type**:
   - **None**: as before; the aircraft holds still until you give it a live
     command in the Flight Control window.
   - **Waypoints**: a table. **Pick on Map** (click the points on the 2D Map,
     then right-click > **Finish Route**), or type rows, or **Add / Remove /
     Move Up / Move Down**.
   - **Pattern**: circle, racetrack, figure-8, S-turn or stand-off orbit.
     **Pick Centre on Map** sets the centre, **Size...** its radius or legs,
     plus its altitude and speed. **Convert to waypoints** turns it into an
     editable table.
3. Waypoint columns:

   | Column | Blank means |
   |---|---|
   | Latitude, Longitude | (required) |
   | Altitude (ft) | spread evenly between its neighbours |
   | Speed (kt) | keep the previous waypoint's speed (waypoint 1 needs one) |
   | Turn radius (km) | worked out from the speed at a normal bank |
   | Accel (kt/s) | the speed change is spread evenly over the leg |
   | Climb (ft/min) | read-only; red above 1000 ft/min |
   | Arrival | read-only; minutes:seconds after Start Scenario |

   A row whose acceleration can't fit in its leg turns red with a message.
4. **At the end**: **Repeat** (loop back to waypoint 1), **Circle over the
   last waypoint**, or **Stop there**. Patterns always loop (an S-turn flies
   once, then holds).
5. Press **Apply**. The route shows on the 2D Map as a dashed amber line with
   numbered dots and "<name> route"; drag a dot to move that waypoint (an
   open Route page follows).
6. **Start Scenario** flies every planned route; pause and Play work as
   usual. **Reset to Start** puts each aircraft back at its route's start.
7. A live command from the Flight Control window (fly-to, pattern, speed)
   takes that aircraft off its plan for the rest of the run; the Route page
   says so. **Reset to Start** hands it back to its plan.

**Corner rounding fix (all custom routes):** route corners used to be
rounded with the wrong formula, which was only right at 90°. Gentle turns
were cut far too short and sharp ones started far too early. Corners now
follow the turn radius exactly. Very sharp corners (above 135°) are
tightened so the aircraft doesn't turn back miles before the waypoint. This
also changes the shape of custom patterns and the SUT's scenario route a
little.

### Facility, Ship and Marine positions

**Properties > Basic > Position** of a Facility, Ship or Marine craft:

- **Coordinates**: **Decimal degrees**, **Degrees-minutes-seconds** (type
  e.g. 12°58'21.4"N; spaces, colons, a minus sign or N/S/E/W also work) or
  **MGRS grid** (e.g. 43P GQ 12345 67890; spaces optional, 1-5 digits per
  axis). Text that can't be read shows in red and blocks Apply. Positions
  are still stored in decimal degrees. The format you choose is remembered
  for the whole app. MGRS covers 80°S to 84°N; outside that it shows "-".
  A typed MGRS reference is stored at the centre of its square.
- **Pick on Map**: click the 2D Map once to move the platform there, then
  Apply or OK (Esc cancels the click).
- **Altitude** (Facility only; Ships and Marine craft float at sea level):
  - **On terrain + mast height** (the default): the antenna is the mast
    height above the ground.
  - **Fixed altitude above sea level** (m): for a radar on a building or a
    hilltop, or when no terrain is loaded. Detection, line of sight, terrain
    masking and the 3D View use this altitude; the mast height is then
    ignored (greyed out).

### Per-object graphics (2D Graphics and 3D Graphics pages)

Every emitter (Facility, Aircraft, Ship, Marine) and the SUT has its own look,
set in its **Properties**. An object nobody has touched keeps today's look.

**2D Graphics > Attributes**
- **Show on the 2D Map and in the 3D View**: untick to hide the object
  (3D Graphics can override this for the 3D View). A hidden emitter still detects, still counts for
  Coverage and Chains, and still feeds the RWR; only its drawing goes.
- **Colour**: **Choose...** a colour for its symbol, label, range ring,
  contours, trail and route line. **Automatic** goes back to the per-kind
  colour.
- **Symbol** and **Size** (emitters only): circle, square, diamond, triangle,
  star or cross; Small, Medium (default) or Large.
- **Label**: Name, Short id (e.g. A1), Short id and name (the default),
  Custom text (up to 40 characters; empty text blocks Apply) or Off.
- **Line width**: 1-5 px for its route and trail; Default keeps today's width.

**2D Graphics > Contours** (emitters only): extra range rings round the
object, up to 10, each 0.1-2000 km. Type a distance and press **Add**;
select one and press **Remove**. **Style** solid or dashed; **Distance
labels** writes "25 km" on each ring; **N/E/S/W ticks** marks the four
directions. **Style** defaults to dashed.

**3D Graphics > Attributes**
- **Show in 3D**: Same as the 2D Map, Shown or Hidden.
- **Label in the 3D View**: the 3D View shows the name, unless the 2D label is
  Short id, Custom text or Off; untick for no 3D label.
- **Route line in the 3D View**: untick to leave this object's route out of
  the 3D View.

In the **3D View**: the colour paints the label and the sphere of an object
without a model (a model keeps its own textures), the range ring, trail,
route line and contours. Contours are draped on the terrain round ground
objects with distance labels, and fly level with an aircraft (without
distance labels there). Contours show even while the toolbar's Rings
button is off (like on the 2D Map); the Labels, Trails and Routes buttons
still turn those layers off (Labels hides the contour distance labels too).
The 3D View now also draws each airborne emitter's planned route and the
SUT's scenario route at their real altitudes.

The settings are saved with the scenario (scenario files from older
versions open with today's look).

## Emitters and Patterns

Both are docks, opened from **View**. Airborne Emitter Setup moved to
**Scenario Properties > FlightGear**, and the Platform Library to **Scenario
Properties > 3D Graphics > Models** (or **Tools > Platform Library...**). New
objects can also be added with **Insert > Insert Object...**.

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
  launched via FlightCore's own launcher (Scenario Properties > FlightGear, or the FlightGear tile) (adds a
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
  - needs FG_ROOT set in Scenario Properties > FlightGear first), and (2) restart FlightGear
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
  - **Export PDW dump...** (right-click a row): writes the pulses of a
    recorded Flight Log session for every radar in the scenario. See
    "PDW Stream and PDW dumps" below.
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
  "--" for a platform with no EOIR sensor attached (as of session 112 a
  Facility, Ship or Marine craft can carry an EOIR sensor too, so this
  column works for them; see "Radars and sensors on platforms" below). Yet another *different* physical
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
  replayed emitters - see "Replay") - a 25th real emitter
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

## Radars and sensors on platforms (attached objects)

Every platform (Aircraft, Facility, Ship, Marine craft) and the SUT can carry
any number of **Radars** and **Sensors**. They used to be a single radar and a
single EOIR setting stored on the platform itself; they are now separate
objects attached to it, each with its own name, settings and on/off switch.

### Adding one

- **Insert > Radar...** or **Insert > Sensor...** (or **Insert > Insert
  Object...**, group **Attached Objects**). The dialog asks **Attach to**
  (the SUT or any platform in the scenario) and then offers three methods:
  - **Insert Default** - the Platform Library's default radar or sensor for
    that platform type, named "Radar 1" / "Sensor 1" (next free number).
  - **Define Properties** - adds one with default values and opens its
    Properties window.
  - **From File...** - loads a radar or sensor you saved earlier with **Save
    to Library...** (see below).

### Object Browser

- Each platform, and the SUT, shows its attachments as child rows. A switched
  off one reads "Radar 1 (off)".
- Right-click an attachment: **Properties...**, **Rename...**, **Delete**,
  **Radiating** (radar) / **Active** (sensor) toggle, **Copy**, **Save to
  Library...**.
- Right-click a platform (or the SUT): **Insert Radar**, **Insert Sensor**,
  **Paste Attachment**.
- **Radiating** off is emission control: that radar neither detects nor is
  heard by any RWR, and its map wedge disappears.

### Radar Properties pages

**Basic**, **Mode**, **Antenna**, **Transmitter**, **Receiver**, **Clutter**, **Performance**.

- Basic holds the radar type, facing and sector (sector is relative to the
  nose on an aircraft). Transmitter/Receiver hold the optional real RF values
  (power, gain, frequency, bandwidth, noise figure, losses); with them filled
  in, detection uses the dBm link budget.
- **Performance** shows PRF, duty cycle, average power, unambiguous range,
  range resolution, the range at Pd 50% and Pd 90%, and a graph of Pd against
  range. For a platform's radar the target is the **SUT** (using its RCS
  signature); for the SUT's own radars the target is an **Aircraft** (the
  Platform Library's Aircraft signature). The page says which.

### Detailed RF settings (STK-style)

These settings follow STK's radar, transmitter, receiver and antenna pages.
None of them is on until you set it, so existing radars and links give exactly
the same results as before.

**Radar > Mode > Pulses and detection**
- **Pulse rate:** type the PRI, or pick PRF, Unambiguous range or Unambiguous
  velocity and type that instead. The others are worked out and shown below
  (range = c x PRI / 2, velocity = wavelength x PRF / 4). With velocity as
  your input, changing the frequency keeps the velocity and moves the PRI, as
  STK does.
- **Pulse length:** pulse width, or duty factor.
- **Number of pulses:** a number, or **Auto from the scan**. Auto counts the
  pulses that hit the target in one look: time on target x PRF. For a
  rotating or sector-scanning antenna the time on target comes from the
  beamwidth and the scan speed. For a fixed or tracking antenna it is the
  **Dwell** you type. "Pulses in use" shows the count used now. Auto needs
  real RF values (it needs the PRF).
- **Integration:** non-coherent or coherent. Coherent adds the pulses before
  the detector and gains the most.
- **Target model:** Swerling 0 (steady) to 4.
- **False-alarm rate:** the radar type's, or your own (for example 1e-6).

More pulses give longer detection ranges. Real radar spec sheets quote
multi-pulse ranges, so set the pulse count to match a spec sheet. For example,
16 pulses lift the test radar's 50% range from 153 km to 256 km.

**Polarization** (radar Transmitter page, transmitter Signal, receiver Link)
- Not modelled, Linear (with a tilt: 0 = horizontal, 90 = vertical, measured
  from the horizon), Right-hand circular or Left-hand circular.
- A mismatch between the sender and the receiver costs signal:
  - linear against linear: cos² of the tilt difference;
  - linear against circular: 3 dB;
  - opposite-hand circular: everything.
- The loss is never deeper than the receiver's **cross-pol leakage floor**
  (-60 dB by default).
- Applies to radar to RWR/ESM, links, jamming and interference.

**Additional gains and losses** (radar Transmitter page, transmitter
Signal, receiver Link)
- Named rows of dB (cable, radome, LNA...). Negative is a loss. The total
  adds to a transmitter's EIRP, a receiver's received power, or a radar's
  round trip (once).
- At most 20 rows. Names can be up to 40 characters.

**Antenna > Model > Back lobe**
- Tick **Absolute back-lobe gain** to give the lowest gain in any direction
  in dBi. Without it, only the sidelobe floor (dB below peak) applies.

**Radar > Clutter**
- **Ground clutter** on, the **Ground** around the radar (sea calm/rough,
  desert, farmland, woods, hills, mountains/city), an optional own
  reflectivity (gamma), and the **Clutter cancellation** of its Doppler/MTI
  processing in dB.
- **Ground: Scenario default** (new radars start on it) uses the ground set
  in **Scenario Properties > RF > Radar Clutter**. A saved radar keeps the
  ground it had. Clutter on/off and cancellation stay each radar's own.
- Ground echoes in the target's range cell compete with the target. This is
  worst for low-flying targets seen at long range from a low radar.
- Clutter needs real RF values (it uses the pulse width), and the page is
  greyed out without them.
- The radar's height above the ground comes from the terrain (sea level
  where no terrain is loaded).

**Scenario Properties > RF > Radar Cross Section**
- An **RCS** preset, or **Constant** with an RCS in m² (0.0001-100000) that
  is the same at every aspect. A scenario that never set one uses a constant
  1 m².
- It is the RCS of the SUT and of every platform type whose RCS is
  **Scenario default** (the first entry in the SUT's Signature list and in
  each Platform Library row). A saved preset name FlightCore no longer knows
  also uses it, instead of the object having no radar signature.
- A radar's Performance page keeps its own typed target RCS.

**Scenario Properties > RF > Radar Clutter**
- The **Ground** and an optional own reflectivity for every radar whose
  clutter ground is **Scenario default**.

**Scenario Properties > RF > Environment** (rain)
- **Rain** on, the **Rain rate** (mm/h) and the **Rain top** (km above sea
  level, about the freezing level).
- Every radar, link, jammer and ESM path above 1 GHz loses k x R^alpha dB per
  km (ITU-R P.838-3) over the part of the path below the rain top. A radar
  loses it on the way out and on the way back.
- One rate covers the whole scenario and the whole of every path. That is
  harsh for long paths: 25 mm/h at 10 GHz is about 0.7 dB/km. For widespread
  rain, use a modest rate (2-10 mm/h).
- Saved with the scenario (scenario file version 8; older files open with
  no rain).

**Performance page:** uses the pulses, Pfa, target model and gains/losses.
Rain and clutter depend on where the target is, so the ranges there leave
them out. The live Detection % includes them.

### Sensor Properties

- **Field of view:** a cone (half angle) or a box (horizontal and vertical
  half angles).
- **Pointing:** **Targeted** (follows another object), **Fixed** (azimuth and
  elevation; nose-relative on an aircraft) or **Spinning** (azimuth turns at
  a set rate with scenario time, so pausing the scenario stops it and 2x
  speed doubles it).
- **Range limits:** minimum and maximum range.
- **Detection:** **Geometry only** (a target is "seen" when it is inside the
  field of view and range and terrain does not block the line) or **EOIR**
  (the full EOIR detection probability). EOIR mode shows the range at Pd 50%
  and warns when your range limit is shorter than that.

### Emitters dock results

- Expand a platform row to see one row per radar/sensor; the platform row
  itself shows the best value of its children.
- New column **SUT detects**: whether any of the SUT's own radars or sensors
  detect that platform. "--" when the SUT has none.
- **EOIR % now works for Facility, Ship and Marine craft too** (before, only
  aircraft showed it).
- Detection % and Signal (dBm) come from the best radar; EOIR % from the best
  EOIR sensor (a geometry-only sensor shows Yes/No); SUT RWR is Yes when the
  SUT hears any radiating radar on the platform.

### Map

- Radar sectors draw as orange wedges and sensor fields of view as blue
  wedges; a spinning sensor's wedge turns live. Toggle with **View > Show
  Sensor Coverage**.

### Platform Library

- Each platform type has a default radar and sensor (used by Insert Default)
  and a **target signature** (RCS and IR) used when something detects that
  type of platform.

### Saved scenarios and old data

- Scenario files are now **version 2** and carry every attachment. **Version 1
  files still open**: each platform's old radar/EOIR becomes "Radar 1" /
  "Sensor 1".
- Loading a version 1 file keeps the SUT's existing sensors. Any that
  targeted a platform are re-aimed at the first platform (or fixed straight
  ahead if there are none), because the old platform ids no longer exist.
  The same happens to a SUT sensor attached from a library file or pasted
  from another scenario whose target platform isn't on the map.
- Existing databases are converted once, automatically, on first start.
- A **copied** radar or sensor is forgotten when you open or start another
  scenario. To move one between scenarios, use **Save to Library...** and then
  **Insert > Radar...** (or **Sensor...**), then **From File...**.
- A **Facility, Ship or Marine craft with no radar** hears the SUT's radar
  from every direction; without a radar of its own there is no sector limit.
- The **SUT Signature** page no longer has a radar choice. The SUT's radars are
  now its attachments, under **SUT Properties > Attachments**.

### PDW Stream and PDW dumps

FlightCore turns the scenario's radar pulses, as the SUT would receive
them, into PDWs (pulse descriptor words). It can send them live to a
Keysight N5193A UXG, record them to a file, or both. It uses the PDW code
of **Jaitra RF Studio** (the UXG app). That code is only imported: nothing
is written into RF Studio's folder.

What each pulse holds:
- Time of arrival: every radar fires at its own PRI. All radars are
  merged by time.
- Frequency and pulse width: from the radar's RF values, or its preset.
- Amplitude: the radar's transmit power plus its antenna's gain toward
  the SUT at that instant, minus path loss and rain, plus the radar's
  extra gains and losses. A scanning radar is heard in bursts as its
  beam sweeps past.
- Pulses weaker than **SUT sensitivity** are left out.
- A radar with no line of sight to the SUT sends nothing.

**The PDW Stream dock** (View > PDW Stream):
- **RF Studio folder**: the UXG app's folder. On a new PC the copy beside
  the FlightCore folder is suggested. Press **Enter** in the box, or use
  **Browse...**, to load it. Until it loads, **Stream to UXG** and the UXG
  binary format are greyed out, with the reason; CSV and Excel still
  work.
- **Target**: the UXG's **Host**, **SCPI port** (5025) and **Stream port**
  (5033). **Test connection** shows the UXG's identity and mode.
- **Signal**:
  - **Lead time**: how long after its scenario time each pulse plays, so
    it reaches the UXG in time (300 ms default).
  - **UXG max level**: the output level of the strongest PDW (0 dB).
    Stronger pulses are clipped to it.
  - **Level offset**: added to every pulse's received power.
  - **Turn the UXG's RF output on**: off by default.
  - **SUT sensitivity**: the weakest pulse kept (-70 dBm default).
- **Record**: tick **Record a dump**, then choose the **Format** (UXG
  binary .pdw, CSV or Excel) and the **File**.
- **Stream to UXG** or **Record only**, then **Start**. **Stop** ends the
  run. **Reset to Start**, closing the scenario and closing FlightCore
  also stop it.

While running:
- The scenario runs at 1x while streaming (the UXG plays in real time),
  and the speed buttons say why.
- The dock shows the state, PDWs sent, PDW/s, the time margin, and late,
  clipped and drift figures. It also shows the UXG's error queue (checked
  every 10 s) and a table of each radar's pulses in the last second and
  its last amplitude.
- If the connection is lost, the state turns "lost". The scenario and the
  dump carry on, and **Start** begins a new stream.
- Start is refused when all radars together would need more than 750,000
  PDWs a second (the UXG's LAN limit). The message names the busiest
  radars. A run stops if a radar edited mid-run goes over that limit.
- An Excel dump stops at Excel's row limit and says how many pulses were
  left out.
- Only one program may use the UXG's stream port at a time. Close RF
  Studio's stream first ("The UXG's stream port is in use").

**Export PDW dump...** (Analysis menu, or right-click a row in the
Emitters dock):
1. Pick a recorded Flight Log session and a format.
2. Choose the file.

FlightCore rebuilds that session's pulses for every enabled radar in the
current scenario, a second at a time:
- Positions come from the logged samples.
- Line of sight is the terrain check between each radar and the SUT.
- The PDW Stream dock's **SUT sensitivity** applies.

Times count from 0 at the session's start. A progress bar shows the
export's progress, and **Cancel** keeps what was written so far. The CSV
and Excel files have the columns RF Studio's importer reads by itself: TOA
(us), Frequency (MHz), PW (us), Amp (dBm), plus an **Emitter** column.

Known limits:
- Each radar's PRI and frequency are constant: no stagger, jitter, PRF
  switching, agility or chirp.
- The SUT receiver is all-round (0 dBi) with matched polarization.
- Live geometry and line of sight are refreshed once a second.
- Clutter and multipath are not in the PDWs.

**Live hardware checklist (real N5193A, not yet run):**
1. Enter the UXG's address in the dock, then press **Test connection**:
   its identity shows.
2. Open a scenario with two radars that see the SUT. Choose **Stream to
   UXG**, leave RF output off, and press **Start**. The state goes to
   streaming, the sent count climbs, and late stays 0.
3. Check that the UXG's error queue stays empty for a minute.
4. Tick RF output on, with the UXG connected to a receiver or analyser.
   Pulses show at both radars' frequencies, in bursts for a scanning
   radar.
5. Press **Stop**: the UXG leaves streaming mode and its RF output turns
   off.

## Antennas and antenna patterns

A radar's antenna decides how much of its power goes toward the SUT. Before this
version every radar had only a facing and a sector (inside it the gain was flat,
outside it nothing). Now a radar has a real antenna with a gain pattern, a main
beam, sidelobes, and an optional rotating or scanning beam.

### What an antenna is

- **Every radar has one antenna**, either **embedded** in the radar (its
  Properties > **Antenna** page) or **linked** to an **Antenna** attachment on
  the same platform (so several radars can share one).
- **Radars from before this version, and radars made in the Add Emitter
  dialog, use the legacy "Sector" antenna** (facing and sector width only) and
  give exactly the same numbers as before. Nothing changes for them until you
  pick another model.
- The 11 models:
  - **Isotropic** - the same gain every way (0 dBi).
  - **Gaussian** - a smooth round or oval beam, set up the way STK does it (see "Gaussian: beamwidth, diameter or gain" below).
  - **Parabolic** - a dish (Airy pattern: main beam plus rings of sidelobes, first sidelobe -17.6 dB).
  - **Rectangular** - a flat aperture, width by height (first sidelobe -13.3 dB).
  - **Cosine-tapered** - a rectangular aperture with a tapered feed, lower sidelobes (-23.0 dB).
  - **Cosecant squared** - a fan beam for search radars: narrow in azimuth, a cosecant-squared shape in elevation between a lower and an upper limit.
  - **Phased array** - N by N elements at a spacing (in wavelengths); can steer electronically up to its steering limit.
  - **Half-wave dipole** - the 2.15 dBi doughnut pattern; it cannot be pointed.
  - **Helix** - an axial-mode helical antenna from its turns, circumference and spacing. A very short helix would have a beam wider than the sky; its half-beamwidth is capped at 89 degrees.
  - **File (MSI/CSV)** - a measured pattern you import (see below).
  - **Sector (legacy)** - facing and sector width, no pattern.
- **Beamwidth or physical size.** Parabolic, Rectangular and Cosine-tapered can
  be entered either as beamwidths or as a physical size (diameter, or width and
  height, in metres). A physical size needs a **frequency** to turn metres into
  wavelengths: the radar's own frequency when it has real RF values
  (Transmitter page), otherwise the antenna's own frequency box. Without one
  the form says the size can't be evaluated. Cosecant squared takes
  beamwidths; its peak gain defaults to 26000 / (az x el) when left blank.
- **Gaussian: beamwidth, diameter or gain.** As in STK, a Gaussian beam's
  beamwidth, dish diameter and main-lobe gain are linked. Pick which one you
  type in with **Beam given by**; the other two show on the **Derived** line.
  - **Beamwidth**: type the azimuth and elevation beamwidths. The gain is
    worked out as G = 32400 / (az x el), which is STK's G·θ² = π². Tick
    **Enter peak gain** only to set the gain separately (older scenarios may
    do this; they keep their gain).
  - **Diameter**: type the dish diameter. The gain is efficiency x (πD/λ)²
    and the beam is round. Like a physical-size dish it needs a frequency.
  - **Main-lobe gain**: type the gain; the beam is round, θ = π / √G.
  - **Efficiency** links the diameter to the gain in every choice.
  - STK's default antenna gives the same numbers here: 14.5 GHz and 55 %
    efficiency give 1.59733°, 1 m and 41.0376 dB.
  - A Gaussian with only beamwidths (including **Insert Default radar**'s 3° x
    3° beam) now has 0.96 dB more peak gain than before, because it uses STK's
    formula instead of 26000 / (az x el). Abstract radars aren't affected,
    since they use only the beam's shape. Radars with real RF values and comms
    links get the extra 0.96 dB.
- Every model shows its peak gain, -3 dB beamwidths and first sidelobe (where it
  has one) in a summary line, and the form draws the **pattern plot**: an
  azimuth cut and an elevation cut through the beam, in dB below peak. The
  sidelobe floor (default 40 dB below peak) is the lowest the pattern goes.
  Behind the antenna's face an aperture antenna is always at the floor.

### Inserting an antenna

- **Insert > Antenna...** (or Insert > Insert Object..., group Attached
  Objects), the Object Browser's **Insert Antenna** on a platform, or **Add
  Antenna** on the Attachments page of a Properties window. The dialog's three
  methods work as for radars:
  - **Insert Default** - a 1 m parabolic dish, fixed straight ahead (azimuth 0,
    elevation 0), evaluated at 9500 MHz.
  - **Define Properties** - adds one and opens its Properties window.
  - **From File...** - loads an antenna saved earlier with Save to Library.
- **Insert Default radar** now embeds a **3 degree by 3 degree Gaussian beam
  rotating clockwise once every 10 seconds** at 9500 MHz (a typical search
  radar), instead of a sector.
- An antenna placed on the SUT whose pointing is **Track** of "sut" is aimed at
  the first platform instead (the SUT can't track itself).

### Linking a radar to an antenna

- On the radar's **Antenna** page choose **Linked to <name>** instead of
  Embedded. The link list shows the Antenna attachments on the same platform.
- **Antenna names are unique per platform.** Renaming an antenna re-points all
  its radars. Properties **OK** stays open if the name is taken (nothing is
  applied until you fix it). A name check applies only when you rename, so a
  duplicate that came from an older file stays editable.
- **Deleting** an antenna gives each of its radars an **embedded copy**, so they
  keep working.
- **Paste** or a **library load** of a linked radar onto a platform that has no
  antenna of that name embeds a copy (or the default antenna if none can be
  found). **Save to Library** always embeds the antenna in the file. A library
  file can be at most 4 MiB (an embedded imported pattern of up to 100 000
  points fits); a larger save is refused with a message. A File-model antenna with
  no pattern yet shows "Import a pattern file".
- A linked radar's **Performance** figures (range at Pd, Pd graph) follow edits to
  its antenna.

### Pointing

Fixed, Rotating, Sector scan and Track, on the Antenna form:

- **Fixed** - azimuth and elevation (compass bearing on a ground or sea
  platform, nose-relative on an aircraft).
- **Rotating** - the beam turns through 360 degrees; set the **period** (seconds
  per turn) and **direction** (clockwise or counter-clockwise).
- **Sector scan** - the beam sweeps back and forth across a **centre**, a
  **width** and a **period** (one full there-and-back).
- **Track** - the beam follows a **target** (the SUT or a platform).
- A **tracking phased array** keeps its **face** where you set it and steers its
  beam electronically toward the target, up to its **steering limit**. Beyond
  the limit the gain falls along the pattern. The map wedge shows the steered
  beam. (The dipole can't be pointed at all.)
- Time for rotating and sector scans is the **scenario clock**: pausing the
  scenario stops the beam, 2x doubles its speed.

### Detection per sweep

- A **rotating or sector-scanning** radar paints the SUT only when its beam
  passes over it. Its **Detection %** is **refreshed each time the beam passes**
  and then **held** until the next pass. The results table's **Painted** column
  reads "painted N s ago" (0 s at the moment of a pass) for the held value.
- If no pass has painted the SUT for two scan periods plus 2 seconds (the beam
  scans the other way, the SUT left the scan, or the radar was just switched
  on and hasn't swept yet), the row reads **"not painted"** with Detection 0%.
- Fixed and Track antennas are evaluated every second at the current beam.
- The abstract radars (no real RF values) scale the SUT's cross-section by the
  antenna's gain toward it, relative to peak, applied twice (out and back); a
  radar with real RF values uses the antenna gain in its dBm link budget.

### RWR

- The SUT hears a radar with a pattern antenna out to the preset's intercept
  range **scaled by the antenna's gain toward the SUT**, relative to peak. A
  -30 dB sidelobe is heard at about 1/32 of the range (one-way, so range goes
  as 10^(dB/20)).
- A scanning beam sweeping over the SUT is heard at **full range** while it
  passes, and that is **held for one scan period plus 1 second**.
- This is the transmitting radar's pattern only; what the SUT's RWR antennas
  receive with is unchanged.

### The map

- A radar with a pattern antenna draws a **beam wedge** the width of its -3 dB
  azimuth beamwidth, pointing where the beam points now (it turns live for a
  rotating radar).
- A **scanning** radar also draws a **faint coverage area** (the whole circle,
  or the sector) and a **sweep line**. The beam and sweep line move 20
  times a second, so a scan turns smoothly (before 2026-12-28 they jumped
  once a second).
- **View > Show Sensor Coverage** switches all of these on and off (as for
  sensors). All-round antennas (isotropic, dipole) draw nothing.

### Emitters dock results

- Two columns are added **at the end** of the table:
  - **Gain to target** - the radar's antenna gain toward the SUT in dB relative to
    peak, and "main lobe" (within 3 dB of peak) or "sidelobe". Reads "below
    floor" when the gain is so low it can't be given as a number. Blank for a
    legacy sector antenna.
  - **Painted** - for rotating or sector-scanning radars, "painted N s ago" since the beam
    last passed the SUT, or "not painted" when it hasn't recently. Blank for fixed
    beams.
- An open radar Properties window marks the **live gain toward the SUT** as a
  point on its pattern plot. The marker is cleared when you disconnect (with the
  results table's readouts) and is not drawn when the gain is below the floor;
  otherwise it follows the latest reading the results table shows.

### Importing a measured pattern

On the Antenna form pick the **File (MSI/CSV)** model and click **Import pattern...**. The file
is read offline; a pattern that can't be used is refused with a message that
names the line.

- **MSI Planet** (`.msi`, `.pln`): header lines `KEY value`; **GAIN** is required
  and is in **dBd unless it is followed by `dBi` or `dBic`** (dBd + 2.15 = dBi; dBic is
  read as dBi; any other unit is refused with its line number); NAME and
  FREQUENCY are optional. Then a **HORIZONTAL 360** block and a **VERTICAL 360**
  block, each exactly 360 lines of `angle attenuation_dB` (whole degrees 0 to
  359, each once, attenuation 0 dB or more below the peak). **Vertical angles
  count downward from the horizon** (90 = straight down).
- **CSV** (`.csv`): an optional header line, then `az_deg,el_deg,gain_dbi` rows
  forming a complete grid (every azimuth at every elevation), or `az_deg,gain_dbi`
  rows for an azimuth-only pattern. Azimuth -180 to 360, elevation -90 to 90.
  A file may list both ends of the circle (0 and 360, or -180 and 180) when the
  two rows have the same gain; the repeat is dropped. Different gains at the
  two ends are refused.
- **Limits:** 1 MiB and 100 000 points; the peak must be between -10 and 60 dBi.
  A gap in the grid, a repeated angle, a non-number or a wrong column count is
  reported with its line number ("Line 12: ...").
- A file pattern is a table; its sidelobe floor still applies on top.

### Saved scenarios

- Scenario files are now **version 3** and carry each radar's antenna, its links
  and its track targets. **Version 1 and 2 files still open**: their radars
  become legacy sector antennas with the same Detection % as before.

## Communication links

A **Transmitter** sends a signal and a **Receiver** listens for it. FlightCore
works out the link between them (how strong the signal arrives, the bit error
rate, how much margin is left) and shows it in the Emitters table, on the map
and in a Link Budget window. Any platform can carry them, and so can the SUT.

### Inserting a Transmitter or Receiver

Three ways, all giving the same result:

- **Insert > Insert Object...**, pick **Transmitter** or **Receiver**
  under Attached Objects, choose the platform, then Insert Default, Define or
  paste as for radars.
- In the **Object Browser**, right-click a platform and choose **Insert
  Transmitter** or **Insert Receiver**.
- On a platform's **Properties > Attachments** page, use the add buttons.

**Insert Default** gives a working pair: a transmitter of 50 dBm EIRP at 1000
MHz sending 1 Mbit/s QPSK, and a receiver with G/T of -28 dB/K. Put the two on
platforms 50 km apart and the link reads Up with about 23.6 dB of margin.

### Simple and Complex models

Both have a **Model** setting:

- **Simple** - you type the end result. A Simple transmitter has an **EIRP
  (dBm)** (power plus antenna gain, as seen from outside). A Simple receiver
  has a **G/T (dB/K)** (its sensitivity figure of merit).
- **Complex** - FlightCore builds those numbers from parts. A Complex
  transmitter has **Power (dBm)**, **Line loss (dB)** and an **Antenna** page
  (the same antenna models as radars; a tracking dish follows its target). A
  Complex receiver has an antenna, **Line loss (dB)** and a noise setting:
  either **Noise figure (dB)** with an **Antenna temperature (K)**, or a
  ready-made **System temperature (K)**.
- On a Simple model the Antenna page says "Used by the Complex model only"; the
  stored antenna is kept if you switch back.

Other transmitter fields: **Frequency (MHz)**, **Data rate (kbit/s)**,
**Modulation** (BPSK, QPSK, OQPSK, 8PSK, 16PSK, MSK, DPSK, FSK, 16QAM, 64QAM,
256QAM) and **Coding gain (dB)** (error-correcting code, counted as a flat
improvement).

### What a Receiver listens to

- **Link from:** **Auto (strongest in band)** picks, among the enabled
  transmitters on other platforms whose frequency band reaches the receiver's
  **Auto centre (MHz)**, the one giving the strongest signal; a transmitter with
  a clear line of sight always beats one blocked by terrain. Or pick one named
  transmitter on one platform. Renaming that transmitter keeps the link;
  deleting it makes the receiver read **Down: no transmitter**.
- **Bandwidth:** Automatic uses the transmitter's own signal width; Manual lets
  you type **Bandwidth (MHz)**. This changes the C/N figure, and it is also the
  band that Auto tests for overlap with each transmitter.
- **Target BER:** the bit error rate the link has to reach (for example 1e-6).
  It sets the Eb/N0 the link needs.
- **Marginal below (dB):** margin under this value shows **Marginal**
  (default 3 dB). Below 0 dB it is **Down**.

A receiver's **Properties > Performance** page shows its figures live,
including the **Range at 0 dB margin**.

### Reading the results table

At the right-hand end of the Emitters table:

- **Eb/N0 (dB)** - signal energy per bit over noise, end to end.
- **BER** - the bit error rate that Eb/N0 gives for the modulation and coding.
- **Margin (dB)** - Eb/N0 minus the Eb/N0 the Target BER needs.
- **Link** - **Up**, **Marginal**, **Down**, or **Down: <reason>** (off, no
  transmitter, terrain, relay input down, relay input missing, relay loop,
  invalid values, jammed).

Transmitters show their state in the Link column: **transmitting**, **relaying**,
**no input** (a relay whose input is Down) or **off**. When the SUT carries a
Transmitter or Receiver the table shows an **SUT** row at the top with them as
its children.

### Map lines and Show Comm Links

Each link is drawn on the 2D map between the two platforms: **green** for Up,
**amber** for Marginal, **red** for Down, **dashed** when terrain blocks the
path. **View > Show Comm Links** turns the lines on or off; the choice is
remembered between runs.

### Relays

A transmitter can re-send what a receiver on the same platform hears. In the
Transmitter's **Relay of** setting pick that receiver, and choose the **Relay
mode**:

- **Bent pipe** - amplify and forward. The noise of every hop adds, so two
  equal hops lose about 3 dB. The relay uses the source's signal settings.
- **Regenerative** - decode and forward. Each segment is judged on its own and
  the bit errors add up.

A receiver listening to the relay transmitter reports the whole chain end to
end. A chain of more than 8 hops, or one that loops back on itself, reads
**Down: relay loop**.

### Link Budget window

**Double-click a Receiver row** in the table (or right-click > **Link
Budget...**) to open that receiver's Link Budget window: the whole sum, hop by
hop (range, frequency, and for a Complex transmitter its power, line loss and
antenna gain behind the EIRP; path loss; for a Complex receiver its antenna
gain, line loss, antenna temperature, noise figure and system temperature
behind the G/T; C/N0), then the end-to-end modulation, Eb/N0, the required
Eb/N0 at the **Target BER**, margin, BER and status. For a relayed chain
with regenerative hops, the modulation, Eb/N0, required Eb/N0 and margin shown
are those of the worst segment and are labelled so. A Receiver's Performance
page shows **Range at 0 dB margin** as "--" for a relayed chain. It refreshes every second. **Copy** puts the
text on the clipboard. Each receiver has its own window; deleting the receiver
or its platform closes it.

### Jamming

A **Jammer** is a Transmitter that sends noise over a band instead of data.
Radars and receivers whose band it covers hear that noise on top of their own,
which lowers a radar's Detection % and a link's margin.

- **Adding one:** Insert > **Jammer...**, the Object Browser's **Insert
  Jammer**, or **Add Jammer** on a platform's Attachments page. Or set an
  existing Transmitter's **Role** to **Jammer** on its Basic page. A jammer has
  no Signal or Relay page.
- **Insert Default:** a Simple barrage jammer, 70 dBm ERP, centred on 10,000
  MHz and 4000 MHz wide (8-12 GHz, the band of the Fire-control and
  Short-range acquisition radars).
- **Technique:** **Barrage** spreads the power over a wide band, **Spot** puts
  it into a narrow one. Picking one sets its default **Bandwidth** (4000 MHz or
  10 MHz); you can then type any width. The narrower the band, the more of the
  power lands in a victim inside it.
- **Simple or Complex**, as for any transmitter: Simple uses the ERP in every
  direction; Complex builds it from power, line loss and the antenna's gain
  toward each victim.
- A jammer on a platform only affects victims it has line of sight to, and
  never radars or receivers on its own platform.

**Radars.** Two more columns at the right-hand end of the Emitters table fill
on a platform radar's row while a jammer is in its band:

- **J/S (dB)** - jamming power over the SUT's echo in the radar's receiver
  (positive = the jamming is stronger).
- **Burn-through (km)** - the range from the radar at which the SUT's echo
  would be strong enough again for a 50% Detection %. A jammer carried by the
  SUT itself moves with it; any other jammer stays where it is.

A radar that would detect the SUT without the jamming but doesn't with it
gives the reason "jammed" in its tooltip. The SUT's own radars are jammed too
(their effect shows in **SUT detects**).

**Links.** A jammer in a receiver's band adds to its noise on every hop; so
does any other transmitter on another platform whose signal falls in the band
(**interference**). A link whose margin is negative only because of them reads
**Down: jammed**. Its Link Budget window then shows **Jamming J/N**,
**Interference I/N**, **C/(N0+J0+I0)** and **Jammed by** for each hop, and
**Margin without J and I** and **C/(N+J+I)** end to end.

**Map.** A thin dotted purple line joins each jammer to each platform it jams
(jamming above the victim's own noise). **View > Show Comm Links** shows or
hides these with the link lines.

### ESM receivers

An **ESM receiver** listens for every radar, jammer and transmitter in a
frequency range and lists what it hears.

- **Adding one:** insert a Receiver, then set its **Role** to **ESM** on the
  Basic page. Its fields: **Sensitivity (dBm)** (the weakest signal it hears),
  **Lowest** and **Highest frequency (MHz)**, and for a Simple receiver its
  **Gain (dBi)** in every direction (Complex uses its Antenna page and line
  loss). An ESM receiver has no Link or Performance page.
- **Defaults** for a receiver switched to ESM: -65 dBm, 500-18,000 MHz, 0 dBi.
- **What it hears:** an emitter on another platform with line of sight, whose
  band overlaps the ESM's range, arriving at or above the sensitivity
  (transmitted power and antenna gain toward the ESM, less the free-space
  loss). A scanning radar is heard at the higher of its current beam and its
  last sweep across the ESM. A relay transmitter counts only while it is
  relaying.
- **In the table:** the ESM row's Link column reads **hears N**; hover over it
  for the list, loudest first, as "Platform / Name (power dBm)".
  Double-clicking an ESM row opens its Properties.
- **It replaces the RWR:** a platform, or the SUT, with at least one enabled
  ESM receiver takes its RWR from them (any one hearing a radar = heard).
  **SUT RWR**, **Emitter RWR**, the RWR scope and the RWR blips on the map all
  follow the ESM instead of the old intercept ranges. Without an ESM receiver
  nothing changes. If every ESM receiver on a platform fails to evaluate (its
  maths raised an error, logged in flightcore.log), that platform's RWR falls
  back to the old intercept-range model instead of hearing nothing.
- **Expect long ranges.** A default ESM hears the radar presets' main beams
  far beyond the old intercept ranges, usually out to the radio horizon (for
  example a Long-range search radar at 650 km arrives at about -26 dBm). That
  is what the physics gives: a radar's own signal is far stronger at a
  listener than the faint echo it receives back.

### Limits

- **Free space only:** no rain, atmosphere, polarisation or multipath are
  modelled.
- Jamming is **noise jamming** only (no deception), and radar pulses are not
  counted as interference to comm receivers. A radar's system losses are not
  applied to the jamming it receives.
- Links are worked out **only while FlightGear is connected** (the SUT must be
  sending its position). Before that, the new columns read "--".
- A sector antenna linked to a comm radio counts as 0 dBi.
- Saved scenarios are now **version 4**; versions 1, 2 and 3 still open.

## Fuel & Weather (Scenario Properties > Environment)

Open **Scenario > Scenario Properties...** and choose the **Environment**
page. Its Time of Day control sets FlightGear's time of day.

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
- **Manual Weather Control**: turns off FlightGear's own live-METAR/
  weather-scenario updating, which would otherwise overwrite your values
  within about 3 seconds. You don't need to tick it yourself: every
  weather **Apply** and both presets turn it on in FlightGear and tick the
  box (since session 110 - before that, an Apply with the box unticked
  was silently undone). Uncheck it to hand weather back to FlightGear's
  normal scenario.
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
  drive that same confirmed mechanism instead. **Session 110**: FlightGear
  resets its clock to the real time once while it finishes loading
  (about 20-30 seconds after launch). For a minute after FlightCore sets
  FlightGear's clock (a Time of Day button, a scenario start or Reset,
  Quick Fly), FlightCore sends its time again if FlightGear reports a time
  more than a minute different, so that reset no longer undoes it.
- **Wind**, **Visibility**, **Temperature / Pressure**, **Turbulence**,
  **Clouds** (up to 3 layers, coverage/elevation/thickness each) - each
  group has its own **Apply** button, so you only push the values you
  actually changed. **Clear All Clouds** resets every layer to clear in
  one click.

## Terrain and Body Masking

FlightCore now works out two things that can hide a target from an emitter
(or an emitter from a target): the **terrain** around a fixed ground or sea
antenna, and the **platform's own body** (a wing, the fuselage, a mast) in the
way of an attached radar, sensor, antenna, transmitter or receiver.

### Horizon tables (terrain)

- Every ground or sea emitter (Facility, Ship, Marine craft) gets a **horizon
  table**: for each half degree of azimuth, the highest terrain angle seen from
  the antenna out to the radio horizon of a 20 km-high target. A target is seen
  when it is above the terrain in front of it. The old mask looked only 50 km
  out; the table has no 50 km limit, so a distant ridge now blocks too.
- A table is built in the background (about 0.1 s) the first time the emitter
  is checked, and again after you move the emitter, change its mast height or
  Import Terrain, or change the ground with the Terrain Editor. It is saved in a `mask_cache` folder beside the database, so
  the next start loads it in a few milliseconds.
- **While a table is building, results use the exact straight-line check**, so
  nothing waits and no result is missing. It can differ slightly from the
  table for a few seconds.
- The **AzElMask** page (emitter Properties) shows the status under the
  chart: `Mask: building`, `Mask: ready (cached)`, `Mask: ready (built in 0.1 s)`
  or `Mask: failed: ...`. While it says building the page refreshes itself and
  the chart appears when it is done. A failed build is not retried until you
  move or edit the emitter.

### The Reason column and Export Results

- The Emitters panel's results table has a **Reason** column: why each
  attachment does or does not detect. A terrain block says where, for example
  `below horizon / terrain (ridge 47.2 km, 812 m)`: the blocking ridge's
  distance from the emitter and its height above sea level. A communication
  row shows its link's reason (for example `blocked by own body`), for a
  Marginal link as well as a Down one.
- **Export Results...** (beside the coverage buttons) saves the table as it is
  on screen, every row and column, Reason included, to an Excel (`.xlsx`) or
  CSV file. Text that a spreadsheet would read as a formula (starting with
  `=`, `+`, `-`, `@`) is saved with a leading apostrophe so it is shown as
  text. Text that is simply a number, such as `-12.5`, is left as it is.

### Show Blocking Ridges

**View > Show Blocking Ridges** (on by default, remembered) puts a red **x** on
the 2D map at each terrain point that currently blocks an emitter's view of
the SUT. They update every line-of-sight tick.

### The Body Mask page

Every radar, sensor, antenna, transmitter and receiver has a **Body Mask**
page in its Properties window. It lists the directions the platform's own body
blocks for that attachment. The picture shows azimuth across (0 to 360, from
the nose, clockwise) and elevation up (-90 at the bottom, +90 at the top);
shaded cells are blocked. Nothing is blocked by default.

- **Preset:** a list for the platform's kind. Aircraft and the SUT:
  None, Top mount (the fuselage blocks below -5 degrees), Belly mount (blocks
  above +5), Nose mount (blocks the rear 60 degrees), Tail mount (blocks the
  front 60 degrees). Ship: None, Mast (the aft superstructure blocks low rear
  angles). Facility and Marine craft: None only.
- **Mount point (m):** where the antenna sits on the platform, x forward, y
  right, z up from the platform's origin. It matters for Generate from 3D model.
  Typing one does not make a mask: with no mask yet it waits on the page and
  goes into the next mask you make (preset, import, generate or painting).
- **Import...** reads an STK body mask (`.bmsk`) or a CSV list of boxes. For
  CSV each line is `az_min, az_max, el_min, el_max` in degrees; azimuth runs
  clockwise from `az_min` to `az_max`, so `350,10,...` passes through the nose.
  Blank lines and anything after `#` are ignored. Example, a rear box and a
  nose-down box:

  ```
  # az_min, az_max, el_min, el_max
  150, 210, -90, 10
  350, 10, -90, -20
  ```

  A bad line stops the import with a message naming the line, and your mask is
  left unchanged.
- **Generate from 3D model** shoots a ray from the mount point through every
  1-degree direction at the platform's own 3D model and blocks the directions
  that hit it. A progress bar shows it working (about a second for a large
  model). It is off when the platform has no 3D model. Triangles within half a
  metre of the mount point are ignored (the antenna's own housing).
- **Painting:** drag on the picture with the **left** button to block and the
  **right** button to clear (5-degree brush). With no mask yet, a left press
  starts an empty one at the mount point in the boxes and paints on it; a right
  press does nothing. Painted masks show as "custom".
- **Clear** removes the mask.
- Nothing is saved until you Apply; **Cancel** puts the stored mask back, also
  after painting.

**What "blocked by own body" means:** the attachment's own platform is in the
way of that direction. A radar's detection gets Pd 0.0 with the reason
`blocked by own body`; a sensor likewise; the radar warning receiver does not
hear a radar whose mask hides the receiver; a communication link through a
blocked direction is Down; and an ESM receiver does not hear an emitter whose
mask (or its own) hides the other end. Terrain is checked first: when both
apply, the Reason says terrain. A radar that uses a linked Antenna object
takes that Antenna's mask when it has one; so does a transmitter, receiver or
ESM receiver linked to an Antenna. Deleting that Antenna (or saving the
attachment to the library, or pasting it) keeps the mask the attachment was
using, on its own embedded antenna. A ground platform's mask turns
with its Facing; an aircraft's turns with heading, pitch and roll (the SUT's
from FlightGear telemetry).

### 3D viewshed settings

On a ground or sea emitter's **AzElMask** page, the **3D viewshed** box:

- **Show viewshed in 3D** includes this emitter in the 3D View's viewshed.
- **Height** chooses the target the viewshed asks about: **SUT altitude**
  (the SUT's current altitude), **Fixed height above sea level**, or **Fixed
  height above ground**; the **Height value** box (0 to 30,000 m) is used for
  the two fixed choices.
- The viewshed covers the emitter's range ring (or the table's reach when it
  has no range). Airborne emitters have no viewshed.
- At most **16 emitters** are drawn at once: if more are switched on, the first
  16 in the list are drawn and the viewer notes the rest in its log.

### The four 3D toggles

All four are on the 3D View toolbar and are remembered with the others.

- **Reasons** (on): colours each access line by why it is or is not detected:
  green detected, red terrain, magenta own body, grey range, amber sector or
  field of view, orange anything else. A missed line's label adds the reason
  ("Pd 0.20 · terrain"), and a terrain block puts a red **×** on the
  blocking ridge. Off gives the plain green and red lines, with no marker or
  reason word.
- **Cut beams** (on): shortens each beam volume where the terrain or the
  platform's own body blocks it, so a beam stops at the ridge instead of
  passing through it.
- **Fence** (off): for each ground emitter, a translucent orange surface
  hanging from the ridge outline that hides the most, out to the emitter's
  range: the 3D form of the AzElMask. A ridge line follows the outline.
- **Viewshed** (off): tints the ground inside each chosen emitter's range:
  **dark red** where no chosen emitter sees the target height, **green** for
  one, **yellow** for two, **cyan** for three or more.

With 64 emitters on top of each other the Fence layer can cost about 3 ms per
frame; it is off by default for that reason.

### Where `mask_cache` lives

`mask_cache` is created beside the database (`flightgear_logs.sqlite3`). It
keeps up to 400 tables, about 1 GB at most; the oldest are removed first.
**Deleting the folder is safe**: the tables rebuild in the background.

### Limits

- The straight-line check is used for an emitter whose table is still building.
- Terrain comes from DTED posts, read nearest-post; voids read as sea level.
- Body masks are on a 1-degree grid in the platform's body frame; Generate
  from 3D model is only as exact as the 3D model.
- Viewshed: 16 emitters, terrain surface only.
- Not yet confirmed by hand: the live checklist for this feature (see the
  progress log, session 119).

## Terrain Import and Editing

FlightCore can read terrain you supply and let you reshape the ground (add a
hill, dig a pit, level a pad). Both change what **FlightCore** computes:
line of sight, detection, RWR, EO/IR, Coverage, Chains, the horizon tables
and what the 3D View draws. Everything is offline: files are read from your
disk and copied into a `terrain_user` folder beside the database.

### Opening the Terrain Editor

**Tools > Terrain > Terrain Editor** opens the dock (it is closed by default,
and the edit outlines on the maps show only while it is open). From top to
bottom it holds:

- the tool row: **Select**, **Hill** (the arrow beside it picks Hill, Ridge,
  Berm, Pit or Flat pad), **Area**, **Brush**, **Point**, then **Undo** and
  **Redo** (their tooltips name the shortcuts, Ctrl+Z and Ctrl+Y);
- a list in three groups: **Imports**, **Everywhere** and **This scenario**.
  Tick a row to turn it on. Among imports, a higher row wins over the ones
  below. Edits are applied top to bottom, each on the result of the ones above,
  so for a *set* level or a pad level the lower row is applied last and wins.
  Right-click a row for Rename, Move up, Move down, **Zoom to**, Delete (an
  import: Remove) and, for an edit, Move to the other place. **Zoom to**
  centres the 2D map on the edit or import and zooms so it fills the view (as
  far as the map tiles go); if the 3D View is open its camera also looks down
  at it from above;
- the **Settings** of the selected row, or the starting values of the tool you
  picked;
- **Save new edits to**: Everywhere or This scenario;
- a status line ("Updating terrain...", an error, or "Masks rebuilding (12 of
  64)"). If updating the terrain fails (a full disk, say), the line keeps the
  reason, the previous terrain stays in use, and a **Retry** button appears
  beside it; it goes away once an update works.

### Importing a terrain file (Tools > Terrain > Import Terrain...)

Pick one or more files. The list in the file picker is: `*.tif *.tiff *.img
*.asc *.hgt *.dem *.flt *.bil *.bt *.grd *.csv *.txt *.xyz *.tsv *.dt0 *.dt1
*.dt2`, and "All files" shows anything else.

- **DTED** (`.dt0`, `.dt1`, `.dt2`) go to the DTED import as before (copied
  into `terrain_data\dted\imported\`).
- **Raster files** are read by FlightCore's converter, which opens only these
  14 formats: GeoTIFF (also Cloud-Optimized GeoTIFF), SRTM `.hgt`, Arc/Info
  ASCII grid (`.asc`), GRASS ASCII grid, Erdas Imagine (`.img`), ESRI/EHdr raw
  (`.flt` or `.bil` with its `.hdr`), ENVI, DTED, USGS DEM (`.dem`), XYZ grid,
  Binary Terrain (`.bt`), and the three Surfer grids (`.grd`). A format outside these
  (netCDF, MBTiles, NITF, a `.vrt` and so on) is refused: save it as GeoTIFF
  first. A companion `.hdr`, `.prj` or world file beside the file is used. **An
  external `.msk` mask file (or an `.ovr` overview or `.aux` file) next to an
  import is ignored.**
- **Text files** (`.csv`, `.txt`, `.xyz`, `.tsv`) hold one point per line:
  comma, tab or space separated, with or without a header row. Lines starting
  with `#` and blank lines are skipped. Columns are found by their header
  names: latitude (`lat`, `latitude`), longitude (`lon`, `long`, `lng`,
  `longitude`) and height (`h`, `height`, `elev`, `elevation`, `alt`,
  `altitude`, `z`), or easting (`x`, `easting`) and northing (`y`,
  `northing`). If the names are not found, the dialog shows three pickers over
  a preview of the first rows. At most 5,000,000 points. A file that is already
  a full, evenly spaced grid is used as it is; scattered points are joined by
  linear interpolation, and a post with no point near it (within about three
  posts) is left empty, so the import never invents ground far from your data.
  A text file is its own import.

The dialog shows one row per file (format, area, spacing, height range) with
a refusal in red. The reasons are: not readable, no heights, more than one band
without a clear height band, no coordinate system, and heights outside -12,000
to 9,000 m. Choose the import's **name**, the height **unit** (metres or feet)
and a height **offset** in metres, then **Import**. **Cancel** while it runs
stops it and leaves nothing behind. Posts are never finer than 1/3 arc-second
(about 10 m); finer data is averaged. Your original files are only read.

**Height reference warning.** After the file is read, its heights are compared
with the terrain already loaded wherever the two overlap. When they differ by a
median of more than 30 m the dialog warns that the heights may be measured from
the ellipsoid (GPS height) instead of mean sea level, and offers a button such
as **Use +87.0 m offset**. In Karnataka the two kinds of height differ by about
85 to 90 m, so a GPS-height file would otherwise appear that far above or below
the real ground. The button only fills the offset field when you click it;
nothing is applied on its own. If nothing overlaps, there is nothing to compare
and no warning. A text file with latitude/longitude columns is checked the same
way, using up to 2,000 points from the top of the file (with the columns you
picked); a text file with easting/northing columns is not checked.

**No coordinate system.** A file with no coordinate system of its own is read
as WGS84 latitude/longitude when its numbers fit (within +/-180 degrees and
+/-90 degrees, posts under one degree apart), and you type nothing. Otherwise
(metre coordinates, for example) a **Coordinate system** field appears: type an
EPSG code such as `EPSG:32643` or a UTM zone such as `43N` (north) or `43S`.
Import stays disabled until it is filled. A text file with easting and
northing columns needs the same.

A new import goes to the top of the Imports group, so it wins over the ones
below it and over DTED. Remove an import from its right-click menu; this also
deletes its copied files.

### Editing the ground: the tools

Pick a tool in the dock, then draw on the **2D map** or in the **3D View** (the
same tool works in both). Heights are metres above sea level. The smallest top
width is 15 m and no edit may be more than 50 km across. Each example below
uses the starting values shown in the Settings, which you can change before or
after drawing.

- **Hill.** Pick **Hill** and click where the top should be. Starting values:
  Height 50 m, Top width 30 m, Side slope 25 degrees.
- **Ridge and Berm.** Pick one from the arrow, click a point for each bend and
  press **Enter** or double-click to finish (two points at least). A ridge
  starts at 100 m high, a berm at 5 m high with a 15 m top and a 35 degree slope.
  A berm across a valley floor, for example, can block a low radar path.
- **Pit.** Click the middle. Starting values: Depth 10 m, Bottom width 30 m,
  Side slope 35 degrees.
- **Flat pad.** Click the centre. Starting values: Length 100 m, Width 60 m,
  Heading 0, Side slope 35 degrees, and a **Level** equal to the natural
  ground height where you click (the ground without any edit, as Flatten
  measures it), so a pad sits on the ground as a site platform. If you type a
  Level in the tool's Settings first, your level is used instead. Inside the
  rectangle the ground is set to the level; outside it, the ground is cut or
  filled to stay within the side slope of that level, for up to 1 km.
- **Area.** Click the corners and finish with Enter or a double-click (three
  points at least). Choose the **operation**: *set* to a Level, *raise* or
  *lower* by an Amount. The change is full inside the polygon and fades out over
  the **Blend** distance. A new *set* area starts at the average natural
  ground height inside the polygon (unless you typed a Level for the tool).
  **Flatten** (a button in the Settings) sets the level to the average natural
  ground height inside the polygon.
- **Brush.** Press, drag and release to paint one stroke. Operations: raise or
  lower by Strength metres, **smooth** or **flatten** by a Strength fraction
  (0 to 1). The effect is full on the path and fades to nothing at the Radius,
  so it does not depend on how fast you move the mouse. Each stroke is its own
  undo step. Strokes join the selected brush entry when it is in the save
  place, otherwise they start a new one. A very long stroke is thinned evenly
  to 2,000 points.
- **Point.** Click to set the height at one spot (Radius 30 m by default). The
  New height starts as the ground height where you click.
- **Select, move, delete.** With **Select**, click an outline to select it
  (the Settings then show it), drag its round **handle** to move the whole edit,
  or press **Delete** to remove it. In the 3D View a click on empty ground clears the selection.

While you draw, **Backspace** removes the last point and **Esc** drops the
points (a second Esc returns to Select). A number outside its allowed range
turns red and says why in its tooltip; nothing changes until it is valid.

**In the 3D View** the outlines are drawn on the ground (white, the selected
edit in amber, with a handle dot and a name that shows within 20 km), a brush
circle follows the mouse, and a line or polygon in progress is dashed. While
the Terrain Editor is open and a drawing tool is picked, a click belongs to the
tool: it does not also select an emitter, and the 3D toolbar's **Edit** (move
and turn emitters) is paused until you pick Select again. While the Terrain Editor
is open, **Delete** (with an edit selected), **Ctrl+Z** and **Ctrl+Y** work in the
3D View as they do in the dock. With the Terrain Editor closed the 3D View
behaves exactly as before. If FlightCore refuses a change, the 3D toolbar's right
end shows "Not applied:" and the reason, and the outline goes back.

### The two save places

**Save new edits to** decides where the next edit goes:

- **This scenario** (the default): kept in the scenario file (saved with
  **Save** like the rest of the scenario) and applied only while that
  scenario is open.
- **Everywhere**: kept with the terrain in `terrain_user\terrain.json` and
  applied to every scenario.

Imports are always everywhere. Right-click an edit and choose **Move to the
other place** to change your mind. One edit is never in both places: if a
scenario you open holds an edit that is already in Everywhere (you moved it
there and did not save the scenario), the scenario's copy is left out and the
Everywhere edit is used, even if one of them was renamed or changed since; the
status line says so. Scenario files saved before this feature
still open (they have no edits); a scenario saved now is schema version 5.

### Undo and redo

**Ctrl+Z** and **Ctrl+Y** (or the two buttons) step back and forward through the
last 100 terrain changes: adding, changing, moving, deleting, reordering,
turning on or off, and moving an edit between the two places. A rename is also a step (it rebuilds nothing). Opening another scenario clears the history.

### What happens after a change

The new ground is baked into height tiles in the background (about 40 ms for
an edit up to 5 km), the 3D View shows it, and every emitter's horizon table is
rebuilt after one second of quiet (about five seconds for 64 emitters; the status
line counts them). Until a table is rebuilt, line of sight uses the exact
straight-line check, which also sees edits.

### Limits

- **FlightGear does not see these edits.** FlightGear draws its own scenery,
  so the aircraft can fly through a hill added here (and will not notice a pit).
  The edits change FlightCore's calculations and the 3D View only.
- Edits stay within 80 degrees of latitude and 179.5 degrees of longitude.
- A baked change reads within about 1 m of what the maths uses; at long range
  in the 3D View a thin edit may not be drawn at all (the maths still sees it).
- To move to another PC, copy `terrain_user` beside the database (see
  INSTALL.md).

## 3D View

A 3D globe of your scenario that works with no internet: the terrain, the
2D map's imagery, the SUT, every emitter, and their coverage. It only shows
what FlightCore already works out for the 2D map, so nothing here changes a
detection result.

### Opening it

View > 3D View. It always opens (it never toggles). "Starting 3D View..." shows
until the viewer program (`viewer3d\bin\fc3d.exe`) answers, usually in 2 to 3
seconds (most of that is the graphics driver and osgEarth starting; the first
open after switching the PC on can take a few seconds more while Windows reads
the program's files from disk). The globe then appears with your scenario
already on it, and the terrain and imagery fill in within about a second.
A large aircraft model is read in the background: the SUT shows as a small
marker until its model is in (FlightGear's 9 MB Jaguar takes about 2 seconds).
It reads the DTED folder (`terrain_data/dted`) for terrain and the 2D map's own
tile folders for imagery, so the picture matches the map you have set (the
place-names overlay appears only when the map is on the satellite layer).

### What you see

- Terrain from the DTED files, with the 2D map's active imagery draped on it.
- The SUT and every emitter, each with its 3D model, its heading, pitch and
  roll, and its name above it. An object whose model file can't be found is
  drawn as a coloured ball.
- Moving objects (the SUT and airborne emitters) are drawn about 0.1 s behind
  live and smoothed between updates, so they glide instead of jumping.
- The first view is a wide look at Karnataka from 600 km up. Press
  **Follow SUT** once FlightGear is connected.

### The toolbar

Left to right:

- **Beams** - each radar's and sensor's coverage as a translucent cone or
  sector (red for radars, green for sensors). A sector antenna is a sector
  from the horizon to straight up; a pattern antenna is a cone where the beam
  points now, and a scanning radar also shows a faint sector for its whole
  scan. With many emitters each beam is faint on its own and shows mainly
  where several overlap.
- **Access** - a line from each platform sensor to the SUT: green when it
  detects, red when not, with the Pd. Only platform sensors to the SUT; the SUT's
  own sensors are on the 2D map.
- **Reasons**, **Cut beams**, **Fence**, **Viewshed** - the four terrain and
  body masking layers, described in "Terrain and Body Masking" below. Reasons
  and Cut beams start on, Fence and Viewshed start off.
- **Rings: Off / Ring / Dome** - nothing, a ring on the ground (or a level loop
  for an aircraft) at each emitter's range, or a translucent dome of that range.
- **Trails** - the last 5 minutes of the SUT's and each aircraft's path.
- **Routes** - the planned routes the 2D map previews (the SUT's, and each
  airborne emitter's pattern).
- **Labels** - each object's name.
- **Edit** - lets you move and turn ground and sea emitters (see below).
- **Follow SUT** - flies the camera to about 3 km behind the SUT (and above it, looking down 20 degrees along the SUT's heading) and keeps it there: the camera follows the SUT's position and swings round as the SUT turns its heading, but ignores the SUT's pitch and roll. While following, zoom and rotate keep following; **a left-drag (pan) or a double-click ends Follow SUT** and the camera is free again.
- **Look at selected** - turns the camera to the object selected on the map or
  in the Object Browser. With nothing selected the toolbar tells you to select one.
- **Pop out / Dock** - moves the 3D View to its own window, or back.
- **Full screen** - the same as F11.

Your toggles and the camera are saved when you close the 3D View and come back
when you open it again.

### Moving the camera

FlightCore sets no mouse controls of its own; the viewer uses osgEarth's
standard earth camera, whose defaults are:

- left-drag pans;
- right-drag or the mouse wheel zooms;
- middle-drag rotates and tilts;
- double-click zooms in on that point.

(These are osgEarth's documented defaults; they were not each tried with a
real mouse while writing this.) When Edit is on and you press on an editable
object, that drag edits the object and does not move the camera.

### Editing in 3D

Clicks always work. Drags need **Edit** turned on in the 3D toolbar. With Edit
on, each facility, marine craft and ship shows a flat ring around it. With
**Routes** also on, the points of routes you can edit show as dots, each with a
thin line down to the ground. These are an aircraft's planned waypoint route
and the SUT's scenario route (its start point first).

| Gesture | On | What it does |
|---|---|---|
| Click | an object | Selects it on the map and in the Object Browser (not the SUT) |
| Double-click | an object | Opens its Properties window (the SUT's too) |
| Right-click | anywhere | Opens the 2D map's right-click menu for that spot, plus the 3D items below |
| Drag | a facility, ship or marine craft | Moves it over the terrain |
| Drag | its ring | Turns it to face the pointer |
| Drag | an aircraft | Moves its whole planned route (or a pattern's centre) by the drag, keeping its shape |
| Drag | a route dot | Moves that waypoint (or the SUT's start point) over the ground |
| Shift+drag | a facility, ship or marine craft | Raises or lowers its antenna: the mast height, or the fixed altitude for a facility set to one |
| Shift+drag | an aircraft | Raises or lowers every altitude of its planned route by the same amount |
| Shift+drag | a route dot | Sets that point's altitude |
| Esc, or release over the sky | during a drag | Cancels: nothing changes |

- **While dragging**, a translucent arrow shows where a moved object goes, and
  a label gives the heading for a turn. For a Shift+drag the label shows the
  new height, in the scenario's units (Scenario Properties > Basic > Units):
  flight altitudes for aircraft and route points, "mast" heights for antennas.
- **The 3D right-click items** come first in the menu:
  - on an object: **Properties...**, **Look at** (turns the camera to it) and
    **Hide in 3D** (turns off "Show in 3D" on its 3D Graphics page);
  - on a route dot: **Delete Waypoint**. An aircraft's route keeps at least
    2 waypoints and the SUT's route at least 1; clear a whole route on its
    page. A deleted waypoint's speed passes to the next one if that has none.
    The SUT's start point can't be deleted;
  - on a route line between two dots: **Insert Waypoint Here**. It is placed
    at the average altitude of the two ends (blank when either end is blank)
    and keeps the previous speed.

  Below them are the 2D map's own items (Move SUT Here..., Add Emitter, Fly
  Pattern Here, ...), for the ground point you clicked. A right-click on the
  sky shows only the 3D items. A right-drag still zooms the camera and opens
  no menu. While a Terrain Editor tool is active the right button belongs to
  the tool, as on the map.
- **Aircraft can be edited at any time.** While the scenario runs, an aircraft
  whose route you move or raise carries on along the changed route at the
  current scenario time, as after Apply on its Route page. An aircraft under a
  live Flight Control command shows no route dots until Reset to Start. A
  drag moves its live position, and a Shift+drag its target altitude.
- **A pattern** (circle, racetrack, ...) has no dots: it moves only with its
  aircraft. To edit its points, use Convert to waypoints on its Route page.
- **Every change** is saved exactly like Apply in that object's Properties
  window. The 2D map, the Object Browser and detection follow at once, and the
  scenario is marked modified. An open Properties window shows the new
  position, heading, mast height or route, unless you have unapplied edits on
  that page (those are kept).
- If FlightCore refuses a change, the toolbar's right end shows "Not applied:"
  and the reason, and the object or point goes back where it was.

### Window controls

- It opens **docked** on the right of the main window by default.
- **Pop out** makes a normal window (minimise, maximise, resize, close, its own
  taskbar button). **Dock** puts it back. The viewer keeps running while you
  switch.
- **F11** toggles full screen. From the docked view F11 pops it out first and
  then goes full screen. **Esc** leaves full screen but the view stays popped
  out; press **Dock** to put it back. In the viewer's own window (see "3D View
  is open in its own window" below) F11 toggles full screen in that window, and
  Esc does not leave it: press F11 again.
- **Minimising** the main window (docked) or the 3D View window (popped out)
  pauses rendering.
- **Closing** the dock or the window closes the 3D View and stops the viewer.
- View > 3D View opens it again as you left it: docked or window, size, full
  screen, toggles and camera.

### When something goes wrong

- **"3D View did not start: ... (see ...fc3d.log)"** with a **Restart** button:
  the viewer never answered within 15 s, could not start, or ended at once. The
  log named in the message (`fc3d.log`, next to `flightgear_logs.sqlite3`)
  says why.
- **"3D View stopped (see ...fc3d.log)"** with **Restart:** the viewer crashed
  or lost its connection while open.
- **"The 3D viewer (viewer3d/bin/fc3d.exe) isn't built yet"**: only in a
  development checkout where nobody built it. Build it with `viewer3d/build.sh`
  from the C++ DevKit, or use a FlightCore installed from its setup, which
  includes it. Then press Restart.
- **"3D View is open in its own window."** FlightCore could not embed the
  viewer's window, so the viewer shows its own window instead. It works the same,
  except that full screen is F11 in that window (Esc does not leave it); closing
  that window closes the 3D View.
- **"Not applied: ..."** - a refused edit (see above).
- A model file you fix while FlightCore is running is picked up only after you
  restart FlightCore (FlightCore remembers each model's lookup for the session).
- The setup's "Check FlightCore installation" runs the viewer's self-test and
  prints one "3D viewer" line.

### Limits

- The 3D View shows what FlightCore computes; it calculates nothing new
  except the viewshed's per-fragment test, which uses the same horizon tables.
  Terrain and body masking of beams, access lines and the viewshed are
  described in "Terrain and Body Masking" below. There is no terrain editing
  yet (E2).
- Access lines are drawn only for platform sensors to the SUT, and only while
  FlightGear is connected.
- Aircraft models are drawn as their static model; animated parts and
  sub-models are ignored.
- Measured on the build PC: with 64 emitters, 2 aircraft and every layer on at
  1920 x 1080, a frame takes 12.9 to 14 ms (the 60 frames per second goal is
  16.7 ms). Another graphics card may differ.
- Not yet confirmed by hand on a real flight: docking and undocking, F11,
  minimise, close and reopen, dragging and turning an emitter, and flying with
  FlightGear while the 3D View is open.

## Property Tree, Data Logging, Console

These are docks: Property Tree and Console are under **Tools** (and **View**),
Data Logging is under **View**.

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

Right end of the status bar - saves whatever's currently
on screen as a PNG.

## Known limitations worth knowing about

- Replay Timeline rows show "not recorded", because recordings keep
  positions, not detections.
- Radar and EOIR as separate attached objects come in the next update; for
  now they are edited on an emitter's own Properties pages.
- The fastest speed is 8x.
- Session Replay (File > Open Recorded Flight (Replay)...) is newly built and offscreen-tested, but not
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
- The 3D View has no terrain masking, no terrain editing and no edits for aircraft or
  the SUT yet, and its hand-run checks (dock, F11, drag and turn, flying with
  FlightGear) are still open; see the "3D View" section above.
